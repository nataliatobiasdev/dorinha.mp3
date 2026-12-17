import json
import sys
import tempfile
import types
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pipeline  # noqa: E402


class DocumentStub:
    def add_heading(self, *args, **kwargs): pass
    def add_paragraph(self, *args, **kwargs):
        from unittest.mock import MagicMock
        return MagicMock()
    def add_page_break(self): pass
    def save(self, path): Path(path).write_text('documento', encoding='utf-8')


class WhisperStub:
    def __init__(self, *args, **kwargs): pass
    def transcribe(self, *args, **kwargs):
        if kwargs.get('vad_filter') is not True or kwargs.get('beam_size') != 5:
            raise AssertionError('O reconhecimento deve preservar o VAD e os parâmetros de qualidade.')
        return iter([types.SimpleNamespace(text='Olá mundo.', start=0, end=1, avg_logprob=-0.2, no_speech_prob=0.1)]), None


class ReviewTest(unittest.TestCase):
    def run_case(self, review, local_stop=False):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'video.mp4'
            source.write_bytes(b'video')
            def extract(ffmpeg, video, path):
                with wave.open(str(path), 'wb') as audio:
                    audio.setnchannels(1)
                    audio.setsampwidth(2)
                    audio.setframerate(16000)
                    audio.writeframes(b'\0\0' * 16000)
                return {'lufs_integrado': -18, 'canais': {'mixagem': 'media'}}
            def process(original, output, diagnostic, ffmpeg, progress, plan=None):
                import shutil
                progress({'stage': 'cleanup', 'action': 'Limpeza pulada.', 'status': 'pulado'})
                progress({'stage': 'volume', 'action': 'Ajuste pulado.', 'status': 'pulado'})
                return original   # sem tratamento: transcreve o áudio extraído
            diagnostic = {'falhas': [], 'tratamentos': [], 'lufs_integrado': -18, 'fracao_clipping': 0, 'contraste_energia_db': None, 'flatness_janelas_baixas': None}
            assessment = {'status': 'APROVADA', 'texto_normalizado': 'Olá, mundo.', 'alerta_documento': None}
            with patch.object(pipeline.imageio_ffmpeg, 'get_ffmpeg_exe', return_value='ffmpeg', create=True), \
                 patch.object(pipeline.adaptive_audio, 'extract', side_effect=extract), \
                 patch.object(pipeline.adaptive_audio, 'analyze', return_value=diagnostic), \
                 patch.object(pipeline.adaptive_audio, 'analyze_samples', return_value={'amostras': [], 'comparacao': {}}), \
                 patch.object(pipeline.adaptive_audio, 'treatment_plan', return_value={'cleanup': False, 'volume': False}), \
                 patch.object(pipeline.adaptive_audio, 'process', side_effect=process), \
                 patch.object(pipeline, 'WhisperModel', WhisperStub), \
                 patch.object(pipeline.model_runtime, 'model_path', side_effect=lambda name, fresh=False: name), \
                 patch.object(pipeline, 'Document', DocumentStub), \
                 patch.object(pipeline.quality_gate, 'local_rejection', return_value='Trecho comprometido' if local_stop else None), \
                 patch.object(pipeline.quality_gate, 'normalize', return_value=assessment) as normalize:
                events = []
                job = pipeline.run_job(str(source), tmp, '', 'small', events.append, review=review)
                self.assertEqual(normalize.call_count, int(review and not local_stop))
                stages = [event['stage'] for event in events]
                self.assertIn('extract', stages)
                self.assertIn('analyze', stages)
                self.assertIn('transcribe', stages)
                self.assertEqual(events[-1]['percent'], 100)
                self.assertEqual(events[-1]['step_statuses']['review'], 'concluido' if review and not local_stop else 'pulado')
                self.assertFalse((job / 'audio_melhorado.wav').exists())   # sem cópia idêntica do áudio
                self.assertEqual((job / 'transcricao_original.txt').read_text(encoding='utf-8').strip(), 'Olá mundo.')
                self.assertEqual((job / 'texto_normalizado.txt').exists(), review and not local_stop)
                docs = sorted(f.name for f in job.iterdir() if f.suffix == '.docx')
                self.assertEqual(docs, ['transcricao.docx'])   # um documento só, com ou sem revisão
                self.assertEqual(json.loads((job / 'demanda.json').read_text(encoding='utf-8'))['revisao_ia'], review)
                self.assertEqual(json.loads((job / 'tempos_processamento.json').read_text(encoding='utf-8'))['status'], 'concluido')
                if local_stop:
                    self.assertEqual(json.loads((job / 'avaliacao_qualidade.json').read_text(encoding='utf-8'))['origem'], 'local')

    def test_without_review(self): self.run_case(False)
    def test_with_review(self): self.run_case(True)
    def test_local_rejection_skips_network(self): self.run_case(True, local_stop=True)

    def test_gpu_failure_restarts_on_cpu_without_losing_partial_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'video.mp4'
            source.write_bytes(b'video')
            def extract(ffmpeg, video, path):
                with wave.open(str(path), 'wb') as audio:
                    audio.setnchannels(1)
                    audio.setsampwidth(2)
                    audio.setframerate(16000)
                    audio.writeframes(b'\0\0' * 16000)
                return {'lufs_integrado': -18, 'canais': {'mixagem': 'media'}}
            def process(original, output, diagnostic, ffmpeg, progress, plan=None):
                import shutil
                progress({'stage': 'cleanup', 'action': 'Pulada', 'status': 'pulado'})
                progress({'stage': 'volume', 'action': 'Pulado', 'status': 'pulado'})
                shutil.copyfile(original, output)
                return output
            class GPU:
                def transcribe(self, *args, **kwargs):
                    def segments():
                        yield types.SimpleNamespace(text='Parcial.', start=0, end=0.5, avg_logprob=-0.2, no_speech_prob=0.1)
                        raise RuntimeError('CUDA out of memory')
                    return segments(), None
            report = {'falhas': [], 'tratamentos': [], 'lufs_integrado': -18, 'fracao_clipping': 0, 'contraste_energia_db': None, 'flatness_janelas_baixas': None}
            with patch.object(pipeline.imageio_ffmpeg, 'get_ffmpeg_exe', return_value='ffmpeg', create=True), \
                 patch.object(pipeline.adaptive_audio, 'extract', side_effect=extract), \
                 patch.object(pipeline.adaptive_audio, 'analyze', return_value=report), \
                 patch.object(pipeline.adaptive_audio, 'analyze_samples', return_value={'amostras': [], 'comparacao': {}}), \
                 patch.object(pipeline.adaptive_audio, 'treatment_plan', return_value={'cleanup': False, 'volume': False}), \
                 patch.object(pipeline.adaptive_audio, 'process', side_effect=process), \
                 patch.object(pipeline.model_runtime, 'get_model', side_effect=[(GPU(), 'cuda', False), (WhisperStub(), 'cpu', False)]), \
                 patch.object(pipeline.model_runtime, 'disable_cuda'), \
                 patch.object(pipeline, 'Document', DocumentStub):
                events = []
                job = pipeline.run_job(str(source), tmp, '', 'small', events.append, review=False)
            self.assertEqual((job / 'gpu_parcial_transcricao_original.txt').read_text(encoding='utf-8').strip(), 'Parcial.')
            self.assertEqual((job / 'transcricao_original.txt').read_text(encoding='utf-8').strip(), 'Olá mundo.')
            self.assertTrue(json.loads((job / 'tempos_processamento.json').read_text(encoding='utf-8'))['detalhes']['alternativa_gpu'])
            self.assertEqual([e['percent'] for e in events], sorted(e['percent'] for e in events))


if __name__ == '__main__':
    unittest.main()

