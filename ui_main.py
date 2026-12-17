"""Dorinha — entry point of the PySide6 interface.

Business logic stays in pipeline.py / progress_tracker.py / credentials.py (unchanged).
This file only wires them to dorinha_ui.MainWindow.

  python ui_main.py                       run the app
  python ui_main.py --self-test OUT.txt   check packaged dependencies (used by build.ps1)
  python ui_main.py --ui-test OUT.txt     check the UI and the progress view (used by build.ps1)
"""
import subprocess
import sys
from pathlib import Path

# The packaged executable tests its own dependencies without opening dialogs.
if len(sys.argv) == 3 and sys.argv[1] == '--self-test':
    import traceback
    try:
        import numpy as np
        import imageio_ffmpeg as ffmpeg
        import requests as _requests
        import docx as _docx
        import noisereduce as _noisereduce
        from faster_whisper import WhisperModel as _WhisperModel
        assert np.array([1, 2]).sum() == 3
        assert len(_noisereduce.reduce_noise(y=np.zeros(16000, dtype=np.float32), sr=16000, stationary=False)) == 16000
        result = subprocess.run([ffmpeg.get_ffmpeg_exe(), '-version'], capture_output=True,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), timeout=30)
        if result.returncode:
            raise RuntimeError('FFmpeg não iniciou corretamente')
        # Interface: Qt, SVG plugin and bundled assets
        import os
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtGui import QGuiApplication, QImage, QPainter
        from PySide6.QtSvg import QSvgRenderer
        from dorinha_ui.theme import asset
        _app = QGuiApplication([])
        renderer = QSvgRenderer(asset('mascot', 'dorinha-default.svg'))
        assert renderer.isValid(), 'SVG da mascote não carregou'
        image = QImage(64, 64, QImage.Format_ARGB32)
        renderer.render(QPainter(image))
        for font in ('Fredoka-Bold.ttf', 'Nunito-Regular.ttf'):
            assert Path(asset('fonts', font)).is_file(), f'Fonte ausente: {font}'
        assert Path(asset('app-icon.ico')).is_file(), 'Ícone ausente'
        Path(sys.argv[2]).write_text('OK', encoding='utf-8')
    except Exception:
        Path(sys.argv[2]).write_text(traceback.format_exc(), encoding='utf-8')
        sys.exit(1)
    sys.exit(0)

import os
import time

from PySide6.QtCore import QObject, QThread, Signal, Slot
from PySide6.QtWidgets import QApplication, QMessageBox

import credentials
from dorinha_ui import MainWindow, apply_theme
from progress_tracker import STEPS


class JobWorker(QObject):
    """Runs pipeline.run_job in a QThread. Only emits signals; never touches widgets."""

    progress = Signal(dict)
    job_created = Signal(str)
    done = Signal(str)
    failed = Signal(str, str)   # stage label, message

    def __init__(self, job: dict):
        super().__init__()
        self.job = job
        self._stage = 'Processo'

    def _on_progress(self, event: dict):
        self._stage = event.get('stage_label', self._stage)
        self.progress.emit(dict(event))

    @Slot()
    def run(self):
        try:
            from pipeline import run_job  # heavy imports happen off the GUI thread
            j = self.job
            result = run_job(j['file'], j['out_dir'], j['api_key'], j['model'], self._on_progress,
                             lambda path: self.job_created.emit(str(path)), review=j['review'])
            self.done.emit(str(result))
        except Exception as exc:
            self.failed.emit(self._stage, str(exc))


class Controller(QObject):
    """Connects MainWindow to the pipeline and to the Windows credential store.

    Worker signals go to bound slots of objects living in the GUI thread (never to lambdas),
    so Qt queues them into the GUI thread.
    """

    def __init__(self, win: MainWindow):
        super().__init__()
        self.win = win
        self.thread = None
        self.worker = None
        win.start_requested.connect(self.start)
        win.save_key_requested.connect(self.save_key)
        win.delete_key_requested.connect(self.delete_key)
        try:
            win.set_key(credentials.load_key())
        except (OSError, ValueError, AttributeError) as exc:
            win.set_status('warn', f'Não foi possível ler a chave salva: {exc}')

    @Slot(str)
    def save_key(self, key: str):
        try:
            credentials.save_key(key)
            self.win.set_status('done', 'Chave salva no Windows.')
        except (OSError, ValueError, AttributeError) as exc:
            self.win.set_status('error', f'Não foi possível salvar a chave: {exc}')

    @Slot()
    def delete_key(self):
        try:
            credentials.delete_key()
            self.win.set_key('')
            self.win.set_status('done', 'Chave removida deste usuário do Windows.')
        except (OSError, AttributeError) as exc:
            self.win.set_status('error', f'Não foi possível remover a chave: {exc}')

    def confirm_review(self) -> bool:
        box = QMessageBox(self.win)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle('Enviar texto à DeepSeek?')
        box.setText('O áudio fica no seu computador. Só o texto da transcrição vai para a DeepSeek revisar.')
        send = box.addButton('Enviar e transcrever', QMessageBox.AcceptRole)
        box.addButton('Cancelar', QMessageBox.RejectRole)
        box.exec()
        return box.clickedButton() is send

    @Slot(dict)
    def start(self, job: dict):
        if self.thread is not None:
            return
        if job['review']:
            if not self.confirm_review():
                return
            try:
                credentials.save_key(job['api_key'])
            except (OSError, ValueError, AttributeError) as exc:
                self.win.set_status('error', f'Não foi possível salvar a chave: {exc}')
                return
        self.win.begin(job)
        self.thread = QThread()
        self.worker = JobWorker(job)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self.win.apply_event)
        self.worker.job_created.connect(self.win.job_created)
        self.worker.done.connect(self.on_done)
        self.worker.failed.connect(self.on_failed)
        self.thread.start()

    def _cleanup(self):
        self.thread.quit()
        self.thread.wait()
        self.worker.deleteLater()
        self.thread.deleteLater()
        self.thread = self.worker = None

    @Slot(str)
    def on_done(self, folder: str):
        self._cleanup()
        self.win.finish(folder)

    @Slot(str, str)
    def on_failed(self, stage: str, message: str):
        self._cleanup()
        self.win.fail(stage, message)


def build_window() -> MainWindow:
    return MainWindow(STEPS, default_out_dir=str(Path.home() / 'Documents'))


def ui_test(out: str):
    """Smoke test for the packaged app (mirrors the Tkinter --ui-test)."""
    import traceback
    try:
        app = QApplication(sys.argv[:1])
        apply_theme(app)
        win = build_window()
        win.show()
        win.begin({'file': 'palestra.mp4', 'model': 'medium', 'review': False})
        win.apply_event({'stage': 'transcribe', 'step_index': 5, 'total_steps': 7, 'stage_label': 'Transcrição',
                         'detail_message': 'Transformando a fala em texto.', 'percent': 63, 'eta_seconds': 85,
                         'elapsed_seconds': 72, 'status': 'em_andamento',
                         'step_statuses': {'extract': 'concluido', 'transcribe': 'em_andamento', 'review': 'pulado'}})
        app.processEvents()
        assert win.progress.kicker.text().startswith('ETAPA 5 DE 7'), win.progress.kicker.text()
        assert win.progress.bar.value() == 630
        assert 'restantes' in win.progress.clock.text(), win.progress.clock.text()
        win.close()
        Path(out).write_text('OK', encoding='utf-8')
    except Exception:
        Path(out).write_text(traceback.format_exc(), encoding='utf-8')
        sys.exit(1)


def main():
    if len(sys.argv) == 3 and sys.argv[1] == '--ui-test':
        ui_test(sys.argv[2])
        return
    if sys.platform == 'win32':
        # Own taskbar identity, so Windows shows the Dorinha icon instead of Python's.
        import ctypes
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Dorinha.Transcricao')
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setApplicationName('Dorinha')
    apply_theme(app)
    win = build_window()
    controller = Controller(win)  # keep a reference: it owns the worker thread
    win.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
