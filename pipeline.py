"""Pipeline local de extração, diagnóstico, transcrição e avaliação opcional."""
import json
import math
import re
import tempfile
import wave
from datetime import datetime
from pathlib import Path

import imageio_ffmpeg
from docx import Document
from faster_whisper import WhisperModel

import adaptive_audio
import audio_probe
import model_runtime
import quality_gate
import text_normalizer
from progress_tracker import ProgressTracker
from job_control import JobCancelled, checkpoint, staged_file, save_text


def format_time(seconds):
    seconds = max(0, int(seconds))
    h, remainder = divmod(seconds, 3600)
    m, s = divmod(remainder, 60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m}:{s:02d}'


def _audio_section(doc, diagnostic):
    doc.add_heading('Qualidade do áudio', level=1)
    doc.add_paragraph('Problemas encontrados: ' + ('; '.join(diagnostic.get('falhas') or []) or 'nenhum pelos testes disponíveis.'))
    doc.add_paragraph('Tratamento aplicado: ' + ' '.join(diagnostic.get('tratamentos') or ['nenhum.']))
    probe = diagnostic.get('teste_tratamentos') or {}
    if probe.get('candidatos'):
        names = {c['chave']: c['nome'] for c in probe['candidatos']}
        doc.add_paragraph('Tratamento escolhido testando trechos com o Whisper: ' + names.get(probe.get('escolhido'), '—') + '. '
                          + '; '.join(f"{c['nome']}: nota {c['nota']:.2f}" for c in probe['candidatos']) + '.')


def save_document(path, video, text, blocks, confidence, diagnostic, assessment=None):
    """Documento único: alertas, qualidade do áudio, texto revisado (se houver), texto corrido e versão com tempos."""
    doc = Document()
    doc.add_heading('Transcrição', 0)
    doc.add_paragraph('Arquivo: ' + Path(video).name)
    revised = bool(assessment and assessment.get('origem') != 'local')
    if assessment:
        if assessment['status'] == 'REVISAO_INDISPONIVEL':
            doc.add_paragraph(assessment['alerta_documento'])
        else:
            doc.add_paragraph('Avaliação de coesão: ' + assessment['status'])
        if assessment['status'] == 'REPROVADA':
            doc.add_heading('TRANSCRIÇÃO POTENCIALMENTE COMPROMETIDA — CONFIRA O ÁUDIO', level=1)
            origem = 'Motivo: '
            doc.add_paragraph(origem + assessment['diagnostico_ia'])
            doc.add_paragraph('Falhas detectadas no áudio: ' + ('; '.join(diagnostic['falhas']) or 'Nenhuma falha detectada pelos testes disponíveis.'))
            if assessment.get('origem') != 'local':
                doc.add_paragraph('A IA avaliou apenas o texto e os indicadores; não ouviu o áudio.')
        elif assessment['status'] == 'APROVADA_COM_RESSALVAS':
            doc.add_paragraph('Atenção: ' + (assessment['alerta_documento'] or 'Há trechos que exigem conferência com o áudio.'))
    if confidence['avisos']:
        doc.add_paragraph('Alertas locais: ' + ' '.join(confidence['avisos']))
    sample_comparison = diagnostic.get('analise_amostras', {}).get('comparacao', {})
    if 'divergem' in sample_comparison.values() or 'indeterminada' in sample_comparison.values():
        doc.add_paragraph('As amostras de áudio divergem ou foram inconclusivas. Confira a gravação e o diagnóstico antes de confiar no texto.')
    if diagnostic.get('analise_amostras', {}).get('janelas_se_sobrepoem'):
        doc.add_paragraph('A gravação é curta: as amostras se sobrepõem e não são independentes.')
    heading = ('Texto com revisão parcial' if assessment and assessment.get('blocos_incompletos')
               else 'Texto revisado pela IA')
    sections = ([heading] if revised else []) + ['Transcrição', 'Transcrição com marcações de tempo']
    doc.add_paragraph('Neste documento: ' + '; '.join(sections) + '.')
    _audio_section(doc, diagnostic)
    if revised:
        doc.add_page_break()
        doc.add_heading(heading, level=1)
        if assessment['status'] == 'REPROVADA':
            doc.add_paragraph(assessment.get('alerta_documento') or 'Confira esta versão com o áudio antes de usá-la.')
        if assessment.get('trechos_atencao'):
            doc.add_heading('Trechos para conferir com o áudio', level=2)
            for item in assessment['trechos_atencao']:
                doc.add_paragraph(f"“{item['trecho']}”" + (f" — {item['motivo']}" if item['motivo'] else ''), style='List Bullet')
            doc.add_heading('Texto completo', level=2)
        for paragraph in assessment['texto_normalizado'].splitlines():
            if paragraph.strip():
                doc.add_paragraph(paragraph)
    doc.add_page_break()
    doc.add_heading('Transcrição' + (' (sem revisão da IA)' if revised else ''), level=1)
    for paragraph in text.split('\n\n'):
        if paragraph.strip():
            doc.add_paragraph(paragraph.strip())
    doc.add_page_break()
    doc.add_heading('Transcrição com marcações de tempo', level=1)
    doc.add_paragraph('Cada bloco começa com o instante do áudio (minutos:segundos) para facilitar a conferência.')
    for start, block in blocks:
        paragraph = doc.add_paragraph()
        paragraph.add_run(f'[{text_normalizer.format_timestamp(start)}] ').bold = True
        paragraph.add_run(block)
    checkpoint()
    with staged_file(path) as tmp:
        doc.save(tmp)
        Document(tmp)  # Reopen the package before replacing the last readable document.
        checkpoint()


def run_job(video, folder, key, model, progress, job_created=None, review=True, provider='gemini', provider_model=None,
            audio_mode='auto'):
    tracker = ProgressTracker(progress, review=review)
    if audio_mode == 'testar':
        tracker.weights['analyze'] = 22   # o teste transcreve trechos com cada tratamento
    try:
        return _run_job(video, folder, key, model, tracker, job_created, review, provider, provider_model, audio_mode)
    except Exception as exc:
        try:
            checkpoint()
        except JobCancelled:
            tracker.fail('interrompido')
            raise
        cancelled = isinstance(exc, JobCancelled)   # interrupção pedida pela pessoa, não é erro
        tracker.fail('interrompido' if cancelled else 'falhou')
        job = getattr(tracker, 'job_folder', None)
        if job is not None and not cancelled:
            try:
                save_text(Path(job) / 'erro.txt',
                          f'Etapa {tracker.current} · {type(exc).__name__}. Confira a etapa e tente novamente.')
            except OSError:
                pass
        raise


def _run_job(video, folder, key, model, tracker, job_created, review, provider='gemini', provider_model=None,
             audio_mode='auto'):
    tracker.emit('extract', 'Preparando o áudio do arquivo.')
    job = Path(tempfile.mkdtemp(prefix=datetime.now().strftime('%Y-%m-%d_%H%M_') + Path(video).stem[:80] + '_', dir=Path(folder)))
    tracker.attach_timing(job / 'tempos_processamento.json')
    tracker.job_folder = job
    manifest = {'versao': 2, 'id': job.name, 'criado_em': datetime.now().astimezone().isoformat(),
                'video_original': Path(video).name, 'revisao_ia': review,
                'provedor_revisao': provider if review else None, 'modelo_revisao': provider_model if review else None,
                'modelo_whisper': model, 'tratamento_audio': audio_mode}
    adaptive_audio.write_json(job / 'demanda.json', manifest)
    if job_created:
        job_created(job)
    raw_path, original, audio = job / 'transcricao_original.txt', job / 'audio_original.wav', job / 'audio_melhorado.wav'
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    tracker.emit('extract', 'Extraindo o áudio do arquivo.')
    loudness = adaptive_audio.extract(ffmpeg, video, original)
    tracker.emit('analyze', 'Verificando volume, ruídos, zumbido, eco e nitidez da voz.')
    diagnostic = adaptive_audio.analyze(original, ffmpeg, loudness=loudness)
    diagnostic['canais'] = loudness.get('canais')
    if (loudness.get('canais') or {}).get('motivo'):
        diagnostic['tratamentos'].append(loudness['canais']['motivo'])
    tracker.emit('analyze', 'Analisando amostras da gravação.')
    diagnostic['analise_amostras'] = adaptive_audio.analyze_samples(original, ffmpeg, job / 'amostras')
    adaptive_audio.write_json(job / 'diagnostico_audio.json', diagnostic)
    plan = adaptive_audio.treatment_plan(diagnostic, mode=audio_mode)
    if audio_mode == 'testar':
        tracker.emit('analyze', 'Preparando o teste de tratamentos. No primeiro uso, pode ser necessário baixar o modelo.', fraction=0)
        try:
            checkpoint()
            probe_model, _, _ = model_runtime.get_model(model, WhisperModel)
            def probe_event(data):
                tracker.emit('analyze', data['action'], fraction=data.get('fraction'))
            plan, diagnostic['teste_tratamentos'] = audio_probe.choose(original, diagnostic, plan, ffmpeg, probe_model, probe_event)
        except JobCancelled:
            raise
        except Exception:
            checkpoint()
            audio_mode = 'auto'
            notice = 'Não consegui comparar os trechos. Usei o modo automático.'
            diagnostic['aviso_comparacao'] = notice
            diagnostic['limitacoes'].append(notice)
            tracker.emit('analyze', notice)
        adaptive_audio.write_json(job / 'diagnostico_audio.json', diagnostic)
    diagnostic['modo_executado'] = audio_mode
    tracker.configure(cleanup=plan['cleanup'], volume=plan['volume'])
    def treatment_event(data):
        tracker.emit(data['stage'], data['action'], fraction=data.get('fraction'), status=data.get('status', 'em_andamento'))
    # Sem tratamento, transcreve o próprio áudio extraído: não grava uma cópia idêntica.
    audio = adaptive_audio.process(original, audio, diagnostic, ffmpeg, treatment_event, plan=plan)
    adaptive_audio.write_json(job / 'diagnostico_audio.json', diagnostic)
    tracker.emit('transcribe', 'Preparando o reconhecimento de fala. No primeiro uso, pode ser necessário baixar arquivos.')
    checkpoint()
    whisper, device, reused = model_runtime.get_model(model, WhisperModel)
    tracker.set_metadata(dispositivo=device, modelo=model, modelo_reutilizado=reused, vad_ativo=True,
                         tratamento_audio=audio_mode)
    with wave.open(str(audio), 'rb') as source:
        duration = source.getnframes() / source.getframerate()
    tracker.begin_measurement()
    tracker.emit('transcribe', 'Transformando a fala em texto no computador.', fraction=0)
    speech_seconds = [None]

    def decode(active_model):
        # no_speech_threshold=None: o VAD já descartou o silêncio. Em áudio abafado o Whisper
        # julga fala real como "sem fala" e, com o limite padrão, pula janelas inteiras de 30 s.
        segments, info = active_model.transcribe(str(audio), language='pt', beam_size=5, vad_filter=True,
                                                 condition_on_previous_text=False, no_speech_threshold=None)
        speech_seconds[0] = getattr(info, 'duration_after_vad', None)
        segment_data = []
        with raw_path.open('w', encoding='utf-8') as out, (job / 'segmentos.jsonl').open('w', encoding='utf-8') as segfile:
            for segment in segments:
                checkpoint()
                out.write(segment.text.strip() + '\n')
                out.flush()
                def finite(value):
                    return float(value) if value is not None and math.isfinite(value) else None
                item = {'inicio': finite(segment.start), 'fim': finite(segment.end), 'texto': segment.text.strip(),
                        'avg_logprob': finite(segment.avg_logprob), 'no_speech_prob': finite(segment.no_speech_prob)}
                segment_data.append(item)
                segfile.write(json.dumps(item, ensure_ascii=False, allow_nan=False) + '\n')
                segfile.flush()
                fraction = min(max(segment.end / duration, 0), 1) if duration else None
                detail = f'{format_time(segment.end)} de {format_time(duration)} de áudio'
                tracker.emit('transcribe', 'Transformando a fala em texto: ' + detail + '.', fraction=fraction)
        return segment_data

    try:
        segment_data = decode(whisper)
    except Exception as exc:
        if isinstance(exc, JobCancelled) or device != 'cuda' or not model_runtime.cuda_error(exc):
            raise
        # A inferência é preguiçosa e pode falhar após produzir texto. Conserva a
        # parte já produzida antes de reiniciar integralmente na CPU.
        for filename in ('transcricao_original.txt', 'segmentos.jsonl'):
            partial = job / filename
            if partial.exists():
                partial.replace(job / ('gpu_parcial_' + filename))
        tracker.record_decode()
        tracker.emit('transcribe', 'Aceleração indisponível. Continuando no computador.')
        model_runtime.disable_cuda()
        whisper, device, _ = model_runtime.get_model(model, WhisperModel, force_cpu=True)
        tracker.set_metadata(dispositivo='cpu', alternativa_gpu=True)
        tracker.begin_measurement()
        segment_data = decode(whisper)
    text = raw_path.read_text(encoding='utf-8').strip()
    if not text:
        raise ValueError('Nenhuma fala foi reconhecida. Confira o áudio e tente outro modelo.')
    # Indicadores usam o texto bruto (repetições são sinal de problema); documentos usam o corrido.
    confidence = quality_gate.local_flags(text, segment_data, speech_seconds[0])
    if diagnostic.get('aviso_comparacao'):
        confidence['avisos'].append(diagnostic['aviso_comparacao'])
    confidence['avisos'] += [f for f in diagnostic['falhas'] if f.startswith('Voz abafada')]
    tracker.emit('transcribe', 'Juntando o texto em parágrafos e ajustando a pontuação.', fraction=1)
    flowing = text_normalizer.normalize_segments(segment_data) or text
    save_text(job / 'transcricao.txt', flowing)
    blocks = text_normalizer.timestamped_paragraphs(segment_data)
    save_text(job / 'transcricao_com_tempos.txt', text_normalizer.format_blocks(blocks))
    adaptive_audio.write_json(job / 'confianca_transcricao.json', confidence)
    # Documento bruto é preservado inclusive se a chamada de IA falhar.
    if review:
        tracker.emit('review', 'Salvando a versão local antes da revisão.')
        with tracker.measure_document():
            save_document(job / 'transcricao.docx', video, flowing, blocks, confidence, diagnostic)
        reason = quality_gate.local_rejection(text, segment_data)
        metadata = {'falhas_audio': diagnostic['falhas'], 'tratamentos_aplicados': diagnostic['tratamentos'],
                    'metricas_audio': {k: diagnostic[k] for k in ('lufs_integrado', 'fracao_clipping', 'contraste_energia_db', 'flatness_janelas_baixas')},
                    'amostras': diagnostic['analise_amostras'],
                    'confianca': confidence}
        if reason:
            tracker.skip('review', 'O texto precisa de conferência; revisão online não enviada.')
            assessment = {'status': 'REPROVADA', 'score_coesao': None, 'origem': 'local',
                          'diagnostico_ia': reason, 'alerta_documento': reason,
                          'texto_normalizado': flowing, 'avaliacoes_por_trecho': []}
            tracker.set_metadata(revisao_local_interrompida=True)
        else:
            tracker.emit('review', 'Verificando se o texto faz sentido e ajustando a pontuação.', fraction=0)
            def review_progress(data):
                tracker.emit('review', 'Verificando se o texto faz sentido e ajustando a pontuação.', fraction=data.get('fraction'))
            checkpoint()
            try:
                assessment = quality_gate.normalize(flowing, key, review_progress, metadata,
                                                    provider=provider, model=provider_model)
            except JobCancelled:
                raise
            except Exception as exc:
                checkpoint()
                detail = str(exc) if isinstance(exc, quality_gate.ReviewError) else 'Não foi possível concluir a revisão com IA. Tente novamente.'
                message = detail + ' A transcrição foi salva sem revisão com IA.'
                tracker.skip('review', message)
                assessment = {'status': 'REVISAO_INDISPONIVEL', 'score_coesao': None,
                              'origem': 'local', 'diagnostico_ia': message,
                              'alerta_documento': message, 'texto_normalizado': flowing,
                              'avaliacoes_por_trecho': []}
        checkpoint()
        adaptive_audio.write_json(job / 'avaliacao_qualidade.json', assessment)
        if assessment.get('origem') != 'local':
            save_text(job / 'texto_normalizado.txt', assessment['texto_normalizado'])
        tracker.emit('document', 'Preparando o documento final.')
        # O mesmo documento, agora com a revisão. Se a revisão falhar, fica a versão sem ela.
        save_document(job / 'transcricao.docx', video, flowing, blocks, confidence, diagnostic, assessment)
    else:
        tracker.skip('review', 'Revisão com IA desativada; etapa pulada.')
        tracker.emit('document', 'Preparando o documento final.')
        save_document(job / 'transcricao.docx', video, flowing, blocks, confidence, diagnostic)
    checkpoint()
    tracker.finish('Arquivos da demanda salvos.')
    return job


def retry_review(folder, key, provider, model, progress, job_created=None):
    """Revisa texto salvo sem executar novamente a extração ou o Whisper."""
    job = Path(folder)
    manifest = json.loads((job / 'demanda.json').read_text(encoding='utf-8'))
    flowing = (job / 'transcricao.txt').read_text(encoding='utf-8').strip()
    if not flowing:
        raise ValueError('A transcrição salva está vazia. Confira os arquivos da demanda.')
    def optional_json(name, default):
        try:
            return json.loads((job / name).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return default
    diagnostic = optional_json('diagnostico_audio.json', {})
    confidence = optional_json('confianca_transcricao.json', {'avisos': []})
    diagnostic.setdefault('falhas', [])
    diagnostic.setdefault('tratamentos', [])
    confidence.setdefault('avisos', [])
    segments = []
    try:
        for line in (job / 'segmentos.jsonl').read_text(encoding='utf-8').splitlines():
            item = json.loads(line)
            if isinstance(item, dict) and 'texto' in item:
                segments.append(item)
    except (OSError, ValueError):
        segments = []
    blocks = text_normalizer.timestamped_paragraphs(segments) if segments else []
    if not blocks:
        try:
            saved = (job / 'transcricao_com_tempos.txt').read_text(encoding='utf-8')
            for match in re.finditer(r'(?ms)^\[(\d+(?::\d{2}){1,2})\]\s*(.*?)(?=^\[\d+(?::\d{2}){1,2}\]|\Z)', saved):
                timestamp = 0
                for part in match.group(1).split(':'):
                    timestamp = timestamp * 60 + int(part)
                if match.group(2).strip():
                    blocks.append((timestamp, match.group(2).strip()))
        except (OSError, UnicodeError):
            pass
    if not blocks:
        raise ValueError('Não foi possível ler as marcações de tempo da demanda. O documento existente foi preservado.')
    metadata = {'falhas_audio': diagnostic['falhas'], 'tratamentos_aplicados': diagnostic['tratamentos'],
                'metricas_audio': {k: diagnostic.get(k) for k in ('lufs_integrado', 'fracao_clipping', 'contraste_energia_db', 'flatness_janelas_baixas')},
                'amostras': diagnostic.get('analise_amostras', {}), 'confianca': confidence}
    reason = quality_gate.local_rejection(flowing, segments)
    tracker = ProgressTracker(progress, review=True)
    for stage in ('extract', 'analyze', 'cleanup', 'volume', 'transcribe'):
        tracker.states[stage] = 'pulado'
    if job_created:
        job_created(job)
    tracker.emit('review', 'Preparando nova tentativa de revisão com IA.', fraction=0)
    try:
        if reason:
            raise quality_gate.ReviewError(reason + ' A revisão online não foi enviada.')
        assessment = quality_gate.normalize(flowing, key,
            lambda data: tracker.emit('review', data['action'], fraction=data.get('fraction')),
            metadata, provider=provider, model=model)
    except JobCancelled:
        raise
    except Exception as exc:
        checkpoint()
        detail = str(exc) if isinstance(exc, quality_gate.ReviewError) else 'Não foi possível concluir a revisão com IA. Tente novamente.'
        message = detail + ' A transcrição foi salva sem revisão com IA.'
        tracker.skip('review', message)
        assessment = {'status': 'REVISAO_INDISPONIVEL', 'score_coesao': None, 'origem': 'local',
                      'diagnostico_ia': message, 'alerta_documento': message, 'texto_normalizado': flowing,
                      'avaliacoes_por_trecho': []}
    checkpoint()
    tracker.emit('document', 'Atualizando o documento da transcrição.')
    if assessment.get('origem') != 'local':
        save_document(job / 'transcricao.docx', manifest.get('video_original', 'Áudio'), flowing, blocks,
                      confidence, diagnostic, assessment)
        save_text(job / 'texto_normalizado.txt', assessment['texto_normalizado'])
    adaptive_audio.write_json(job / 'avaliacao_qualidade.json', assessment)
    timing = optional_json('tempos_processamento.json', {})
    timing['status'] = 'concluido'
    timing.setdefault('estados', {})['review'] = 'pulado' if assessment.get('origem') == 'local' else 'concluido'
    adaptive_audio.write_json(job / 'tempos_processamento.json', timing)
    tracker.finish('Revisão finalizada.')
    return job

