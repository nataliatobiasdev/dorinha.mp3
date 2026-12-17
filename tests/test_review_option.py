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


class DocumentStub:
    def add_heading(self, *args, **kwargs): pass
    def add_paragraph(self, *args, **kwargs): pass
    def add_page_break(self): pass
    def save(self, path): Path(path).write_text('documento', encoding='utf-8')


class WhisperStub:
    def __init__(self, *args, **kwargs): pass
    def transcribe(self, *args, **kwargs):
        return iter([types.SimpleNamespace(text='Olá mundo.', end=1)]), None


class ReviewTest(unittest.TestCase):
    def run_case(self, review):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'video.mp4'
            source.write_bytes(b'video')
            def ffmpeg(command, **kwargs):
                with wave.open(command[-1], 'wb') as audio:
                    audio.setnchannels(1)
                    audio.setsampwidth(2)
                    audio.setframerate(16000)
                    audio.writeframes(b'\0\0' * 16000)
                return types.SimpleNamespace(returncode=0)
            with patch.object(app.imageio_ffmpeg, 'get_ffmpeg_exe', return_value='ffmpeg', create=True), \
                 patch.object(app.subprocess, 'run', side_effect=ffmpeg), \
                 patch.object(app, 'WhisperModel', WhisperStub), \
                 patch.object(app, 'Document', DocumentStub), \
                 patch.object(app, 'normalize', return_value='Olá, mundo.') as normalize:
                events = []
                job = app.run_job(str(source), tmp, '', 'small', events.append, review=review)
                self.assertEqual(normalize.call_count, int(review))
                self.assertEqual([event['stage'] for event in events], ['prepare', 'model', 'transcribe', 'transcribe', 'save'])
                self.assertEqual(events[-2]['fraction'], 1)
                self.assertTrue((job / 'audio_melhorado.wav').exists())
                self.assertEqual((job / 'transcricao_original.txt').read_text(encoding='utf-8').strip(), 'Olá mundo.')
                self.assertEqual((job / 'texto_normalizado.txt').exists(), review)
                self.assertTrue((job / ('transcricao_e_texto_normalizado.docx' if review else 'transcricao.docx')).exists())
                self.assertEqual(json.loads((job / 'demanda.json').read_text(encoding='utf-8'))['revisao_ia'], review)

    def test_without_review(self): self.run_case(False)
    def test_with_review(self): self.run_case(True)


if __name__ == '__main__':
    unittest.main()

