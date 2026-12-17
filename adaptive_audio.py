"""Diagnóstico e tratamento locais conservadores para áudio de fala mono 16 kHz."""
import json
import math
import re
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np


def _run(command):
    result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if result.returncode:
        raise RuntimeError('O FFmpeg não conseguiu processar o áudio.')
    return result.stderr.decode('utf-8', errors='replace')


def extract(ffmpeg, source, target):
    log = _run([ffmpeg, '-nostdin', '-hide_banner', '-nostats', '-y', '-i', str(source), '-vn',
                '-af', 'aformat=channel_layouts=mono:sample_rates=16000,ebur128=peak=true:framelog=verbose',
                '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', str(target)])
    return parse_lufs(log)


def parse_lufs(log):
    matches = re.findall(r'I:\s*(-?\d+(?:\.\d+)?)\s*LUFS', log)
    value = float(matches[-1]) if matches else None
    return value if value is not None and math.isfinite(value) and value > -70 else None


def analyze(wav_path, ffmpeg, integrated_lufs=None):
    """Usa janelas de 20 ms. SNR é aproximação, não uma medição de referência."""
    rms, flatness, clipped, count = [], [], 0, 0
    with wave.open(str(wav_path), 'rb') as audio:
        rate = audio.getframerate()
        if audio.getnchannels() != 1 or audio.getsampwidth() != 2 or rate != 16000:
            raise ValueError('O áudio extraído deve ser PCM mono de 16 kHz.')
        while True:
            data = audio.readframes(rate * 10)
            if not data:
                break
            samples = np.frombuffer(data, dtype='<i2').astype(np.float32) / 32768.0
            count += samples.size
            clipped += int(np.count_nonzero(np.abs(samples) >= 0.999))
            usable = len(samples) // 320 * 320
            if usable:
                frames = samples[:usable].reshape(-1, 320)
                rms.extend(np.sqrt(np.mean(frames ** 2, axis=1)).tolist())
                spectrum = np.abs(np.fft.rfft(frames * np.hanning(320), axis=1)) ** 2 + 1e-12
                flatness.extend((np.exp(np.mean(np.log(spectrum), axis=1)) / np.mean(spectrum, axis=1)).tolist())
    if not count:
        raise ValueError('O arquivo não contém amostras de áudio.')
    rms = np.asarray(rms, dtype=np.float64)
    flatness = np.asarray(flatness, dtype=np.float64)
    p10, p90 = (np.percentile(rms, [10, 90]) if len(rms) else (0.0, 0.0))
    quiet_flatness = float(np.median(flatness[rms <= np.percentile(rms, 20)])) if len(rms) else None
    # Não se apresenta SNR se não houver contraste suficiente entre janelas.
    snr = float(20 * np.log10((p90 + 1e-9) / (p10 + 1e-9))) if p90 > 0.001 and p10 > 0.0001 else None
    clip_ratio = clipped / count
    if integrated_lufs is None:
        log = _run([ffmpeg, '-nostdin', '-hide_banner', '-nostats', '-i', str(wav_path),
                    '-filter_complex', 'ebur128=peak=true:framelog=verbose', '-f', 'null', '-'])
        lufs = parse_lufs(log)
    else:
        lufs = integrated_lufs
    faults = []
    if clip_ratio >= 0.001:
        faults.append('Possível clipping: pelo menos 0,1% das amostras junto ao limite digital.')
    if lufs is not None and lufs < -20:
        faults.append('Volume integrado abaixo de -20 LUFS.')
    if snr is not None and snr < 12 and p10 > 0.003 and quiet_flatness is not None and quiet_flatness > 0.45:
        faults.append('Possível ruído de fundo: baixo contraste de energia e espectro plano em janelas de menor energia.')
    return {'lufs_integrado': lufs, 'fracao_clipping': clip_ratio,
            'contraste_energia_db': snr, 'rms_janelas_p10': float(p10), 'flatness_janelas_baixas': quiet_flatness,
            'falhas': faults, 'tratamentos': [],
            'limitacoes': ['O contraste de energia é apenas um indicador aproximado, não SNR calibrado.',
                           'Codec, voz robotizada e reverberação não são diagnosticados automaticamente.',
                           'Clipping não é revertido; ganhos são evitados quando detectado.']}


def analyze_samples(wav_path, ffmpeg, destination, seconds=10):
    """Salva até 10 s do início, meio e fim e compara indícios independentes."""
    destination = Path(destination)
    destination.mkdir(exist_ok=True)
    results = []
    with wave.open(str(wav_path), 'rb') as source:
        rate, total = source.getframerate(), source.getnframes()
        size = min(total, int(rate * seconds))
        starts = (0, max(0, (total - size) // 2), max(0, total - size))
        for name, start in zip(('inicio', 'meio', 'fim'), starts):
            source.setpos(start)
            path = destination / (name + '.wav')
            with wave.open(str(path), 'wb') as part:
                part.setnchannels(source.getnchannels())
                part.setsampwidth(source.getsampwidth())
                part.setframerate(rate)
                part.writeframes(source.readframes(size))
            report = analyze(path, ffmpeg)
            noise_assessed = report['contraste_energia_db'] is not None and report['flatness_janelas_baixas'] is not None
            results.append({'amostra': name, 'inicio_segundos': start / rate,
                            'duracao_segundos': size / rate, 'arquivo': str(Path('amostras') / path.name),
                            'lufs_integrado': report['lufs_integrado'], 'fracao_clipping': report['fracao_clipping'],
                            'contraste_energia_db': report['contraste_energia_db'],
                            'flatness_janelas_baixas': report['flatness_janelas_baixas'], 'falhas': report['falhas'],
                            'ruido_indicativo': any(item.startswith('Possível ruído') for item in report['falhas']) if noise_assessed else None})
    def state(report, prefix):
        return any(item.startswith(prefix) for item in report['falhas'])
    noise = [report['ruido_indicativo'] for report in results]
    low = [report['lufs_integrado'] < -20 if report['lufs_integrado'] is not None else None for report in results]
    clip = [state(report, 'Possível clipping') for report in results]
    def agreement(values):
        return 'indeterminada' if None in values else ('concordam' if len(set(values)) == 1 else 'divergem')
    return {'amostras': results, 'comparacao': {'volume': agreement(low), 'ruido': agreement(noise), 'clipping': agreement(clip)},
            'janelas_se_sobrepoem': total < rate * seconds * 3,
            'limite': 'Amostras podem não representar trechos intermediários; não são prova da qualidade de toda a gravação.'}


def treatment_plan(diagnostic):
    sample_report = diagnostic.get('analise_amostras')
    noise = any(x.startswith('Possível ruído') for x in diagnostic['falhas'])
    clipped = any(x.startswith('Possível clipping') for x in diagnostic['falhas'])
    low = diagnostic['lufs_integrado'] is not None and diagnostic['lufs_integrado'] < -20
    if sample_report:
        sample_list = sample_report['amostras']
        # Exigir concordância em amostras distintas evita tratar todo o arquivo
        # a partir de um único trecho suspeito ou de três janelas sobrepostas.
        independent = not sample_report['janelas_se_sobrepoem']
        noise = noise and independent and all(sample['ruido_indicativo'] is True for sample in sample_list)
        low = low and independent and all(sample['lufs_integrado'] is not None and sample['lufs_integrado'] < -20 for sample in sample_list)
        if not independent:
            diagnostic['limitacoes'].append('Arquivo curto: amostras sobrepostas; correções globais automáticas foram omitidas.')
        elif 'divergem' in sample_report['comparacao'].values() or 'indeterminada' in sample_report['comparacao'].values():
            diagnostic['limitacoes'].append('As amostras divergem ou são inconclusivas; confira trechos manualmente.')
    return {'cleanup': noise, 'volume': low and not clipped, 'clipped': clipped, 'low': low}


def process(source, output, diagnostic, ffmpeg, progress, plan=None):
    """Redução de ruído por blocos e normalização apenas se indicadas."""
    plan = plan if plan is not None else treatment_plan(diagnostic)
    noise, low, clipped = plan['cleanup'], plan['volume'], plan['clipped']
    intermediate = Path(output).with_name('audio_reducao_temporaria.wav')
    current = Path(source)
    try:
        if noise:
            progress({'stage': 'cleanup', 'action': 'Reduzindo ruído de fundo.', 'fraction': 0})
            import noisereduce as nr
            # Se não haverá ajuste de volume, escreve diretamente a faixa final.
            noise_output = intermediate if low else Path(output)
            with wave.open(str(source), 'rb') as reader, wave.open(str(noise_output), 'wb') as writer:
                writer.setparams(reader.getparams())
                total = reader.getnframes()
                while True:
                    data = reader.readframes(16000 * 20)
                    if not data:
                        break
                    samples = np.frombuffer(data, dtype='<i2').astype(np.float32) / 32768.0
                    if not np.any(samples):
                        writer.writeframes(data)
                        progress({'stage': 'cleanup', 'action': 'Reduzindo ruído de fundo.', 'fraction': reader.tell() / total if total else None})
                        continue
                    cleaned = nr.reduce_noise(y=samples, sr=16000, stationary=False, prop_decrease=0.65)
                    if not np.all(np.isfinite(cleaned)):
                        writer.writeframes(data)
                        diagnostic['limitacoes'].append('Um bloco foi mantido original porque a redução de ruído não gerou amostras válidas.')
                        progress({'stage': 'cleanup', 'action': 'Reduzindo ruído de fundo.', 'fraction': reader.tell() / total if total else None})
                        continue
                    writer.writeframes((np.clip(cleaned, -1, 0.999969) * 32768).astype('<i2').tobytes())
                    progress({'stage': 'cleanup', 'action': 'Reduzindo ruído de fundo.', 'fraction': reader.tell() / total if total else None})
            current = noise_output
            diagnostic['tratamentos'].append('Redução de ruído local noisereduce, intensidade moderada, em blocos de 20 s.')
        else:
            progress({'stage': 'cleanup', 'action': 'Limpeza não necessária ou sem dados suficientes; etapa pulada.', 'status': 'pulado'})
        if low:
            progress({'stage': 'volume', 'action': 'Ajustando volume baixo.', 'fraction': None})
            _run([ffmpeg, '-nostdin', '-y', '-i', str(current), '-af',
                  'acompressor=threshold=0.125:ratio=2:attack=20:release=250,loudnorm=I=-16:TP=-1.5:LRA=11',
                  '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', str(output)])
            diagnostic['tratamentos'].append('Compressão leve e loudnorm com alvo -16 LUFS.')
        else:
            progress({'stage': 'volume', 'action': 'Ajuste de volume não necessário ou não recomendado; etapa pulada.', 'status': 'pulado'})
            if current != Path(output):
                shutil.copyfile(current, output)
            if clipped and plan['low']:
                diagnostic['tratamentos'].append('Normalização de ganho omitida devido ao possível clipping.')
        if not diagnostic['tratamentos']:
            diagnostic['tratamentos'].append('Nenhum filtro: mantido áudio extraído sem alterações adicionais.')
    except Exception:
        # A pasta é nova para esta demanda; uma saída interrompida não deve
        # parecer uma faixa completa. A extração original continua disponível.
        if noise and not low and Path(output).exists():
            try:
                Path(output).unlink()
            except OSError:
                diagnostic['limitacoes'].append('Não foi possível remover a saída incompleta de áudio.')
        raise
    finally:
        if intermediate.exists():
            try:
                intermediate.unlink()
            except OSError:
                diagnostic['limitacoes'].append('Não foi possível remover o arquivo temporário de áudio.')


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')

