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
import quality_gate


def format_time(seconds):
    seconds = max(0, int(seconds))
    h, remainder = divmod(seconds, 3600)
    m, s = divmod(remainder, 60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m}:{s:02d}'


def event(progress, stage, action, fraction=None, detail='Tempo restante ainda indisponível.'):
    progress({'stage': stage, 'action': action, 'fraction': fraction, 'detail': detail})


def save_document(path, video, text, confidence, diagnostic, assessment=None):
    doc = Document()
    doc.add_heading('Transcrição da palestra', 0)
    doc.add_paragraph('Arquivo: ' + Path(video).name)
    if assessment:
        doc.add_paragraph('Avaliação de coesão: ' + assessment['status'])
        if assessment['status'] == 'REPROVADA':
            doc.add_heading('TRANSCRIÇÃO POTENCIALMENTE COMPROMETIDA — CONFIRA O ÁUDIO', level=1)
            doc.add_paragraph('Motivo indicado pela IA: ' + assessment['diagnostico_ia'])
            doc.add_paragraph('Falhas detectadas no áudio: ' + ('; '.join(diagnostic['falhas']) or 'Nenhuma falha detectada pelos testes disponíveis.'))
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
    if assessment and assessment['status'] != 'REPROVADA':
        doc.add_page_break()
        doc.add_heading('Texto normalizado', level=1)
        for paragraph in assessment['texto_normalizado'].splitlines():
            if paragraph.strip():
                doc.add_paragraph(paragraph)
    doc.save(path)


def run_job(video, folder, key, model, progress, job_created=None, review=True):
    job = Path(tempfile.mkdtemp(prefix=Path(video).stem + '_', dir=Path(folder)))
    adaptive_audio.write_json(job / 'demanda.json', {'video_original': str(Path(video).resolve()), 'revisao_ia': review})
    if job_created:
        job_created(job)
    raw_path, original, audio = job / 'transcricao_original.txt', job / 'audio_original.wav', job / 'audio_melhorado.wav'
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    event(progress, 'prepare', 'Extraindo o áudio original.')
    adaptive_audio.extract(ffmpeg, video, original)
    event(progress, 'prepare', 'Analisando volume, picos e possível ruído.')
    diagnostic = adaptive_audio.analyze(original, ffmpeg)
    event(progress, 'prepare', 'Comparando amostras do início, meio e fim.')
    diagnostic['analise_amostras'] = adaptive_audio.analyze_samples(original, ffmpeg, job / 'amostras')
    adaptive_audio.write_json(job / 'diagnostico_audio.json', diagnostic)
    adaptive_audio.process(original, audio, diagnostic, ffmpeg,
                           lambda action: event(progress, 'prepare', action))
    adaptive_audio.write_json(job / 'diagnostico_audio.json', diagnostic)
    event(progress, 'model', 'Carregando o modelo local. No primeiro uso, ele será baixado.')
    whisper = WhisperModel(model, device='cpu', compute_type='int8')
    with wave.open(str(audio), 'rb') as source:
        duration = source.getnframes() / source.getframerate()
    started = time.monotonic()
    event(progress, 'transcribe', 'Transcrevendo no computador.', 0, 'Estimando o tempo da transcrição…')
    segments, _ = whisper.transcribe(str(audio), language='pt', beam_size=5, vad_filter=True,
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
            elapsed = time.monotonic() - started
            if fraction and fraction >= 0.05 and elapsed >= 10:
                remaining = elapsed * (1 - fraction) / fraction
                detail += f' · cerca de {max(1, round(remaining / 60))} min para terminar esta etapa'
            else:
                detail += ' · calculando tempo restante'
            event(progress, 'transcribe', 'Transcrevendo no computador.', fraction, detail)
    text = raw_path.read_text(encoding='utf-8').strip()
    if not text:
        raise ValueError('Nenhuma fala foi reconhecida. Confira o áudio e tente outro modelo.')
    confidence = quality_gate.local_flags(text, segment_data)
    adaptive_audio.write_json(job / 'confianca_transcricao.json', confidence)
    # Documento bruto é preservado inclusive se a chamada de IA falhar.
    save_document(job / 'transcricao.docx', video, text, confidence, diagnostic)
    if review:
        metadata = {'falhas_audio': diagnostic['falhas'], 'tratamentos_aplicados': diagnostic['tratamentos'],
                    'metricas_audio': {k: diagnostic[k] for k in ('lufs_integrado', 'fracao_clipping', 'contraste_energia_db', 'flatness_janelas_baixas')},
                    'amostras': diagnostic['analise_amostras'],
                    'confianca': confidence}
        assessment = quality_gate.normalize(text, key, progress, metadata)
        adaptive_audio.write_json(job / 'avaliacao_qualidade.json', assessment)
        if assessment['status'] != 'REPROVADA':
            (job / 'texto_normalizado.txt').write_text(assessment['texto_normalizado'], encoding='utf-8')
        event(progress, 'save', 'Salvando os arquivos da demanda.')
        save_document(job / 'transcricao_e_avaliacao.docx', video, text, confidence, diagnostic, assessment)
    else:
        event(progress, 'save', 'Salvando os arquivos da demanda.')
    return job

