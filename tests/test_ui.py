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
# Nos testes, fechar a janela não abre a caixa de confirmação.
ui_main.MainWindow.confirm_close = lambda self: True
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
        self.assertTrue(w.review_box.panel.isHidden())
        w.review.setChecked(True)
        self.assertFalse(w.review_box.panel.isHidden())
        self.assertEqual(w.review_box.provider(), 'gemini')   # Gemini é a primeira aba
        self.assertEqual(w.cta.text(), 'Transcrever e revisar')
        self.assertFalse(w.cta.isEnabled())
        self.assertIn('chave do Gemini', w.status.text.text())
        w.set_key('gemini', 'AIza-1')
        self.assertTrue(w.cta.isEnabled())
        job = w.job()
        self.assertEqual((job['provider'], job['api_key'], job['provider_model']), ('gemini', 'AIza-1', 'gemini-3.5-flash-lite'))
        w.review_box.set_provider('deepseek')
        self.assertFalse(w.cta.isEnabled())
        w.set_key('deepseek', 'sk-1')
        self.assertEqual((w.job()['provider'], w.job()['api_key']), ('deepseek', 'sk-1'))
        w.review.setChecked(False)
        self.assertEqual(w.job()['api_key'], '')

    def test_sidebar_manage_and_delete(self):
        w = self.win
        folder = make_demand(self.tmp.name)
        w.refresh_recent()
        self.assertTrue(wait_until(lambda: bool(w.sidebar._trash)))
        self.assertFalse(w.sidebar._trash[0].isVisible())
        w.show()
        w.sidebar.manage.setChecked(True)
        self.assertTrue(w.sidebar._trash[0].isVisible())
        asked = []
        with patch.object(ui_main.MainWindow, '_ask', lambda self, *a: asked.append(a) or True):
            got = []
            w.delete_demand_requested.connect(got.append)
            w.sidebar._trash[0].click()
        self.assertEqual(got, [str(folder)])
        self.assertIn('Lixeira', asked[0][1])

    def test_cancel_button(self):
        w = self.win
        w.begin({'file': str(self.video), 'model': 'small', 'review': False})
        self.assertFalse(w.progress.cancel.isHidden())
        self.assertEqual(w.progress.cancel.text(), 'Interromper')
        got = []
        w.cancel_requested.connect(lambda: got.append(1))
        with patch.object(ui_main.MainWindow, '_ask', lambda self, *a: True):
            w.progress.cancel.click()
        self.assertEqual(got, [1])
        w.cancelled()
        self.assertFalse(w.busy)
        self.assertEqual(w.status.kind, 'warn')

    def test_form_fits_without_scroll(self):
        # Notebook com zoom de 125%: área útil de 1536 x 816; a janela abre com até 768 de altura.
        w = self.win
        w.resize(1180, 768)
        w.show_new()
        w.show()
        for _ in range(3):
            QApplication.processEvents()
        scroll = w.pages.widget(w.PAGE_NEW)
        self.assertLessEqual(scroll.widget().minimumSizeHint().height(), scroll.viewport().height())
        self.assertFalse(scroll.verticalScrollBar().isVisible())

    def test_progress_events(self):
        w = self.win
        w.begin({'file': str(self.video), 'model': 'medium', 'review': False})
        self.assertEqual(w.pages.currentIndex(), w.PAGE_PROGRESS)
        w.apply_event({'stage': 'transcribe', 'step_index': 5, 'total_steps': 7, 'stage_label': 'Transcrição',
                       'detail_message': 'Transcrevendo.', 'percent': 40, 'elapsed_seconds': 10,
                       'status': 'em_andamento', 'step_statuses': {'review': 'pulado', 'transcribe': 'em_andamento'}})
        self.assertEqual(w.progress.bar.value(), 400)
        self.assertIn('ETAPA 5 DE 7', w.progress.kicker.text())
        self.assertEqual(w.progress.rows['review'].chip.text(), 'Pulada')
        self.assertTrue(w.progress.clock.text().startswith('Decorrido'))
        self.assertNotIn('restante', w.progress.clock.text())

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


class ConfirmationTest(unittest.TestCase):
    def test_dialog_overrides_dark_background_and_preserves_plain_text(self):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QColor, QPalette
        from dorinha_ui.widgets.confirmation import Confirmation
        box = Confirmation(None, "Excluir?", "Pasta <aula> & material", "Mover para a Lixeira")
        palette = box.palette()
        palette.setColor(QPalette.Window, QColor("#111111"))
        box.setPalette(palette)
        box.show()
        QApplication.processEvents()
        self.assertEqual(box.grab().toImage().pixelColor(5, 5), QColor("#ffffff"))
        self.assertEqual(box.body.textFormat(), Qt.PlainText)
        self.assertEqual(box.body.palette().color(QPalette.WindowText), QColor("#2D2544"))
        self.assertTrue(box.cancel.isDefault())
        box.close()

    def test_escape_and_return_cancel_by_default_and_confirm_is_explicit(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from dorinha_ui.widgets.confirmation import Confirmation
        for key in (Qt.Key_Escape, Qt.Key_Return):
            box = Confirmation(None, "Interromper?", "A tarefa está em andamento.", "Interromper")
            box.show()
            QApplication.processEvents()
            QTest.keyClick(box, key)
            self.assertFalse(box.isVisible())
            self.assertEqual(box.result(), Confirmation.DialogCode.Rejected)
        box = Confirmation(None, "Enviar para revisão?", "O áudio fica no computador.", "Enviar", destructive=False)
        box.show()
        box.confirm.click()
        self.assertEqual(box.result(), Confirmation.DialogCode.Accepted)


class ControllerTest(unittest.TestCase):
    def test_retry_review_uses_saved_job_after_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = make_demand(tmp, review=True)
            (folder / 'transcricao.txt').write_text('Uma transcrição.', encoding='utf-8')
            (folder / 'tempos_processamento.json').write_text(json.dumps({'status': 'falhou'}), encoding='utf-8')
            called = []
            def retry(path, key, provider, model, progress, job_created):
                called.append((path, key, provider))
                job_created(path)
                return Path(path)
            with patch.object(ui_main.credentials, 'load_key', return_value='chave'), \
                 patch('pipeline.retry_review', side_effect=retry), \
                 patch.object(ui_main.Controller, 'confirm_review', return_value=True) as confirm:
                win = ui_main.MainWindow(ui_main.STEPS, default_out_dir=tmp)
                ctrl = ui_main.Controller(win)
                win.open_demand(str(folder))
                self.assertFalse(win.demand_view.retry_review.isHidden())
                win.demand_view.retry_review.click()
                self.assertTrue(wait_until(lambda: bool(called) and ctrl.thread is None))
                self.assertEqual(called, [(str(folder), 'chave', 'gemini')])
                confirm.assert_called_once_with('gemini', retry=True)
                win.close()

    def test_full_flow_with_fake_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / 'palestra.mp4'
            video.write_bytes(b'v')

            def fake_run_job(video, folder, key, model, progress, job_created=None, review=True, **kwargs):
                job = make_demand(folder, 'palestra_ok', review=review)
                job_created(job)
                progress({'stage': 'extract', 'step_index': 1, 'total_steps': 7, 'stage_label': 'Extração do áudio',
                          'detail_message': 'Extraindo.', 'percent': 3, 'elapsed_seconds': 0,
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


    def test_cancel_stops_at_next_progress_event(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / 'palestra.mp4'
            video.write_bytes(b'v')

            def fake_run_job(video, folder, key, model, progress, job_created=None, review=True, **kwargs):
                job = make_demand(folder, 'palestra_x', review=review)
                job_created(job)
                for _ in range(500):
                    progress({'stage': 'transcribe', 'step_index': 5, 'total_steps': 7, 'stage_label': 'Transcrição',
                              'detail_message': '.', 'percent': 50, 'elapsed_seconds': 0,
                              'status': 'em_andamento', 'step_statuses': {}})
                    time.sleep(0.01)
                raise AssertionError('não interrompeu')

            fake_module = type(sys)('pipeline')
            fake_module.run_job = fake_run_job
            with patch.dict(sys.modules, {'pipeline': fake_module}), \
                 patch.object(ui_main.credentials, 'load_key', return_value='', create=True):
                win = ui_main.MainWindow(ui_main.STEPS, default_out_dir=tmp)
                ctrl = ui_main.Controller(win)
                win.drop.setPath(str(video))
                win.cta.click()
                self.assertTrue(wait_until(lambda: ctrl.worker is not None))
                ctrl.cancel()
                self.assertTrue(wait_until(lambda: ctrl.thread is None))
                self.assertEqual(win.demand_view.kicker.text(), 'INTERROMPIDA')
                win.close()


if __name__ == '__main__':
    unittest.main()
