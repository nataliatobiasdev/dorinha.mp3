import importlib.util
import json
import sys
import tempfile
import types
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

# Isola o fluxo dos componentes pesados e da rede.
for name in ('imageio_ffmpeg', 'requests', 'docx', 'faster_whisper'):
    sys.modules.setdefault(name, types.ModuleType(name))
sys.modules['faster_whisper'].WhisperModel = object
sys.modules['docx'].Document = object
spec = importlib.util.spec_from_file_location('dorinha_app', Path(__file__).resolve().parents[1] / 'app.py')
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
import pipeline


class DocumentStub:
    def add_heading(self, *args, **kwargs): pass
    def add_paragraph(self, *args, **kwargs): pass
    def add_page_break(self): pass
    def save(self, path): Path(path).write_text('documento', encoding='utf-8')


class WhisperStub:
    def __init__(self, *args, **kwargs): pass
    def transcribe(self, *args, **kwargs):
        return iter([types.SimpleNamespace(text='Olá mundo.', start=0, end=1, avg_logprob=-0.2, no_speech_prob=0.1)]), None


class ReviewTest(unittest.TestCase):
    def run_case(self, review):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'video.mp4'
            source.write_bytes(b'video')
            def extract(ffmpeg, video, path):
                with wave.open(str(path), 'wb') as audio:
                    audio.setnchannels(1)
                    audio.setsampwidth(2)
                    audio.setframerate(16000)
                    audio.writeframes(b'\0\0' * 16000)
            def process(original, output, diagnostic, ffmpeg, progress):
                import shutil
                shutil.copyfile(original, output)
            diagnostic = {'falhas': [], 'tratamentos': [], 'lufs_integrado': -18, 'fracao_clipping': 0, 'contraste_energia_db': None, 'flatness_janelas_baixas': None}
            assessment = {'status': 'APROVADA', 'texto_normalizado': 'Olá, mundo.', 'alerta_documento': None}
            with patch.object(pipeline.imageio_ffmpeg, 'get_ffmpeg_exe', return_value='ffmpeg', create=True), \
                 patch.object(pipeline.adaptive_audio, 'extract', side_effect=extract), \
                 patch.object(pipeline.adaptive_audio, 'analyze', return_value=diagnostic), \
                 patch.object(pipeline.adaptive_audio, 'analyze_samples', return_value={'amostras': [], 'comparacao': {}}), \
                 patch.object(pipeline.adaptive_audio, 'process', side_effect=process), \
                 patch.object(pipeline, 'WhisperModel', WhisperStub), \
                 patch.object(pipeline, 'Document', DocumentStub), \
                 patch.object(pipeline.quality_gate, 'normalize', return_value=assessment) as normalize:
                events = []
                job = app.run_job(str(source), tmp, '', 'small', events.append, review=review)
                self.assertEqual(normalize.call_count, int(review))
                self.assertEqual([event['stage'] for event in events], ['prepare', 'prepare', 'prepare', 'model', 'transcribe', 'transcribe', 'save'])
                self.assertEqual(events[-2]['fraction'], 1)
                self.assertTrue((job / 'audio_melhorado.wav').exists())
                self.assertEqual((job / 'transcricao_original.txt').read_text(encoding='utf-8').strip(), 'Olá mundo.')
                self.assertEqual((job / 'texto_normalizado.txt').exists(), review)
                self.assertTrue((job / ('transcricao_e_avaliacao.docx' if review else 'transcricao.docx')).exists())
                self.assertEqual(json.loads((job / 'demanda.json').read_text(encoding='utf-8'))['revisao_ia'], review)

    def test_without_review(self): self.run_case(False)
    def test_with_review(self): self.run_case(True)


if __name__ == '__main__':
    unittest.main()

