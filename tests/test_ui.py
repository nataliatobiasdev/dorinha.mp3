"""Interface tests (PySide6, offscreen). Do not touch the pipeline: run_job is replaced by a fake."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QCoreApplication  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import ui_main  # noqa: E402
from dorinha_ui import apply_theme, demand  # noqa: E402

APP = QApplication.instance() or QApplication([])
apply_theme(APP)


def make_demand(root, name='palestra_x1', review=True, status=None):
    d = Path(root) / name
    d.mkdir()
    (d / 'demanda.json').write_text(json.dumps({'video_original': 'C:/v/palestra.mp4', 'revisao_ia': review}), encoding='utf-8')
    for f in ('audio_melhorado.wav', 'transcricao_original.txt', 'transcricao.docx'):
        (d / f).write_bytes(b'x' * 10)
    if status:
        (d / 'avaliacao_qualidade.json').write_text(json.dumps({'status': status}), encoding='utf-8')
    return d


def wait_until(predicate, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    return False


class DemandModelTest(unittest.TestCase):
    def test_load_without_review_hides_review_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = demand.load(make_demand(tmp, review=False))
            names = {f.name for f in d.files}
            self.assertNotIn('texto_normalizado.txt', names)
            self.assertEqual(d.main_document.name, 'transcricao.docx')
            self.assertFalse(next(f for f in d.files if f.name == 'audio_original.wav').exists)

    def test_quality_and_recent(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_demand(tmp, 'a_1', status='REPROVADA')
            (Path(tmp) / 'not_a_demand').mkdir()
            recent = demand.recent(tmp)
            self.assertEqual(len(recent), 1)
            self.assertEqual(recent[0].quality, 'REPROVADA')
            self.assertTrue(demand.is_demand(Path(tmp) / 'a_1'))
            self.assertFalse(demand.is_demand(Path(tmp) / 'not_a_demand'))


class WindowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.video = Path(self.tmp.name) / 'palestra.mp4'
        self.video.write_bytes(b'v')
        self.win = ui_main.MainWindow(ui_main.STEPS, default_out_dir=self.tmp.name)

    def tearDown(self):
        self.win.close()
        self.tmp.cleanup()

    def test_validation_and_review_toggle(self):
        w = self.win
        self.assertFalse(w.cta.isEnabled())
        self.assertEqual(w.status.text.text(), 'Escolha um arquivo.')
        w.drop.setPath(str(self.video))
        self.assertTrue(w.cta.isEnabled())
        self.assertEqual(w.cta.text(), 'Transcrever')
        self.assertTrue(w.key_field.isHidden())
        w.review.setChecked(True)
        self.assertFalse(w.key_field.isHidden())
        self.assertEqual(w.cta.text(), 'Transcrever e revisar')
        self.assertFalse(w.cta.isEnabled())
        self.assertIn('chave da API', w.status.text.text())
        w.key.setText('sk-1')
        self.assertTrue(w.cta.isEnabled())
        self.assertEqual(w.job()['api_key'], 'sk-1')
        w.review.setChecked(False)
        self.assertEqual(w.job()['api_key'], '')

    def test_progress_events(self):
        w = self.win
        w.begin({'file': str(self.video), 'model': 'medium', 'review': False})
        self.assertEqual(w.pages.currentIndex(), w.PAGE_PROGRESS)
        w.apply_event({'stage': 'transcribe', 'step_index': 5, 'total_steps': 7, 'stage_label': 'Transcrição',
                       'detail_message': 'Transcrevendo.', 'percent': 40, 'eta_seconds': 120, 'elapsed_seconds': 10,
                       'status': 'em_andamento', 'step_statuses': {'review': 'pulado', 'transcribe': 'em_andamento'}})
        self.assertEqual(w.progress.bar.value(), 400)
        self.assertIn('ETAPA 5 DE 7', w.progress.kicker.text())
        self.assertEqual(w.progress.rows['review'].chip.text(), 'Pulada')
        self.assertIn('restantes', w.progress.clock.text())

    def test_finish_and_fail(self):
        w = self.win
        folder = make_demand(self.tmp.name, status='APROVADA_COM_RESSALVAS')
        w.begin({'file': str(self.video), 'model': 'small', 'review': True})
        w.finish(str(folder))
        self.assertEqual(w.pages.currentIndex(), w.PAGE_DEMAND)
        self.assertEqual(w.demand_view.quality.text(), 'Com ressalvas')
        self.assertTrue(w.demand_view.open_doc.isEnabled())
        w.begin({'file': str(self.video), 'model': 'small', 'review': False})
        w.fail('Transcrição', 'Nenhuma fala foi reconhecida.')
        self.assertEqual(w.pages.currentIndex(), w.PAGE_NEW)
        self.assertEqual(w.status.kind, 'error')
        w.begin({'file': str(self.video), 'model': 'small', 'review': False})
        w.job_created(str(folder))
        w.fail('Transcrição', 'Falhou.')
        self.assertEqual(w.pages.currentIndex(), w.PAGE_DEMAND)
        self.assertIn('Não foi possível concluir', w.demand_view.banner.text())


class ControllerTest(unittest.TestCase):
    def test_full_flow_with_fake_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / 'palestra.mp4'
            video.write_bytes(b'v')

            def fake_run_job(video, folder, key, model, progress, job_created=None, review=True):
                job = make_demand(folder, 'palestra_ok', review=review)
                job_created(job)
                progress({'stage': 'extract', 'step_index': 1, 'total_steps': 7, 'stage_label': 'Extração do áudio',
                          'detail_message': 'Extraindo.', 'percent': 3, 'eta_seconds': None, 'elapsed_seconds': 0,
                          'status': 'em_andamento', 'step_statuses': {}})
                return job

            fake_module = type(sys)('pipeline')
            fake_module.run_job = fake_run_job
            with patch.dict(sys.modules, {'pipeline': fake_module}), \
                 patch.object(ui_main.credentials, 'load_key', return_value='', create=True):
                win = ui_main.MainWindow(ui_main.STEPS, default_out_dir=tmp)
                ctrl = ui_main.Controller(win)
                win.drop.setPath(str(video))
                win.cta.click()
                self.assertTrue(wait_until(lambda: win.pages.currentIndex() == win.PAGE_DEMAND))
                self.assertIsNone(ctrl.thread)
                self.assertEqual(win.demand_view.demand.folder.name, 'palestra_ok')
                win.close()


if __name__ == '__main__':
    unittest.main()
