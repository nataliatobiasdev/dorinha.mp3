"""Modo "Testar e escolher": aplica cada tratamento candidato em trechos curtos da gravação,
transcreve com o mesmo modelo Whisper e fica com o que o reconhecimento entende melhor.

A nota de cada candidato é a confiança média do Whisper (avg_logprob, ponderada pela duração)
menos uma penalidade pela fala detectada que não virou texto. É uma medida relativa: só
compara versões do mesmo trecho no mesmo modelo.
"""
import shutil
import tempfile
import wave
from pathlib import Path

import numpy as np

import adaptive_audio
from job_control import checkpoint

WHISPER_OPTIONS = dict(language='pt', beam_size=5, vad_filter=True, condition_on_previous_text=False,
                       no_speech_threshold=None)
MIN_GAIN = 0.03   # ganho mínimo de nota para trocar por um tratamento mais forte


def pick_windows(wav_path, count=3, seconds=20):
    """Em cada parte da gravação, escolhe a janela com fala contínua mais difícil (mais baixa).

    Trechos fortes e limpos saem bem com qualquer tratamento; é nos trechos fracos (plateia,
    falante longe do microfone) que a escolha do tratamento muda o resultado.
    """
    with wave.open(str(wav_path), 'rb') as audio:
        rate, total = audio.getframerate(), audio.getnframes()
        n = total // rate
        if n < seconds:
            return [(0, total / rate)]
        sec_db = np.empty(n, dtype=np.float32)
        for offset in range(0, n, 10):
            checkpoint()
            batch = min(10, n - offset)
            samples = np.frombuffer(audio.readframes(batch*rate), dtype='<i2').astype(np.float32)
            samples /= 32768.0
            np.square(samples, out=samples)
            sec_db[offset:offset+batch] = 10 * np.log10(np.mean(samples.reshape(batch, rate), axis=1) + 1e-12)
    audible = sec_db[sec_db > -70]
    if not len(audible):
        return [(0.0, float(seconds))]
    speech = sec_db > np.percentile(audible, 10) + 10
    windows = []
    for part in range(count):
        lo, hi = n * part // count, n * (part + 1) // count
        best, best_level, fallback, fallback_speech = None, None, None, -1.0
        for start in range(lo, max(lo + 1, hi - seconds + 1), 5):
            mask = speech[start:start + seconds]
            if len(mask) < seconds:
                continue
            if mask.mean() > fallback_speech:
                fallback, fallback_speech = start, mask.mean()
            if mask.mean() < 0.7:
                continue
            level = float(np.mean(sec_db[start:start + seconds][mask]))
            if best_level is None or level < best_level:
                best, best_level = start, level
        best = best if best is not None else fallback
        if best is not None:
            windows.append((float(best), float(seconds)))
    return windows or [(0.0, float(seconds))]


def _cut(source, target, start, seconds):
    with wave.open(str(source), 'rb') as reader, wave.open(str(target), 'wb') as writer:
        writer.setparams(reader.getparams())
        rate = reader.getframerate()
        reader.setpos(int(start * rate))
        writer.writeframes(reader.readframes(int(seconds * rate)))


def score(model, path):
    segments, info = model.transcribe(str(path), **WHISPER_OPTIONS)
    segments = list(segments)
    checkpoint()
    duration = sum(max(0.0, s.end - s.start) for s in segments)
    speech = getattr(info, 'duration_after_vad', None) or duration
    if not segments or not duration:
        return {'nota': -5.0, 'confianca': None, 'cobertura': 0.0, 'texto': ''}
    confidence = sum(s.avg_logprob * max(0.0, s.end - s.start) for s in segments) / duration
    coverage = min(1.0, duration / speech) if speech else 0.0
    return {'nota': confidence - (1 - coverage), 'confianca': confidence, 'cobertura': coverage,
            'texto': ' '.join(s.text.strip() for s in segments)[:300]}


def choose(original, diagnostic, plan, ffmpeg, model, progress, count=3, seconds=20):
    """Devolve (plano escolhido, relatório). Nunca altera o arquivo original."""
    candidates = adaptive_audio.variants(plan, diagnostic)
    windows = pick_windows(original, count, seconds)
    work = Path(tempfile.mkdtemp(prefix='dorinha_teste_'))
    report = {'trechos_segundos': [w[0] for w in windows], 'duracao_trecho_segundos': windows[0][1], 'candidatos': []}
    try:
        clips = []
        for i, (start, length) in enumerate(windows):
            clip = work / f'trecho_{i}.wav'
            _cut(original, clip, start, length)
            clips.append(clip)
        steps, done = len(candidates) * len(clips), 0
        for key, label, candidate in candidates:
            results = []
            for clip in clips:
                progress({'stage': 'analyze', 'action': f'Testando “{label}” em trechos da gravação.',
                          'fraction': done / steps})
                treated = work / f'{key}_{clip.name}'
                scratch = {'tratamentos': [], 'limitacoes': []}
                actual = adaptive_audio.process(clip, treated, scratch, ffmpeg, lambda _: None, plan=candidate)
                checkpoint()
                results.append(score(model, actual))
                done += 1
            report['candidatos'].append({
                'chave': key, 'nome': label, 'passos': candidate['passos'],
                'nota': float(np.mean([r['nota'] for r in results])),
                'confianca_media': _mean(r['confianca'] for r in results),
                'cobertura_media': float(np.mean([r['cobertura'] for r in results])),
                'amostra_texto': results[0]['texto'] if results else ''})
    finally:
        shutil.rmtree(work, ignore_errors=True)
    by_key = {c['chave']: c for c in report['candidatos']}
    baseline = by_key.get('automatico') or report['candidatos'][0]
    best = max(report['candidatos'], key=lambda c: c['nota'])
    # Prefere o automático em empate técnico: um tratamento mais forte precisa ganhar com folga.
    chosen = best if best is baseline or best['nota'] - baseline['nota'] >= MIN_GAIN else baseline
    report['escolhido'] = chosen['chave']
    report['criterio'] = ('Nota = confiança média do Whisper menos a fração da fala sem texto. '
                          f'Um tratamento só substitui o automático se ganhar pelo menos {MIN_GAIN}.')
    chosen_plan = dict(next(c for k, _, c in candidates if k == chosen['chave']))
    chosen_plan['modo'] = 'testar'
    return chosen_plan, report


def _mean(values):
    values = [v for v in values if v is not None]
    return float(np.mean(values)) if values else None
