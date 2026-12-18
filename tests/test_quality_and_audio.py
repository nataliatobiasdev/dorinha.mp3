import json
import sys
import tempfile
import types
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np
import adaptive_audio
try:
    import requests
except ImportError:
    sys.modules['requests'] = types.ModuleType('requests')
import quality_gate
import text_normalizer


FFMPEG = __import__('imageio_ffmpeg').get_ffmpeg_exe()


def write_wav(path, samples, channels=1):
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes((np.clip(samples, -1, 0.99997) * 32768).astype('<i2').tobytes())
    return path


def speechlike(seconds=12, seed=0):
    """Ruído de banda larga modulado em sílabas (4 Hz) com pausas: imita a estrutura da fala."""
    rng = np.random.default_rng(seed)
    t = np.arange(16000 * seconds) / 16000
    syllables = (np.sin(2 * np.pi * 4 * t) > 0.2) * (np.sin(2 * np.pi * 0.25 * t) > -0.6)
    return 0.25 * rng.standard_normal(t.size) * syllables + 0.0005 * rng.standard_normal(t.size)


class AudioTest(unittest.TestCase):
    def test_parse_loudness_summary(self):
        log = ('[Parsed_ebur128_0] t: 1 I: -30.0 LUFS LRA: 0.0 LU\n  Integrated loudness:\n    I:         -21.0 LUFS\n'
               '  Loudness range:\n    LRA:        11.8 LU\n  True peak:\n    Peak:        0.2 dBFS')
        self.assertEqual(adaptive_audio.parse_loudness(log),
                         {'lufs_integrado': -21.0, 'faixa_sonoridade_lu': 11.8, 'pico_real_dbfs': 0.2})

    def test_channel_mix_rules(self):
        self.assertEqual(adaptive_audio.choose_mix(1.0, 1.0, 0.9)['mixagem'], 'media')
        self.assertEqual(adaptive_audio.choose_mix(1.0, 0.9, -0.8)['mixagem'], 'esquerdo')   # fase invertida
        self.assertEqual(adaptive_audio.choose_mix(0.0001, 1.0, 0.0)['mixagem'], 'direito')  # canal mudo

    def test_extract_keeps_voice_when_channels_are_inverted(self):
        voice = speechlike(6)
        with tempfile.TemporaryDirectory() as folder:
            source = write_wav(Path(folder) / 'estereo.wav', np.stack([voice, -voice], axis=1).reshape(-1), channels=2)
            result = adaptive_audio.extract(FFMPEG, source, Path(folder) / 'mono.wav')
            with wave.open(str(Path(folder) / 'mono.wav'), 'rb') as r:
                mono = np.frombuffer(r.readframes(r.getnframes()), dtype='<i2').astype(float) / 32768
            self.assertFalse((Path(folder) / 'audio_canais_temporario.wav').exists())
        self.assertNotEqual(result['canais']['mixagem'], 'media')
        self.assertGreater(np.sqrt(np.mean(mono ** 2)), 0.05)   # a média teria zerado a voz
        self.assertIsNotNone(result['lufs_integrado'])

    def test_diagnosis_finds_hum_rumble_and_variation(self):
        t = np.arange(16000 * 30) / 16000
        voice = speechlike(30)
        voice[: t.size // 2] *= 0.15   # primeira metade bem mais baixa: falante longe
        hum = 0.01 * np.sin(2 * np.pi * 60 * t) + 0.005 * np.sin(2 * np.pi * 120 * t)
        with tempfile.TemporaryDirectory() as folder:
            report = adaptive_audio.analyze(write_wav(Path(folder) / 'a.wav', voice + hum), FFMPEG, integrated_lufs=-18)
            clean = adaptive_audio.analyze(write_wav(Path(folder) / 'b.wav', speechlike(30, 1)), FFMPEG, integrated_lufs=-18)
        self.assertIn('zumbido', report['problemas'])
        self.assertEqual(report['zumbido']['frequencia_hz'], 60)
        self.assertIn('nivel_variavel', report['problemas'])
        self.assertEqual(clean['problemas'], [])
        plan = adaptive_audio.treatment_plan(report)
        self.assertEqual(plan['zumbido_hz'], 60)
        self.assertEqual(plan['nivel'], 'dinamico')

    def test_plan_modes_and_conservative_noise(self):
        base = {'falhas': [], 'problemas': ['ruido', 'clipping'], 'lufs_integrado': -25, 'contraste_energia_db': 9,
                'limitacoes': [], 'tratamentos': []}
        off = adaptive_audio.treatment_plan(dict(base), mode='off')
        self.assertFalse(off['cleanup'] or off['volume'])
        samples = lambda votes: {'janelas_se_sobrepoem': False, 'comparacao': {'ruido': 'divergem'},
                                 'amostras': [{'ruido_indicativo': v} for v in votes]}
        majority = adaptive_audio.treatment_plan(dict(base, analise_amostras=samples([True, True, True, False, None])))
        minority = adaptive_audio.treatment_plan(dict(base, analise_amostras=samples([True, False, False, False, None])))
        self.assertEqual(majority['ruido'], 0.7)
        self.assertEqual(minority['ruido'], 0.0)
        self.assertTrue(majority['declip'])
        self.assertEqual(majority['nivel'], 'fixo')   # volume baixo agora é ajustado após recuperar o clipping

    def test_process_applies_chain_and_keeps_original(self):
        with tempfile.TemporaryDirectory() as folder:
            source = write_wav(Path(folder) / 'audio_original.wav', 0.1 * speechlike(8))
            before = source.read_bytes()
            report = {'tratamentos': [], 'limitacoes': []}
            plan = {'cleanup': True, 'highpass_hz': 70, 'zumbido_hz': 50, 'declip': True, 'ruido': 0.0,
                    'realce_voz': True, 'nivel': 'dinamico', 'passos': ['passo']}
            out = Path(folder) / 'audio_melhorado.wav'
            adaptive_audio.process(source, out, report, FFMPEG, lambda _: None, plan=plan)
            self.assertEqual(source.read_bytes(), before)
            self.assertTrue(out.exists())
            self.assertEqual(sorted(x.name for x in Path(folder).iterdir()), ['audio_melhorado.wav', 'audio_original.wav'])
            self.assertEqual(report['tratamentos'], ['passo'])
            off = Path(folder) / 'sem.wav'
            used = adaptive_audio.process(source, off, report, FFMPEG, lambda _: None, plan=adaptive_audio.treatment_plan({'problemas': []}, 'off'))
            self.assertEqual(Path(used), source)      # sem tratamento: usa o original, sem cópia
            self.assertFalse(off.exists())

    def test_failed_treatment_leaves_no_partial_output(self):
        with tempfile.TemporaryDirectory() as folder:
            source = write_wav(Path(folder) / 'a.wav', speechlike(2))
            out = Path(folder) / 'out.wav'
            with patch.object(adaptive_audio, '_run', side_effect=RuntimeError('falhou')):
                with self.assertRaises(RuntimeError):
                    adaptive_audio.process(source, out, {'tratamentos': [], 'limitacoes': []}, FFMPEG, lambda _: None,
                                           plan={'cleanup': True, 'highpass_hz': 70, 'nivel': None, 'passos': []})
            self.assertFalse(out.exists())

    def test_samples_cover_five_positions(self):
        with tempfile.TemporaryDirectory() as folder:
            source = write_wav(Path(folder) / 'source.wav', np.zeros(16000 * 100))
            report = adaptive_audio.analyze_samples(source, FFMPEG, Path(folder) / 'amostras')
        self.assertEqual([x['inicio_segundos'] for x in report['amostras']], [0, 21.25, 42.5, 63.75, 85])
        self.assertFalse(report['janelas_se_sobrepoem'])


class ProbeTest(unittest.TestCase):
    def test_choice_requires_margin_over_automatic(self):
        import audio_probe

        class Model:
            def __init__(self, scores):
                self.scores = scores
            def transcribe(self, path, **kwargs):
                with wave.open(str(path)) as wav:
                    if not wav.getnframes():
                        raise AssertionError('Amostra vazia')
                key = next((k for k in self.scores if Path(path).name.startswith(k)), 'sem_tratamento')
                seg = types.SimpleNamespace(start=0, end=10, avg_logprob=self.scores[key], text='ok')
                return iter([seg]), types.SimpleNamespace(duration_after_vad=10)

        diagnostic = {'problemas': ['abafada'], 'fracao_energia_acima_1khz': 0.01, 'lufs_integrado': -18,
                      'contraste_energia_db': 30, 'limitacoes': [], 'tratamentos': []}
        plan = adaptive_audio.treatment_plan(diagnostic)
        with tempfile.TemporaryDirectory() as folder:
            source = write_wav(Path(folder) / 'a.wav', speechlike(70))
            chosen, report = audio_probe.choose(source, diagnostic, plan, FFMPEG,
                                                Model({'sem_tratamento': -0.9, 'automatico': -0.6, 'realce_voz': -0.4}),
                                                lambda _: None, count=2, seconds=10)
            self.assertEqual(report['escolhido'], 'realce_voz')
            self.assertTrue(chosen['realce_voz'])
            _, report = audio_probe.choose(source, diagnostic, plan, FFMPEG,
                                           Model({'sem_tratamento': -0.9, 'automatico': -0.6, 'realce_voz': -0.59}),
                                           lambda _: None, count=2, seconds=10)
            self.assertEqual(report['escolhido'], 'automatico')
            self.assertEqual(len(report['trechos_segundos']), 2)


class GateTest(unittest.TestCase):
    def response(self, result):
        class Response:
            def raise_for_status(self): pass
            def json(self):
                return {'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(result)}}]}
        return Response()

    def session(self, response):
        from unittest.mock import MagicMock
        session = MagicMock()
        session.__enter__.return_value = session
        session.post.return_value = response
        return session

    def test_rejected_still_returns_normalized_text_and_attention(self):
        result = {'status': 'REPROVADA', 'score_coesao': 2, 'diagnostico_ia': 'Trecho incoerente.',
                  'alerta_documento': 'Confira o áudio.', 'texto_normalizado': 'Texto revisado.',
                  'trechos_atencao': [{'trecho': 'Texto', 'motivo': 'baixa confiança'}, 'lixo']}
        session = self.session(self.response(result))
        with patch.object(quality_gate.requests, 'Session', return_value=session, create=True):
            out = quality_gate.normalize('texto original', 'chave-ficticia', lambda _: None, {'falhas_audio': []}, provider='deepseek')
        self.assertEqual(out['status'], 'REPROVADA')
        self.assertEqual(out['texto_normalizado'], 'Texto revisado.')
        self.assertEqual(out['trechos_atencao'], [{'trecho': 'Texto', 'motivo': 'baixa confiança'}])
        self.assertEqual(session.post.call_args.kwargs['json']['response_format'], {'type': 'json_object'})
        self.assertEqual(session.post.call_args.kwargs['json']['temperature'], 0.1)
        self.assertEqual(session.post.call_args.kwargs['timeout'], (10, 120))

    def test_malformed_or_incomplete_response_fails(self):
        with patch.object(quality_gate.requests, 'Session', return_value=self.session(self.response({'status': 'APROVADA'})), create=True):
            with self.assertRaises(ValueError):
                quality_gate.normalize('original', 'chave-ficticia', lambda _: None, {}, provider='deepseek')

    def test_local_suspicion_downgrades_approval(self):
        result = {'status': 'APROVADA', 'score_coesao': 9, 'diagnostico_ia': 'Coeso.',
                  'alerta_documento': None, 'texto_normalizado': 'Não não não não.'}
        flags = quality_gate.local_flags('não não não não', [{'avg_logprob': -1.5}])
        self.assertEqual(len(flags['avisos']), 2)
        with patch.object(quality_gate.requests, 'Session', return_value=self.session(self.response(result)), create=True):
            out = quality_gate.normalize('não não não não', 'chave-ficticia', lambda _: None, {'confianca': flags}, provider='deepseek')
        self.assertEqual(out['status'], 'APROVADA_COM_RESSALVAS')

    def test_local_rejection_is_conservative(self):
        self.assertIsNone(quality_gate.local_rejection('Pode repetir?', [{'avg_logprob': -2.8}]))
        self.assertIsNotNone(quality_gate.local_rejection('x ' * 12, []))
        self.assertIsNotNone(quality_gate.local_rejection('texto', [{'avg_logprob': -3.0}] * 3))

    def test_multiple_chunks_reuse_session_and_preserve_progress(self):
        result = {'status': 'APROVADA', 'score_coesao': 8, 'diagnostico_ia': 'Coeso.',
                  'alerta_documento': None, 'texto_normalizado': 'Trecho revisado.'}
        session = self.session(self.response(result))
        events = []
        with patch.object(quality_gate.requests, 'Session', return_value=session, create=True) as session_factory:
            quality_gate.normalize('palavra ' * 1800, 'chave-ficticia', events.append, {}, provider='deepseek')
        session_factory.assert_called_once()
        self.assertGreater(session.post.call_count, 1)
        self.assertEqual(events[-1]['fraction'], 1)


class ProviderTest(unittest.TestCase):
    RESULT = {'status': 'APROVADA', 'score_coesao': 9, 'diagnostico_ia': 'Coeso.',
              'alerta_documento': None, 'texto_normalizado': 'Texto revisado.', 'trechos_atencao': []}

    def reply(self, code=200, body=None, text='', headers=None):
        from unittest.mock import MagicMock
        r = MagicMock()
        r.status_code, r.text, r.headers = code, text, headers or {}
        r.json.return_value = body
        return r

    def gemini_ok(self):
        return self.reply(body={'candidates': [{'finishReason': 'STOP',
                                                'content': {'parts': [{'text': json.dumps(self.RESULT)}]}}]})

    def session(self, *responses):
        from unittest.mock import MagicMock
        session = MagicMock()
        session.__enter__.return_value = session
        session.post.side_effect = list(responses)
        return session

    def test_gemini_is_default_and_uses_native_json_mode(self):
        session = self.session(self.gemini_ok())
        with patch.object(quality_gate.requests, 'Session', return_value=session, create=True):
            out = quality_gate.normalize('Texto.', 'AIza-ficticia', lambda _: None, {})
        url = session.post.call_args.args[0]
        self.assertIn('generativelanguage.googleapis.com', url)
        self.assertIn(quality_gate.PROVIDERS['gemini']['model'], url)
        self.assertEqual(session.post.call_args.kwargs['headers'], {'x-goog-api-key': 'AIza-ficticia'})
        self.assertEqual(session.post.call_args.kwargs['json']['generationConfig']['responseMimeType'], 'application/json')
        self.assertEqual(out['provedor'], 'gemini')

    def test_gemini_minute_limit_waits_and_retries(self):
        session = self.session(self.reply(429, text='quota per minute', headers={'Retry-After': '2'}), self.gemini_ok())
        events = []
        with patch.object(quality_gate.requests, 'Session', return_value=session, create=True), \
             patch.object(quality_gate, 'pause') as sleep:
            quality_gate.normalize('Texto.', 'k', events.append, {})
        sleep.assert_called_once_with(2.0)
        self.assertTrue(any('pausa' in e['action'] for e in events))

    def test_temporary_503_recovers_after_retry(self):
        session = self.session(self.reply(503), self.gemini_ok())
        events = []
        with patch.object(quality_gate.requests, 'Session', return_value=session), \
             patch.object(quality_gate, 'pause') as pause:
            result = quality_gate.normalize('Texto.', 'k', events.append, {})
        self.assertEqual(session.post.call_count, 2)
        pause.assert_called_once_with(8)
        self.assertTrue(any('temporariamente indisponível' in e['action'] for e in events))
        self.assertEqual(result['provedor'], 'gemini')

    def test_persistent_503_has_friendly_error(self):
        session = self.session(*[self.reply(503) for _ in range(5)])
        with patch.object(quality_gate.requests, 'Session', return_value=session), \
             patch.object(quality_gate, 'pause'):
            with self.assertRaisesRegex(quality_gate.ReviewUnavailable, 'temporariamente indisponível'):
                quality_gate.normalize('Texto.', 'k', lambda _: None, {})
        self.assertEqual(session.post.call_count, 5)

    def test_gemini_daily_quota_and_deepseek_balance_have_clear_messages(self):
        session = self.session(self.reply(429, text='GenerateRequestsPerDayPerProjectPerModel-FreeTier'))
        with patch.object(quality_gate.requests, 'Session', return_value=session, create=True):
            with self.assertRaisesRegex(ValueError, 'cota diária'):
                quality_gate.normalize('Texto.', 'k', lambda _: None, {})
        session = self.session(self.reply(402))
        with patch.object(quality_gate.requests, 'Session', return_value=session, create=True):
            with self.assertRaisesRegex(ValueError, 'saldo'):
                quality_gate.normalize('Texto.', 'k', lambda _: None, {}, provider='deepseek')

    def test_previous_context_is_sent_with_later_chunks(self):
        text = '\n\n'.join(['Frase longa de teste. ' * 300] * 3)
        session = self.session(*[self.gemini_ok() for _ in range(10)])
        with patch.object(quality_gate.requests, 'Session', return_value=session, create=True):
            quality_gate.normalize(text, 'k', lambda _: None, {})
        self.assertGreater(session.post.call_count, 1)
        last = json.loads(session.post.call_args.kwargs['json']['contents'][0]['parts'][0]['text'])
        self.assertEqual(last['contexto_anterior'], text.split('\n\n')[0].strip()[-400:])

    def test_chunks_keep_paragraphs_whole(self):
        text = '\n\n'.join(['a' * 40] * 5)
        pieces = list(quality_gate.chunks(text, 100))
        self.assertTrue(all(len(p) <= 100 for p in pieces))
        self.assertEqual('\n\n'.join(pieces), text)


class LocalTextTest(unittest.TestCase):
    def test_timestamped_version_marks_each_block(self):
        segs = [{'inicio': 0, 'fim': 2, 'texto': 'primeira frase.'}, {'inicio': 65, 'fim': 67, 'texto': 'segunda parte.'},
                {'inicio': 3700, 'fim': 3702, 'texto': 'final.'}]
        self.assertEqual(text_normalizer.timestamped_text(segs),
                         '[00:00] Primeira frase.\n\n[01:05] Segunda parte.\n\n[1:01:40] Final.')

    def test_flowing_text_paragraphs_and_cleanup(self):
        segs = [{'inicio': 0, 'fim': 2, 'texto': 'então a gente vai ver hoje'},
                {'inicio': 2.1, 'fim': 4, 'texto': 'é é sobre educação ,não, não é só isso.'},
                {'inicio': 6.5, 'fim': 8, 'texto': 'segundo ponto'},
                {'inicio': 8.2, 'fim': 9, 'texto': 'Legendas pela comunidade Amara.org'},
                {'inicio': 9.5, 'fim': 11, 'texto': 'a escola precisa mudar'}]
        out = text_normalizer.normalize_segments(segs)
        self.assertEqual(out, 'Então a gente vai ver hoje é sobre educação, não, não é só isso.\n\n'
                              'Segundo ponto Legendas pela comunidade Amara.org a escola precisa mudar.')

    def test_long_pause_breaks_even_without_period(self):
        segs = [{'inicio': 0, 'fim': 1, 'texto': 'primeira ideia'}, {'inicio': 6, 'fim': 7, 'texto': 'outra ideia'}]
        self.assertEqual(text_normalizer.normalize_segments(segs), 'Primeira ideia.\n\nOutra ideia.')


class GateCalibrationTest(unittest.TestCase):
    def write(self, folder, samples):
        path = Path(folder) / 'x.wav'
        with wave.open(str(path), 'wb') as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes((np.clip(samples, -1, 1) * 20000).astype('<i2').tobytes())
        return path

    def test_muffled_voice_is_detected_only_without_high_frequencies(self):
        t = np.arange(16000 * 4) / 16000
        envelope = (np.sin(2 * np.pi * 2 * t) > 0).astype(float) * 0.9 + 0.1
        rng = np.random.default_rng(0)
        with tempfile.TemporaryDirectory() as folder:
            muffled = adaptive_audio.analyze(self.write(folder, envelope * np.sin(2 * np.pi * 220 * t)), 'ffmpeg', integrated_lufs=-18)
            clear = adaptive_audio.analyze(self.write(folder, envelope * (0.5 * np.sin(2 * np.pi * 220 * t) + 0.3 * rng.standard_normal(t.size))), 'ffmpeg', integrated_lufs=-18)
        self.assertTrue(any(f.startswith('Voz abafada') for f in muffled['falhas']))
        self.assertFalse(any(f.startswith('Voz abafada') for f in clear['falhas']))

    def test_low_speech_coverage_warns(self):
        segs = [{'inicio': 0, 'fim': 50, 'avg_logprob': -0.3, 'no_speech_prob': 0.1}]
        self.assertTrue(any('fala detectada' in w for w in quality_gate.local_flags('texto', segs, 100)['avisos']))
        self.assertFalse(quality_gate.local_flags('texto', segs, 55)['avisos'])


class ReviewParsingTest(unittest.TestCase):
    def setUp(self):
        import quality_gate
        self.q = quality_gate
        self.ok = {'status': 'APROVADA', 'score_coesao': 8, 'diagnostico_ia': 'Bom.', 'alerta_documento': None,
                   'trechos_atencao': [], 'texto_normalizado': 'Texto revisado.'}

    def test_accepts_fences_text_around_and_small_variations(self):
        import json
        variant = dict(self.ok, score_coesao='7,5', alerta_documento='', diagnostico_ia='')
        content = 'Aqui está:\n```json\n' + json.dumps(variant) + '\n```'
        result = self.q.parse_result(content)
        self.assertEqual((result['score_coesao'], result['alerta_documento']), (7.5, None))
        self.assertTrue(result['diagnostico_ia'])

    def test_rejects_missing_text(self):
        import json
        with self.assertRaises(ValueError):
            self.q.parse_result(json.dumps(dict(self.ok, texto_normalizado='')))

    def test_invalid_reply_is_requested_again(self):
        import json
        replies = iter([('{"status": "APROV', True), (json.dumps(self.ok), True)])
        with patch.object(self.q, '_ask', side_effect=lambda *a, **k: next(replies)):
            result = self.q.normalize('Um texto.', 'k', lambda e: None, {}, provider='gemini')
        self.assertEqual(result['texto_normalizado'], 'Texto revisado.')

    def test_gives_up_after_retries_without_exposing_private_text(self):
        with patch.object(self.q, '_ask', return_value=('não é json', True)) as ask:
            with self.assertRaises(ValueError) as caught:
                self.q.normalize('Um texto.', 'k', lambda e: None, {}, provider='gemini')
        self.assertEqual(ask.call_count, self.q.INVALID_RETRIES + 1)
        self.assertIsNone(caught.exception.__cause__)
        self.assertNotIn('não é json', str(caught.exception))
