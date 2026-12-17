"""Diagnóstico e tratamento locais e adaptativos para áudio de fala mono 16 kHz.

Diagnóstico: canais, sonoridade (LUFS, LRA, pico real), clipping, deslocamento DC, piso de
ruído e contraste, zumbido da rede elétrica, ruído grave, voz abafada, largura de banda,
variação de nível entre falantes e definição das sílabas (eco ou ruído constante).

Tratamento: uma cadeia montada a partir do diagnóstico (passa-altas, filtros de zumbido,
recuperação de clipping, redução de ruído, realce da voz, nivelamento dinâmico e limitador).
Cada passo tem um motivo registrado em diagnostico_audio.json.
"""
import json
import math
import re
from job_control import checkpoint, save_text
import subprocess
import wave
from pathlib import Path

import numpy as np

RATE = 16000
FRAME = 320            # 20 ms; bins de 50 Hz
SILENCE_DB = -70.0     # abaixo disso é silêncio digital (não entra no piso de ruído)

# Limites dos indicadores. Os marcados como "indicativo" não são medições calibradas.
LIMITS = {
    'clipping': 0.001,          # fração de amostras no limite digital
    'volume_baixo_lufs': -20.0,
    'volume_alto_lufs': -9.0,
    'contraste_ruido_db': 15.0,  # fala (p90) menos piso (p10)
    'flatness_ruido': 0.4,
    'zumbido_db': 10.0,          # pico sobre a vizinhança em 50/60 Hz e harmônicos
    'grave_fracao': 0.30,        # energia abaixo de 100 Hz nos trechos de fala
    'abafada_fracao': 0.03,      # energia acima de 1 kHz nos trechos de fala
    'banda_hz': 3800.0,          # banda útil (telefone/compressão forte)
    'variacao_nivel_db': 15.0,   # p90 - p10 do nível por segundo de fala
    'definicao_silabas_db': 15.0,  # indicativo: profundidade de modulação mediana
    'dc': 0.01,
}


def _run(command):
    checkpoint()
    with subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as proc:
        try:
            while True:
                checkpoint()
                try:
                    _, stderr = proc.communicate(timeout=0.3)
                    break
                except subprocess.TimeoutExpired:
                    continue
        except BaseException:
            proc.kill()
            proc.communicate()
            raise
    if proc.returncode:
        raise RuntimeError('O FFmpeg não conseguiu processar o áudio.')
    return stderr.decode('utf-8', errors='replace')


def _finite(value):
    return float(value) if value is not None and math.isfinite(value) else None


# ── Extração ─────────────────────────────────────────────────────────────

def parse_lufs(log):
    matches = re.findall(r'I:\s*(-?\d+(?:\.\d+)?)\s*LUFS', log)
    value = float(matches[-1]) if matches else None
    return value if value is not None and math.isfinite(value) and value > -70 else None


def parse_loudness(log):
    lra = re.findall(r'LRA:\s*(-?\d+(?:\.\d+)?)\s*LU\b', log)
    peak = re.findall(r'Peak:\s*(-?(?:\d+(?:\.\d+)?|inf))\s*dBFS', log)
    peak_value = float(peak[-1]) if peak and peak[-1] not in ('-inf', 'inf') else None
    return {'lufs_integrado': parse_lufs(log), 'faixa_sonoridade_lu': float(lra[-1]) if lra else None,
            'pico_real_dbfs': peak_value}


def measure_loudness(ffmpeg, path):
    return parse_loudness(_run([ffmpeg, '-nostdin', '-hide_banner', '-nostats', '-i', str(path),
                                '-filter_complex', 'ebur128=peak=true', '-f', 'null', '-']))


def _channel_stats(path):
    ll = rr = lr = 0.0
    with wave.open(str(path), 'rb') as audio:
        while True:
            checkpoint()
            data = audio.readframes(RATE * 10)
            if not data:
                break
            x = np.frombuffer(data, dtype='<i2').astype(np.float64).reshape(-1, 2) / 32768.0
            ll += float(np.dot(x[:, 0], x[:, 0]))
            rr += float(np.dot(x[:, 1], x[:, 1]))
            lr += float(np.dot(x[:, 0], x[:, 1]))
    return ll, rr, lr


def choose_mix(ll, rr, lr):
    """Decide como juntar os canais: a média pode apagar a voz se um canal estiver invertido."""
    if ll <= 1e-9 and rr <= 1e-9:
        return {'mixagem': 'media', 'correlacao': None, 'diferenca_nivel_db': None}
    corr = lr / math.sqrt(ll * rr) if ll > 1e-9 and rr > 1e-9 else 0.0
    diff = 10 * math.log10((ll + 1e-12) / (rr + 1e-12))
    louder = 'esquerdo' if diff >= 0 else 'direito'
    if abs(diff) >= 20:
        mix, reason = louder, 'Um canal está quase mudo; usado só o canal com a voz.'
    elif corr <= -0.3:
        mix, reason = louder, 'Canais com fase invertida; juntar apagaria a voz. Usado um canal só.'
    else:
        mix, reason = 'media', None
    return {'mixagem': mix, 'correlacao': round(corr, 3), 'diferenca_nivel_db': round(diff, 1), 'motivo': reason}


def extract(ffmpeg, source, target):
    """Extrai em estéreo, escolhe a mixagem segura para mono e mede a sonoridade do resultado."""
    target = Path(target)
    stereo = target.with_name('audio_canais_temporario.wav')
    try:
        _run([ffmpeg, '-nostdin', '-hide_banner', '-nostats', '-y', '-i', str(source), '-vn',
              '-ac', '2', '-ar', str(RATE), '-c:a', 'pcm_s16le', str(stereo)])
        channels = choose_mix(*_channel_stats(stereo))
        with wave.open(str(stereo), 'rb') as reader, wave.open(str(target), 'wb') as writer:
            writer.setnchannels(1)
            writer.setsampwidth(2)
            writer.setframerate(RATE)
            while True:
                checkpoint()
                data = reader.readframes(RATE * 10)
                if not data:
                    break
                x = np.frombuffer(data, dtype='<i2').astype(np.int32).reshape(-1, 2)
                mono = {'esquerdo': x[:, 0], 'direito': x[:, 1]}.get(channels['mixagem'], (x[:, 0] + x[:, 1]) // 2)
                writer.writeframes(np.clip(mono, -32768, 32767).astype('<i2').tobytes())
    finally:
        if stereo.exists():
            stereo.unlink()
    loudness = measure_loudness(ffmpeg, target)
    loudness['canais'] = channels
    return loudness


# ── Diagnóstico ──────────────────────────────────────────────────────────

def _hum_score(spectrum, base):
    """dB do pico em base, 2·base e 3·base sobre a mediana da vizinhança (espectro de 1 Hz)."""
    scores = []
    for k in (1, 2, 3):
        f = base * k
        if f + 12 >= len(spectrum):
            break
        neighbors = np.concatenate([spectrum[f - 12:f - 2], spectrum[f + 3:f + 13]])
        scores.append(10 * math.log10((spectrum[f - 1:f + 2].max() + 1e-18) / (np.median(neighbors) + 1e-18)))
    return float(np.mean(scores)) if scores else 0.0


def analyze(wav_path, ffmpeg, integrated_lufs=None, loudness=None):
    """Indicadores por janelas de 20 ms. Contraste e definição são aproximações, não SNR calibrado."""
    rms, flatness, bands, clipped, count, total = [], [], [], 0, 0, 0.0
    spec_sum = np.zeros(FRAME // 2 + 1)
    spec_frames = 0
    hum_spec, hum_blocks = np.zeros(RATE // 2 + 1), 0
    with wave.open(str(wav_path), 'rb') as audio:
        if audio.getnchannels() != 1 or audio.getsampwidth() != 2 or audio.getframerate() != RATE:
            raise ValueError('O áudio extraído deve ser PCM mono de 16 kHz.')
        while True:
            checkpoint()
            data = audio.readframes(RATE * 10)
            if not data:
                break
            samples = np.frombuffer(data, dtype='<i2').astype(np.float32) / 32768.0
            count += samples.size
            total += float(samples.sum(dtype=np.float64))
            clipped += int(np.count_nonzero(np.abs(samples) >= 0.999))
            if samples.size >= RATE:
                window = samples[:RATE] * np.hanning(RATE)
                hum_spec += np.abs(np.fft.rfft(window)) ** 2
                hum_blocks += 1
            usable = len(samples) // FRAME * FRAME
            if usable:
                frames = samples[:usable].reshape(-1, FRAME)
                frame_rms = np.sqrt(np.mean(frames ** 2, axis=1))
                rms.extend(frame_rms.tolist())
                spectrum = np.abs(np.fft.rfft(frames * np.hanning(FRAME), axis=1)) ** 2 + 1e-12
                flatness.extend((np.exp(np.mean(np.log(spectrum), axis=1)) / np.mean(spectrum, axis=1)).tolist())
                energy = spectrum.sum(axis=1)
                # <100 Hz | 100 Hz–1 kHz | 1–4 kHz | 4–8 kHz
                bands.extend(np.stack([spectrum[:, :2].sum(1), spectrum[:, 2:20].sum(1),
                                       spectrum[:, 20:80].sum(1), spectrum[:, 80:].sum(1)], axis=1)
                             .__truediv__(energy[:, None]).tolist())
                loud = frame_rms > 10 ** (-45 / 20)
                if loud.any():
                    spec_sum += spectrum[loud].sum(axis=0)
                    spec_frames += int(loud.sum())
    if not count:
        raise ValueError('O arquivo não contém amostras de áudio.')
    rms = np.asarray(rms, dtype=np.float64)
    flatness = np.asarray(flatness, dtype=np.float64)
    bands = np.asarray(bands, dtype=np.float64).reshape(-1, 4)
    db = 20 * np.log10(rms + 1e-12)
    active = db > SILENCE_DB
    clip_ratio = clipped / count
    dc = total / count

    snr = noise_floor = speech_level = quiet_flatness = None
    high_ratio = low_ratio = mod_depth = variation = bandwidth = None
    if active.sum() >= 50:
        ad = db[active]
        noise_floor, speech_level = float(np.percentile(ad, 10)), float(np.percentile(ad, 90))
        snr = speech_level - noise_floor
        quiet = active & (db <= np.percentile(ad, 20))
        quiet_flatness = float(np.median(flatness[quiet])) if quiet.any() else None
        speech = active & (db >= np.percentile(ad, 60)) & (db > noise_floor + 6)
        if speech.sum() >= 25:
            high_ratio = float(np.median(bands[speech, 2] + bands[speech, 3]))
            low_ratio = float(np.median(bands[speech, 0]))
        # Profundidade de modulação em janelas de 2 s: fala nítida alterna sílabas e pausas;
        # eco e ruído constante "enchem" as pausas e reduzem essa diferença.
        depths = []
        for start in range(0, len(db) - 100 + 1, 100):
            w, a = db[start:start + 100], active[start:start + 100]
            if a.mean() > 0.9 and np.percentile(w, 90) > noise_floor + 10:
                depths.append(np.percentile(w, 95) - np.percentile(w, 10))
        mod_depth = float(np.median(depths)) if len(depths) >= 3 else None
        # Nível por segundo de fala: diferença entre falantes perto e longe do microfone.
        seconds = len(rms) // 50
        if seconds:
            sec_db = 10 * np.log10(np.mean(rms[:seconds * 50].reshape(seconds, 50) ** 2, axis=1) + 1e-12)
            spoken = sec_db[sec_db > noise_floor + 6]
            if len(spoken) >= 10:
                variation = float(np.percentile(spoken, 90) - np.percentile(spoken, 10))
    if spec_frames:
        avg = spec_sum / spec_frames
        rel = 10 * np.log10(avg / avg.max())
        above = np.nonzero(rel > -50)[0]
        bandwidth = float(above.max() * (RATE / FRAME)) if len(above) else None
    hum = None
    if hum_blocks:
        hum_avg = hum_spec / hum_blocks
        scores = {50: _hum_score(hum_avg, 50), 60: _hum_score(hum_avg, 60)}
        best = max(scores, key=scores.get)
        hum = {'frequencia_hz': best if scores[best] >= LIMITS['zumbido_db'] else None,
               'pico_db_50': round(scores[50], 1), 'pico_db_60': round(scores[60], 1)}

    if loudness is None:
        loudness = ({'lufs_integrado': integrated_lufs, 'faixa_sonoridade_lu': None, 'pico_real_dbfs': None}
                    if integrated_lufs is not None else measure_loudness(ffmpeg, wav_path))
    lufs = loudness.get('lufs_integrado')

    faults, codes = [], []
    def fault(code, text):
        codes.append(code)
        faults.append(text)
    if clip_ratio >= LIMITS['clipping']:
        fault('clipping', 'Possível clipping: pelo menos 0,1% das amostras junto ao limite digital.')
    if lufs is not None and lufs < LIMITS['volume_baixo_lufs']:
        fault('volume_baixo', 'Volume integrado abaixo de -20 LUFS.')
    if lufs is not None and lufs > LIMITS['volume_alto_lufs']:
        fault('volume_alto', 'Volume integrado muito alto (acima de -9 LUFS).')
    if (snr is not None and snr < LIMITS['contraste_ruido_db'] and noise_floor > -55
            and quiet_flatness is not None and quiet_flatness > LIMITS['flatness_ruido']):
        fault('ruido', 'Possível ruído de fundo: pouco contraste entre fala e pausas e espectro plano nas pausas.')
    if hum and hum['frequencia_hz']:
        fault('zumbido', f"Zumbido da rede elétrica em {hum['frequencia_hz']} Hz e harmônicos.")
    if low_ratio is not None and low_ratio > LIMITS['grave_fracao']:
        fault('grave', 'Ruído grave forte (vento, vibração, ar-condicionado ou microfone na mesa).')
    if high_ratio is not None and high_ratio < LIMITS['abafada_fracao']:
        fault('abafada', 'Voz abafada: quase não há energia acima de 1 kHz, onde ficam as consoantes. '
                         'Microfone distante, coberto ou gravação comprimida; prefira o modelo large-v3 ou large-v3-turbo.')
    if bandwidth is not None and bandwidth < LIMITS['banda_hz']:
        fault('banda', f'Banda limitada a cerca de {bandwidth / 1000:.1f} kHz (telefone, videochamada ou compressão forte).')
    if variation is not None and variation > LIMITS['variacao_nivel_db']:
        fault('nivel_variavel', 'O volume da fala varia muito ao longo da gravação (pessoas perto e longe do microfone).')
    if mod_depth is not None and mod_depth < LIMITS['definicao_silabas_db']:
        fault('pouca_definicao', 'Sílabas pouco definidas: possível eco da sala ou ruído constante (indicativo).')
    if abs(dc) > LIMITS['dc']:
        fault('dc', 'Deslocamento DC no sinal (defeito de gravação; removido pelo filtro passa-altas).')

    limitations = ['Contraste e definição das sílabas são indicadores aproximados, não medições calibradas.',
                   'Reverberação e voz robotizada não são removidas; só sinalizadas quando há indício.']
    silence = float(1 - active.mean()) if len(active) else None
    if silence is not None and silence > 0.5:
        limitations.append('Mais da metade da gravação é silêncio digital.')
    return {'lufs_integrado': lufs, 'faixa_sonoridade_lu': loudness.get('faixa_sonoridade_lu'),
            'pico_real_dbfs': loudness.get('pico_real_dbfs'), 'fracao_clipping': clip_ratio,
            'deslocamento_dc': dc, 'fracao_silencio_digital': silence,
            'piso_ruido_dbfs': _finite(noise_floor), 'nivel_fala_dbfs': _finite(speech_level),
            'contraste_energia_db': _finite(snr), 'rms_janelas_p10': float(10 ** (noise_floor / 20)) if noise_floor is not None else 0.0,
            'flatness_janelas_baixas': quiet_flatness, 'fracao_energia_acima_1khz': high_ratio,
            'fracao_energia_abaixo_100hz': low_ratio, 'largura_banda_hz': bandwidth,
            'variacao_nivel_db': _finite(variation), 'definicao_silabas_db': _finite(mod_depth), 'zumbido': hum,
            'falhas': faults, 'problemas': codes, 'tratamentos': [], 'limitacoes': limitations}


def analyze_samples(wav_path, ffmpeg, destination, seconds=15):
    """Salva até 15 s em cinco pontos (0, 25, 50, 75 e 100%) e compara os indícios."""
    destination = Path(destination)
    destination.mkdir(exist_ok=True)
    results = []
    names = ('inicio', 'quarto', 'meio', 'tres_quartos', 'fim')
    with wave.open(str(wav_path), 'rb') as source:
        rate, total = source.getframerate(), source.getnframes()
        size = min(total, int(rate * seconds))
        for name, fraction in zip(names, (0, .25, .5, .75, 1)):
            start = int((total - size) * fraction)
            if results and start == previous:
                continue
            previous = start
            checkpoint()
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
                            'flatness_janelas_baixas': report['flatness_janelas_baixas'],
                            'fracao_energia_acima_1khz': report.get('fracao_energia_acima_1khz'),
                            'falhas': report['falhas'],
                            'ruido_indicativo': any(item.startswith('Possível ruído') for item in report['falhas']) if noise_assessed else None})
    def state(report, prefix):
        return any(item.startswith(prefix) for item in report['falhas'])
    noise = [r['ruido_indicativo'] for r in results]
    low = [r['lufs_integrado'] < -20 if r['lufs_integrado'] is not None else None for r in results]
    clip = [state(r, 'Possível clipping') for r in results]
    muffled = [r['fracao_energia_acima_1khz'] < LIMITS['abafada_fracao'] if r.get('fracao_energia_acima_1khz') is not None else None
               for r in results]
    def agreement(values):
        known = [v for v in values if v is not None]
        if not known:
            return 'indeterminada'
        return 'concordam' if len(set(known)) == 1 and len(known) == len(values) else (
            'divergem' if len(set(known)) > 1 else 'indeterminada')
    return {'amostras': results,
            'comparacao': {'volume': agreement(low), 'ruido': agreement(noise), 'clipping': agreement(clip),
                           'abafada': agreement(muffled)},
            'janelas_se_sobrepoem': total < rate * seconds * len(names),
            'limite': 'Amostras podem não representar trechos intermediários; não são prova da qualidade de toda a gravação.'}


# ── Plano de tratamento ──────────────────────────────────────────────────

def _noise_strength(snr):
    if snr is None:
        return 0.6
    return 0.8 if snr < 8 else (0.7 if snr < 12 else 0.55)


def treatment_plan(diagnostic, mode='auto'):
    """Monta os passos a partir do diagnóstico. mode: 'auto', 'testar' (mesmo plano, depois validado) ou 'off'."""
    codes = set(diagnostic.get('problemas') or [])
    # Compatibilidade com diagnósticos antigos que só têm o texto das falhas.
    for prefix, code in (('Possível ruído', 'ruido'), ('Possível clipping', 'clipping')):
        if any(x.startswith(prefix) for x in diagnostic.get('falhas', [])):
            codes.add(code)
    lufs = diagnostic.get('lufs_integrado')
    low = lufs is not None and lufs < LIMITS['volume_baixo_lufs']
    clipped = 'clipping' in codes
    plan = {'modo': mode, 'highpass_hz': None, 'zumbido_hz': None, 'declip': False, 'ruido': 0.0,
            'realce_voz': False, 'nivel': None, 'clipped': clipped, 'low': low, 'passos': []}
    if mode == 'off':
        plan.update(cleanup=False, volume=False)
        plan['passos'].append('Tratamento desligado pela pessoa usuária.')
        return plan

    samples = diagnostic.get('analise_amostras')
    noise_ok = 'ruido' in codes
    if samples:
        independent = not samples['janelas_se_sobrepoem']
        votes = [s['ruido_indicativo'] for s in samples['amostras'] if s['ruido_indicativo'] is not None]
        # Ruído só é tratado se a maioria das amostras independentes concordar com o arquivo inteiro.
        noise_ok = noise_ok and independent and bool(votes) and sum(votes) / len(votes) >= 0.6
        if not independent:
            diagnostic['limitacoes'].append('Arquivo curto: amostras sobrepostas; a redução de ruído automática foi omitida.')
        elif 'divergem' in samples['comparacao'].values():
            diagnostic['limitacoes'].append('As amostras divergem; o tratamento segue o arquivo inteiro. Confira trechos manualmente.')

    plan['highpass_hz'] = 100 if 'grave' in codes else 70
    plan['passos'].append(f"Passa-altas em {plan['highpass_hz']} Hz: remove ruído grave e deslocamento DC sem afetar a voz.")
    if 'zumbido' in codes and diagnostic.get('zumbido'):
        plan['zumbido_hz'] = diagnostic['zumbido']['frequencia_hz']
        plan['passos'].append(f"Filtros rejeita-faixa em {plan['zumbido_hz']} Hz e harmônicos contra o zumbido.")
    if clipped:
        plan['declip'] = True
        plan['passos'].append('Recuperação de clipping (adeclip).')
    if noise_ok:
        plan['ruido'] = _noise_strength(diagnostic.get('contraste_energia_db'))
        plan['passos'].append(f"Redução de ruído adaptativa (intensidade {plan['ruido']:.2f}).")
    if 'nivel_variavel' in codes:
        plan['nivel'] = 'dinamico'
        plan['passos'].append('Nivelamento dinâmico: aproxima o volume de quem fala perto e longe do microfone.')
    elif low or 'volume_alto' in codes:
        plan['nivel'] = 'fixo'
        plan['passos'].append('Normalização de volume para -18 LUFS.')
    plan.update(cleanup=True, volume=plan['nivel'] is not None)
    return plan


def variants(plan, diagnostic):
    """Planos alternativos para o teste de trechos (modo 'testar')."""
    codes = set(diagnostic.get('problemas') or [])
    out = [('sem_tratamento', 'Sem tratamento', treatment_plan(diagnostic, 'off')), ('automatico', 'Automático', plan)]
    high = diagnostic.get('fracao_energia_acima_1khz')
    if codes & {'abafada', 'banda', 'pouca_definicao'} or (high is not None and high < 0.08):
        p = json.loads(json.dumps(plan))
        p.update(realce_voz=True, nivel=p['nivel'] or 'dinamico', volume=True, cleanup=True)
        p['passos'] = p['passos'] + ['Realce da faixa das consoantes (1,5–4 kHz) e nivelamento dinâmico.']
        out.append(('realce_voz', 'Realce da voz', p))
    snr = diagnostic.get('contraste_energia_db')
    if 'ruido' in codes or (snr is not None and snr < 20):
        p = json.loads(json.dumps(plan))
        p.update(ruido=0.85, cleanup=True)
        p['passos'] = [x for x in p['passos'] if not x.startswith('Redução de ruído')] + ['Redução de ruído forte (intensidade 0,85).']
        out.append(('ruido_forte', 'Redução de ruído forte', p))
    return out


def cleanup_filters(plan):
    filters = []
    if plan.get('highpass_hz'):
        filters.append(f"highpass=f={plan['highpass_hz']}:poles=2")
    if plan.get('zumbido_hz'):
        base = plan['zumbido_hz']
        filters += [f'bandreject=f={base * k}:width_type=q:w=25' for k in (1, 2, 3, 4)]
    if plan.get('declip'):
        filters.append('adeclip')
    if plan.get('realce_voz'):
        filters += ['equalizer=f=2000:t=q:w=1.0:g=6', 'equalizer=f=3500:t=q:w=1.2:g=6']
    return filters


def level_filters(plan):
    if plan.get('nivel') == 'dinamico':
        return ['dynaudnorm=f=250:g=15:p=0.9:m=12', 'loudnorm=I=-18:TP=-2:LRA=11', 'alimiter=limit=0.89:level=false']
    if plan.get('nivel') == 'fixo':
        return ['acompressor=threshold=0.125:ratio=2:attack=20:release=250', 'loudnorm=I=-18:TP=-2:LRA=11',
                'alimiter=limit=0.89:level=false']
    return []


def _ffmpeg_filter(ffmpeg, source, target, filters):
    _run([ffmpeg, '-nostdin', '-hide_banner', '-nostats', '-y', '-i', str(source), '-af', ','.join(filters),
          '-ac', '1', '-ar', str(RATE), '-c:a', 'pcm_s16le', str(target)])


def _reduce_noise(source, target, strength, diagnostic, progress):
    import noisereduce as nr
    with wave.open(str(source), 'rb') as reader, wave.open(str(target), 'wb') as writer:
        writer.setparams(reader.getparams())
        total = reader.getnframes()
        while True:
            checkpoint()
            data = reader.readframes(RATE * 20)
            if not data:
                break
            samples = np.frombuffer(data, dtype='<i2').astype(np.float32) / 32768.0
            if np.any(samples):
                cleaned = nr.reduce_noise(y=samples, sr=RATE, stationary=False, prop_decrease=strength)
                if np.all(np.isfinite(cleaned)):
                    data = (np.clip(cleaned, -1, 0.999969) * 32768).astype('<i2').tobytes()
                else:
                    diagnostic['limitacoes'].append('Um bloco foi mantido original porque a redução de ruído não gerou amostras válidas.')
            writer.writeframes(data)
            progress({'stage': 'cleanup', 'action': 'Reduzindo ruído de fundo.', 'fraction': reader.tell() / total if total else None})


def process(source, output, diagnostic, ffmpeg, progress, plan=None):
    """Aplica o plano: filtros de limpeza → redução de ruído → nível. Mantém o original intacto.

    Devolve o caminho do áudio a transcrever: o próprio original quando nada foi aplicado.
    """
    plan = plan if plan is not None else treatment_plan(diagnostic)
    output = Path(output)
    temps = [output.with_name('audio_etapa1_temporario.wav'), output.with_name('audio_etapa2_temporario.wav')]
    current = Path(source)
    try:
        filters = cleanup_filters(plan) if plan.get('cleanup', True) else []
        noise = plan.get('ruido', 0.0) if plan.get('cleanup', True) else 0.0
        if filters or noise:
            if filters:
                progress({'stage': 'cleanup', 'action': 'Aplicando filtros de limpeza.', 'fraction': None})
                _ffmpeg_filter(ffmpeg, current, temps[0], filters)
                current = temps[0]
            if noise:
                progress({'stage': 'cleanup', 'action': 'Reduzindo ruído de fundo.', 'fraction': 0})
                _reduce_noise(current, temps[1], noise, diagnostic, progress)
                current = temps[1]
        else:
            progress({'stage': 'cleanup', 'action': 'Limpeza não necessária ou desligada; etapa pulada.', 'status': 'pulado'})
        levels = level_filters(plan)
        if levels:
            progress({'stage': 'volume', 'action': 'Ajustando o volume da fala.', 'fraction': None})
            _ffmpeg_filter(ffmpeg, current, output, levels)
        else:
            progress({'stage': 'volume', 'action': 'Ajuste de volume não necessário; etapa pulada.', 'status': 'pulado'})
            if current == Path(source):
                output = current          # nada aplicado: o áudio extraído serve como está
            else:
                current.replace(output)
        diagnostic['filtros_aplicados'] = bool(filters or noise or levels)
        diagnostic['tratamentos'].extend(plan.get('passos') if (filters or noise or levels) else [])
        if not diagnostic['tratamentos']:
            diagnostic['tratamentos'].append('Nenhum filtro: mantido áudio extraído sem alterações adicionais.')
    except Exception:
        # Uma saída interrompida não deve parecer uma faixa completa; a extração original continua disponível.
        if output.exists() and output != Path(source):
            try:
                output.unlink()
            except OSError:
                diagnostic['limitacoes'].append('Não foi possível remover a saída incompleta de áudio.')
        raise
    finally:
        for temp in temps:
            if temp.exists():
                try:
                    temp.unlink()
                except OSError:
                    diagnostic['limitacoes'].append('Não foi possível remover um arquivo temporário de áudio.')
    return output   # caminho do áudio a transcrever


def write_json(path, data):
    save_text(path, json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))
