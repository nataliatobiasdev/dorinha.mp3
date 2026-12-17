"""Pipeline local de extração, diagnóstico, transcrição e avaliação opcional."""
import json
import math
import tempfile
import time
import wave
from pathlib import Path

import imageio_ffmpeg
from docx import Document
from faster_whisper import WhisperModel

import adaptive_audio
import model_runtime
import quality_gate
from progress_tracker import ProgressTracker


def format_time(seconds):
    seconds = max(0, int(seconds))
    h, remainder = divmod(seconds, 3600)
    m, s = divmod(remainder, 60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m}:{s:02d}'


def save_document(path, video, text, confidence, diagnostic, assessment=None):
    doc = Document()
    doc.add_heading('Transcrição da palestra', 0)
    doc.add_paragraph('Arquivo: ' + Path(video).name)
    if assessment:
        doc.add_paragraph('Avaliação de coesão: ' + assessment['status'])
        if assessment['status'] == 'REPROVADA':
            doc.add_heading('TRANSCRIÇÃO POTENCIALMENTE COMPROMETIDA — CONFIRA O ÁUDIO', level=1)
            origem = 'Motivo identificado localmente: ' if assessment.get('origem') == 'local' else 'Motivo indicado pela IA: '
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
    doc.add_heading('Transcrição original', level=1)
    for paragraph in text.splitlines():
        doc.add_paragraph(paragraph)
    if assessment and assessment.get('origem') != 'local':
        doc.add_page_break()
        doc.add_heading('Texto normalizado', level=1)
        if assessment['status'] == 'REPROVADA':
            doc.add_paragraph('A IA considerou o texto comprometido. Use esta versão só depois de conferir o áudio.')
        if assessment.get('trechos_atencao'):
            doc.add_heading('Trechos para conferir com o áudio', level=2)
            for item in assessment['trechos_atencao']:
                doc.add_paragraph(f"“{item['trecho']}”" + (f" — {item['motivo']}" if item['motivo'] else ''), style='List Bullet')
            doc.add_heading('Texto completo', level=2)
        for paragraph in assessment['texto_normalizado'].splitlines():
            if paragraph.strip():
                doc.add_paragraph(paragraph)
    doc.save(path)


def run_job(video, folder, key, model, progress, job_created=None, review=True):
    tracker = ProgressTracker(progress, review=review)
    try:
        return _run_job(video, folder, key, model, tracker, job_created, review)
    except Exception:
        tracker.fail()
        raise


def _run_job(video, folder, key, model, tracker, job_created, review):
    tracker.emit('extract', 'Preparando o áudio do arquivo.')
    job = Path(tempfile.mkdtemp(prefix=Path(video).stem + '_', dir=Path(folder)))
    tracker.attach_timing(job / 'tempos_processamento.json')
    adaptive_audio.write_json(job / 'demanda.json', {'video_original': str(Path(video).resolve()), 'revisao_ia': review})
    if job_created:
        job_created(job)
    raw_path, original, audio = job / 'transcricao_original.txt', job / 'audio_original.wav', job / 'audio_melhorado.wav'
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    tracker.emit('extract', 'Extraindo o áudio do arquivo.')
    integrated_lufs = adaptive_audio.extract(ffmpeg, video, original)
    tracker.emit('analyze', 'Verificando volume e ruídos do áudio.')
    diagnostic = adaptive_audio.analyze(original, ffmpeg, integrated_lufs=integrated_lufs)
    tracker.emit('analyze', 'Comparando o começo, o meio e o fim da gravação.')
    diagnostic['analise_amostras'] = adaptive_audio.analyze_samples(original, ffmpeg, job / 'amostras')
    adaptive_audio.write_json(job / 'diagnostico_audio.json', diagnostic)
    plan = adaptive_audio.treatment_plan(diagnostic)
    tracker.configure(cleanup=plan['cleanup'], volume=plan['volume'])
    def treatment_event(data):
        tracker.emit(data['stage'], data['action'], fraction=data.get('fraction'), status=data.get('status', 'em_andamento'))
    adaptive_audio.process(original, audio, diagnostic, ffmpeg, treatment_event, plan=plan)
    adaptive_audio.write_json(job / 'diagnostico_audio.json', diagnostic)
    tracker.emit('transcribe', 'Preparando o reconhecimento de fala. No primeiro uso, pode ser necessário baixar arquivos.')
    whisper, device, reused = model_runtime.get_model(model, WhisperModel)
    tracker.set_metadata(dispositivo=device, modelo_reutilizado=reused, vad_ativo=True)
    with wave.open(str(audio), 'rb') as source:
        duration = source.getnframes() / source.getframerate()
    tracker.begin_measurement()
    tracker.emit('transcribe', 'Transformando a fala em texto no computador.', fraction=0)
    def decode(active_model):
        segments, _ = active_model.transcribe(str(audio), language='pt', beam_size=5, vad_filter=True,
                                              condition_on_previous_text=False)
        segment_data = []
        with raw_path.open('w', encoding='utf-8') as out, (job / 'segmentos.jsonl').open('w', encoding='utf-8') as segfile:
            for segment in segments:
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
        if device != 'cuda' or not model_runtime.cuda_error(exc):
            raise
        # A inferência é preguiçosa e pode falhar após produzir texto. Conserva a
        # parte já produzida antes de reiniciar integralmente na CPU.
        for filename in ('transcricao_original.txt', 'segmentos.jsonl'):
            partial = job / filename
            if partial.exists():
                partial.replace(job / ('gpu_parcial_' + filename))
        tracker.emit('transcribe', 'Aceleração indisponível. Continuando no computador.')
        model_runtime.disable_cuda()
        whisper, device, _ = model_runtime.get_model(model, WhisperModel, force_cpu=True)
        tracker.set_metadata(dispositivo='cpu', alternativa_gpu=True)
        tracker.begin_measurement()
        segment_data = decode(whisper)
    text = raw_path.read_text(encoding='utf-8').strip()
    if not text:
        raise ValueError('Nenhuma fala foi reconhecida. Confira o áudio e tente outro modelo.')
    confidence = quality_gate.local_flags(text, segment_data)
    adaptive_audio.write_json(job / 'confianca_transcricao.json', confidence)
    # Documento bruto é preservado inclusive se a chamada de IA falhar.
    try:
        save_document(job / 'transcricao.docx', video, text, confidence, diagnostic)
    except Exception:
        tracker.emit('document', 'Preparando o documento da transcrição.')
        raise
    if review:
        reason = quality_gate.local_rejection(text, segment_data)
        metadata = {'falhas_audio': diagnostic['falhas'], 'tratamentos_aplicados': diagnostic['tratamentos'],
                    'metricas_audio': {k: diagnostic[k] for k in ('lufs_integrado', 'fracao_clipping', 'contraste_energia_db', 'flatness_janelas_baixas')},
                    'amostras': diagnostic['analise_amostras'],
                    'confianca': confidence}
        if reason:
            tracker.skip('review', 'O texto precisa de conferência; revisão online não enviada.')
            assessment = {'status': 'REPROVADA', 'score_coesao': None, 'origem': 'local',
                          'diagnostico_ia': reason, 'alerta_documento': reason,
                          'texto_normalizado': text, 'avaliacoes_por_trecho': []}
            tracker.set_metadata(revisao_local_interrompida=True)
        else:
            tracker.emit('review', 'Verificando se o texto faz sentido e ajustando a pontuação.', fraction=0)
            def review_progress(data):
                tracker.emit('review', 'Verificando se o texto faz sentido e ajustando a pontuação.', fraction=data.get('fraction'))
            assessment = quality_gate.normalize(text, key, review_progress, metadata)
        adaptive_audio.write_json(job / 'avaliacao_qualidade.json', assessment)
        if assessment.get('origem') != 'local':
            (job / 'texto_normalizado.txt').write_text(assessment['texto_normalizado'], encoding='utf-8')
        tracker.emit('document', 'Preparando o documento final.')
        save_document(job / 'transcricao_e_avaliacao.docx', video, text, confidence, diagnostic, assessment)
    else:
        tracker.skip('review', 'Revisão com IA desativada; etapa pulada.')
        tracker.emit('document', 'Preparando o documento final.')
    tracker.finish('Arquivos da demanda salvos.')
    return job

