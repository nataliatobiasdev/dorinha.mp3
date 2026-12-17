"""Atualização pelo botão: sem internet (GitHub e download simulados)."""
import hashlib
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import requests  # noqa: E402

import updater  # noqa: E402

PAYLOAD = b'instalador falso da Dorinha' * 1000
SHA = hashlib.sha256(PAYLOAD).hexdigest()
URL = 'https://github.com/nataliatobiasdev/dorinha.mp3/releases/download/v9.9.9/Dorinha-Instalador.exe'


def release_json(tag='v9.9.9', digest=True, url=URL, notes='## Novidades\n- Coisas novas.', name='Dorinha-Instalador.exe'):
    asset = {'name': name, 'browser_download_url': url, 'size': len(PAYLOAD)}
    if digest:
        asset['digest'] = 'sha256:' + SHA
    return {'tag_name': tag, 'body': notes, 'html_url': 'https://github.com/x', 'assets': [asset]}


class FakeResponse:
    def __init__(self, status=200, data=None, body=b''):
        self.status_code, self._data, self._body = status, data, body

    def json(self):
        return self._data

    def iter_content(self, size):
        for i in range(0, len(self._body), size):
            yield self._body[i:i + size]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class VersionTest(unittest.TestCase):
    def test_parse_and_compare(self):
        self.assertEqual(updater.parse_version('v0.3.10'), (0, 3, 10))
        self.assertIsNone(updater.parse_version('v0.3'))
        rel = updater.parse_release(release_json('v0.3.10'))
        self.assertTrue(updater.newer(rel, '0.3.9'))      # 10 > 9 como número, não como texto
        self.assertFalse(updater.newer(rel, '0.3.10'))
        self.assertFalse(updater.newer(rel, '1.0.0'))


class ReleaseTest(unittest.TestCase):
    def test_uses_github_digest(self):
        rel = updater.parse_release(release_json())
        self.assertEqual((rel.label, rel.sha256, rel.size), ('9.9.9', SHA, len(PAYLOAD)))

    def test_falls_back_to_sha_in_notes(self):
        rel = updater.parse_release(release_json(digest=False, notes=f'SHA-256 do instalador: {SHA.upper()}'))
        self.assertEqual(rel.sha256, SHA)

    def test_refuses_unsafe_or_incomplete_releases(self):
        for data in (release_json(digest=False), release_json(name='outro.exe'),
                     release_json(url='https://exemplo.com/Dorinha-Instalador.exe'), release_json(tag='latest')):
            with self.assertRaises(updater.UpdateError):
                updater.parse_release(data)

    def test_latest_turns_http_problems_into_messages(self):
        cases = [(FakeResponse(200, release_json()), None), (FakeResponse(403), 'limitou'),
                 (FakeResponse(404), 'Nenhuma versão'), (FakeResponse(500), '500')]
        for response, message in cases:
            session = MagicMock()
            session.get.return_value = response
            if message is None:
                self.assertEqual(updater.latest('0.3.3', session).label, '9.9.9')
                self.assertIn('Dorinha/0.3.3', session.get.call_args.kwargs['headers']['User-Agent'])
            else:
                with self.assertRaisesRegex(updater.UpdateError, message):
                    updater.latest('0.3.3', session)
        session = MagicMock()
        session.get.side_effect = requests.ConnectionError()
        with self.assertRaisesRegex(updater.UpdateError, 'internet'):
            updater.latest('0.3.3', session)


class DownloadTest(unittest.TestCase):
    def test_downloads_and_verifies(self):
        rel = updater.parse_release(release_json())
        session = MagicMock()
        session.get.return_value = FakeResponse(200, body=PAYLOAD)
        seen = []
        with tempfile.TemporaryDirectory() as tmp:
            path = updater.download(rel, seen.append, session, Path(tmp))
            self.assertEqual(path.read_bytes(), PAYLOAD)
            self.assertEqual(seen[-1], 1.0)
            self.assertEqual([p.name for p in Path(tmp).iterdir()], [path.name])

    def test_tampered_download_is_discarded(self):
        rel = updater.parse_release(release_json())
        session = MagicMock()
        session.get.return_value = FakeResponse(200, body=PAYLOAD[:-1] + b'X')
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(updater.UpdateError, 'não confere'):
                updater.download(rel, None, session, Path(tmp))
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_install_runs_silent_installer(self):
        with patch.object(updater.subprocess, 'Popen') as popen:
            updater.install(Path('C:/tmp/Dorinha-Instalador-9.9.9.exe'))
        args = popen.call_args.args[0]
        self.assertTrue(args[0].endswith('Dorinha-Instalador-9.9.9.exe'))
        self.assertIn('/SILENT', args)
        self.assertIn('/CLOSEAPPLICATIONS', args)


class StateTest(unittest.TestCase):
    def test_daily_check_and_opt_out(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            self.assertTrue(updater.check_due())                    # nunca verificou
            updater.save_state(ultima_verificacao=time.time())
            self.assertFalse(updater.check_due())                   # verificou agora há pouco
            self.assertTrue(updater.check_due(now=time.time() + 25 * 3600))
            updater.save_state(verificar_ao_abrir=False)
            self.assertFalse(updater.check_due(now=time.time() + 25 * 3600))
            self.assertTrue(Path(tmp, 'Dorinha', 'atualizacao.json').is_file())


class ControllerUpdateTest(unittest.TestCase):
    def setUp(self):
        from PySide6.QtWidgets import QApplication
        import ui_main
        from dorinha_ui import apply_theme
        self.app = QApplication.instance() or QApplication([])
        apply_theme(self.app)
        ui_main.MainWindow.confirm_close = lambda self: True
        self.ui_main = ui_main
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {'LOCALAPPDATA': self.tmp.name})
        self.env.start()
        with patch.object(ui_main.credentials, 'load_key', return_value=''):
            self.win = ui_main.build_window()
            self.ctrl = ui_main.Controller(self.win)

    def tearDown(self):
        self.ctrl._update_cleanup()
        self.win.closing_for_update = True
        self.win.close()
        self.env.stop()
        self.tmp.cleanup()

    def wait(self, predicate, timeout=5.0):
        from PySide6.QtCore import QCoreApplication
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            QCoreApplication.processEvents()
            if predicate():
                return True
            time.sleep(0.01)
        return False

    def test_rechecking_cannot_lock_update_dialog(self):
        rel = updater.parse_release(release_json())
        self.ctrl.on_update_found(rel)
        with patch.object(updater, 'latest', return_value=rel), patch.object(updater, 'download') as download:
            self.ctrl.check_updates(manual=False)
            self.assertFalse(self.win.sidebar.update_btn.isEnabled())
            self.ctrl.show_update()
            self.assertIsNone(self.ctrl.update_dialog)
            self.assertTrue(self.wait(lambda: self.ctrl.update_thread is None))
            self.assertTrue(self.win.sidebar.update_btn.isEnabled())
            self.ctrl.show_update()
            dialog = self.ctrl.update_dialog
            self.assertTrue(dialog.go.isEnabled())
            dialog.reject()
            self.assertIsNone(self.ctrl.update_dialog)
            download.assert_not_called()

    def test_up_to_date(self):
        rel = updater.parse_release(release_json(tag='v' + self.ui_main.VERSION))
        with patch.object(updater, 'latest', return_value=rel):
            self.ctrl.check_updates(manual=True)
            self.assertTrue(self.wait(lambda: self.ctrl.update_thread is None and self.win.sidebar.check_btn.isEnabled()))
        self.assertTrue(self.win.sidebar.update_btn.isHidden())
        self.assertIn('versão mais recente', self.win.status.text.text())
        self.assertIsNotNone(updater.load_state().get('ultima_verificacao'))

    def test_quiet_check_failure_says_nothing(self):
        with patch.object(updater, 'latest', side_effect=updater.UpdateError('Sem conexão')):
            before = self.win.status.text.text()
            self.ctrl.check_updates(manual=False)
            self.assertTrue(self.wait(lambda: self.ctrl.update_thread is None))
        self.assertEqual(self.win.status.text.text(), before)

    def test_new_version_downloads_installs_and_closes(self):
        rel = updater.parse_release(release_json())
        with patch.object(updater, 'latest', return_value=rel), \
             patch.object(updater, 'download', return_value=Path('C:/tmp/inst.exe')) as download, \
             patch.object(updater, 'install') as install, \
             patch.object(self.ui_main.Controller, 'quit_for_update') as quit_:
            self.ctrl.check_updates(manual=True)
            self.assertTrue(self.wait(lambda: self.ctrl.update_dialog is not None))
            self.assertFalse(self.win.sidebar.update_btn.isHidden())
            self.assertIn('9.9.9', self.win.sidebar.update_btn.text())
            self.ctrl.update_dialog.go.click()
            self.assertTrue(self.wait(lambda: install.called))
            self.assertTrue(self.wait(lambda: quit_.called))
        download.assert_called_once()
        install.assert_called_once_with(Path('C:/tmp/inst.exe'))

    def test_failed_download_lets_retry(self):
        rel = updater.parse_release(release_json())
        with patch.object(updater, 'latest', return_value=rel), \
             patch.object(updater, 'download', side_effect=updater.UpdateError('não confere')), \
             patch.object(updater, 'install') as install:
            self.ctrl.check_updates(manual=True)
            self.assertTrue(self.wait(lambda: self.ctrl.update_dialog is not None))
            self.ctrl.update_dialog.go.click()
            self.assertTrue(self.wait(lambda: self.ctrl.update_dialog.go.isEnabled()))
            self.assertEqual(self.ctrl.update_dialog.go.text(), 'Tentar novamente')
        install.assert_not_called()

    def test_busy_blocks_update(self):
        self.ctrl.release = updater.parse_release(release_json())
        self.win.busy = True
        self.ctrl.show_update()
        self.assertIsNone(self.ctrl.update_dialog)
        self.win.busy = False


if __name__ == '__main__':
    unittest.main()
