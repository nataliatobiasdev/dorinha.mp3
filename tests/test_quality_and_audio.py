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


class AudioTest(unittest.TestCase):
    def test_extraction_measurement_is_reused(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'source.wav'
            with wave.open(str(source), 'wb') as writer:
                writer.setnchannels(1)
                writer.setsampwidth(2)
                writer.setframerate(16000)
                writer.writeframes((np.ones(16000, dtype='<i2') * 300).tobytes())
            with patch.object(adaptive_audio, '_run', return_value='I: -25.0 LUFS') as command:
                measured = adaptive_audio.extract('ffmpeg', source, Path(folder) / 'out.wav')
                self.assertIn('ebur128', ' '.join(command.call_args.args[0]))
            with patch.object(adaptive_audio, '_run') as command:
                result = adaptive_audio.analyze(source, 'ffmpeg', integrated_lufs=measured)
                command.assert_not_called()
            self.assertEqual(result['lufs_integrado'], -25)

    def test_noise_only_writes_final_audio_without_intermediate(self):
        with tempfile.TemporaryDirectory() as folder:
            source, out = Path(folder) / 'source.wav', Path(folder) / 'out.wav'
            original = (np.ones(16000, dtype='<i2') * 300).tobytes()
            with wave.open(str(source), 'wb') as writer:
                writer.setnchannels(1)
                writer.setsampwidth(2)
                writer.setframerate(16000)
                writer.writeframes(original)
            fake = types.SimpleNamespace(reduce_noise=lambda y, **kwargs: y)
            plan = {'cleanup': True, 'volume': False, 'clipped': False, 'low': False}
            with patch.dict(sys.modules, {'noisereduce': fake}):
                adaptive_audio.process(source, out, {'tratamentos': [], 'limitacoes': []}, 'ffmpeg', lambda _: None, plan=plan)
            with wave.open(str(out), 'rb') as reader:
                self.assertEqual(reader.readframes(reader.getnframes()), original)
            self.assertFalse((Path(folder) / 'audio_reducao_temporaria.wav').exists())

    def test_disagreement_does_not_filter_whole_recording(self):
        with tempfile.TemporaryDirectory() as folder:
            source, out = Path(folder) / 'source.wav', Path(folder) / 'output.wav'
            source.write_bytes(b'original')
            report = {'falhas': ['Possível ruído de fundo', 'Volume integrado abaixo de -20 LUFS.'],
                      'tratamentos': [], 'limitacoes': [], 'lufs_integrado': -25,
                      'analise_amostras': {'janelas_se_sobrepoem': False,
                          'comparacao': {'volume': 'divergem', 'ruido': 'divergem', 'clipping': 'concordam'},
                          'amostras': [{'lufs_integrado': -25, 'falhas': ['Possível ruído'], 'ruido_indicativo': True},
                                       {'lufs_integrado': -18, 'falhas': [], 'ruido_indicativo': False},
                                       {'lufs_integrado': -25, 'falhas': ['Possível ruído'], 'ruido_indicativo': True}]}}
            with patch.object(adaptive_audio, '_run') as command:
                adaptive_audio.process(source, out, report, 'ffmpeg', lambda _: None)
                command.assert_not_called()
            self.assertEqual(out.read_bytes(), b'original')
            self.assertTrue(any('divergem' in item for item in report['limitacoes']))

    def test_samples_compare_different_sections(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'source.wav'
            with wave.open(str(source), 'wb') as writer:
                writer.setnchannels(1)
                writer.setsampwidth(2)
                writer.setframerate(16000)
                writer.writeframes(b'\0\0' * 16000 * 60)
            def analyze(path, ffmpeg):
                middle = Path(path).stem == 'meio'
                return {'lufs_integrado': -25 if middle else -16, 'fracao_clipping': 0,
                        'contraste_energia_db': 8 if middle else 20, 'flatness_janelas_baixas': 0.5,
                        'falhas': ['Possível ruído de fundo'] if middle else []}
            with patch.object(adaptive_audio, 'analyze', side_effect=analyze):
                report = adaptive_audio.analyze_samples(source, 'ffmpeg', Path(folder) / 'amostras')
            self.assertEqual([x['inicio_segundos'] for x in report['amostras']], [0, 25, 50])
            self.assertEqual(report['comparacao']['volume'], 'divergem')
            self.assertEqual(report['comparacao']['ruido'], 'divergem')
            self.assertFalse(report['janelas_se_sobrepoem'])
            inconclusive = {'lufs_integrado': None, 'fracao_clipping': 0,
                            'contraste_energia_db': None, 'flatness_janelas_baixas': None, 'falhas': []}
            with patch.object(adaptive_audio, 'analyze', return_value=inconclusive):
                report = adaptive_audio.analyze_samples(source, 'ffmpeg', Path(folder) / 'outras_amostras')
            self.assertEqual(report['comparacao']['ruido'], 'indeterminada')
            self.assertEqual(report['comparacao']['volume'], 'indeterminada')

    def test_low_clipped_audio_is_not_amplified(self):
        with tempfile.TemporaryDirectory() as folder:
            source, out = Path(folder) / 'source.wav', Path(folder) / 'out.wav'
            data = np.zeros(32000, dtype='<i2')
            data[:16000:100] = 32767
            with wave.open(str(source), 'wb') as writer:
                writer.setnchannels(1)
                writer.setsampwidth(2)
                writer.setframerate(16000)
                writer.writeframes(data.tobytes())
            with patch.object(adaptive_audio, '_run', return_value='I: -25.0 LUFS'):
                report = adaptive_audio.analyze(source, 'ffmpeg')
            self.assertGreater(report['fracao_clipping'], 0.001)
            self.assertEqual(report['lufs_integrado'], -25)
            with patch.object(adaptive_audio, '_run') as run:
                adaptive_audio.process(source, out, report, 'ffmpeg', lambda _: None)
                run.assert_not_called()
            self.assertEqual(source.read_bytes(), out.read_bytes())
            self.assertTrue(any('omitida' in x for x in report['tratamentos']))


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
            out = quality_gate.normalize('texto original', 'chave-ficticia', lambda _: None, {'falhas_audio': []})
        self.assertEqual(out['status'], 'REPROVADA')
        self.assertEqual(out['texto_normalizado'], 'Texto revisado.')
        self.assertEqual(out['trechos_atencao'], [{'trecho': 'Texto', 'motivo': 'baixa confiança'}])
        self.assertEqual(session.post.call_args.kwargs['json']['response_format'], {'type': 'json_object'})
        self.assertEqual(session.post.call_args.kwargs['json']['temperature'], 0.1)
        self.assertEqual(session.post.call_args.kwargs['timeout'], (10, 120))

    def test_malformed_or_incomplete_response_fails(self):
        with patch.object(quality_gate.requests, 'Session', return_value=self.session(self.response({'status': 'APROVADA'})), create=True):
            with self.assertRaises(ValueError):
                quality_gate.normalize('original', 'chave-ficticia', lambda _: None, {})

    def test_local_suspicion_downgrades_approval(self):
        result = {'status': 'APROVADA', 'score_coesao': 9, 'diagnostico_ia': 'Coeso.',
                  'alerta_documento': None, 'texto_normalizado': 'Texto.'}
        flags = quality_gate.local_flags('não não não não', [{'avg_logprob': -1.5}])
        self.assertEqual(len(flags['avisos']), 2)
        with patch.object(quality_gate.requests, 'Session', return_value=self.session(self.response(result)), create=True):
            out = quality_gate.normalize('não não não não', 'chave-ficticia', lambda _: None, {'confianca': flags})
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
            quality_gate.normalize('palavra ' * 1800, 'chave-ficticia', events.append, {})
        session_factory.assert_called_once()
        self.assertGreater(session.post.call_count, 1)
        self.assertEqual(events[-1]['fraction'], 1)

