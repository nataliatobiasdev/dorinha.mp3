"""Dorinha — entry point of the PySide6 interface.

Business logic stays in pipeline.py / progress_tracker.py / credentials.py (unchanged).
This file only wires them to dorinha_ui.MainWindow.

  python app.py                       run the app
  python app.py --self-test OUT.txt   check packaged dependencies (used by build.ps1)
  python app.py --ui-test OUT.txt     check the UI and the progress view (used by build.ps1)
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
        import filelock
        from win32com.shell import shell
        from win32com.server import policy, exception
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
        from PySide6.QtGui import QGuiApplication, QIcon, QImage, QPainter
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
        assert not QIcon(asset('app-icon-256.png')).pixmap(32, 32).isNull(), 'Ícone da janela não carregou'
        Path(sys.argv[2]).write_text('OK', encoding='utf-8')
    except Exception:
        Path(sys.argv[2]).write_text(traceback.format_exc(), encoding='utf-8')
        sys.exit(1)
    sys.exit(0)

import os
import time
import json

from PySide6.QtCore import QObject, QThread, QTimer, Signal, Slot
from PySide6.QtWidgets import QApplication, QInputDialog, QLineEdit

from dorinha_ui.widgets.confirmation import Confirmation

import credentials
import recycle
import updater
from dorinha_ui import MainWindow, __version__ as VERSION, apply_theme
from dorinha_ui.widgets import UpdateDialog
from progress_tracker import STEPS
from threading import Event
from job_control import JobCancelled, cancellation_scope, checkpoint


class JobWorker(QObject):
    """Runs pipeline.run_job in a QThread. Only emits signals; never touches widgets."""

    progress = Signal(dict)
    job_created = Signal(str)
    done = Signal(str)
    failed = Signal(str, str)   # stage label, message
    cancelled = Signal()

    def __init__(self, job: dict):
        super().__init__()
        self.job = job
        self._stage = 'Processo'
        self._cancel = Event()

    def request_cancel(self):
        self._cancel.set()

    def _on_progress(self, event: dict):
        checkpoint()
        self._stage = event.get('stage_label', self._stage)
        self.progress.emit(dict(event))
        if event.get("percent") != 100:
            checkpoint()

    @Slot()
    def run(self):
        try:
            from pipeline import run_job  # heavy imports happen off the GUI thread
            j = self.job
            with cancellation_scope(self._cancel):
                if j.get('retry_folder'):
                    from pipeline import retry_review
                    result = retry_review(j['retry_folder'], j['api_key'], j['provider'], j.get('provider_model'),
                                          self._on_progress, lambda path: self.job_created.emit(str(path)))
                else:
                    result = run_job(j['file'], j['out_dir'], j['api_key'], j['model'], self._on_progress,
                                     lambda path: self.job_created.emit(str(path)), review=j['review'],
                                     provider=j.get('provider', 'gemini'), provider_model=j.get('provider_model') or None,
                                     audio_mode=j.get('audio_mode', 'auto'))
            self.done.emit(str(result))
        except JobCancelled:
            self.cancelled.emit()
        except Exception as exc:
            if self._cancel.is_set():   # erro causado pela interrupção, não um defeito
                self.cancelled.emit()
                return
            self.failed.emit(self._stage, str(exc))


class UpdateWorker(QObject):
    """Consulta a última release ("check") ou baixa o instalador ("download") numa QThread."""

    found = Signal(object)        # updater.Release
    progress = Signal(float)
    downloaded = Signal(str)
    failed = Signal(str)

    def __init__(self, mode: str, release=None):
        super().__init__()
        self.mode, self.release = mode, release

    @Slot()
    def run(self):
        try:
            if self.mode == 'check':
                self.found.emit(updater.latest(VERSION))
            else:
                self.downloaded.emit(str(updater.download(self.release, self.progress.emit)))
        except updater.UpdateError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # nunca derruba a Dorinha por causa da atualização
            self.failed.emit(f'Não foi possível atualizar agora: {exc}')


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
        win.cancel_requested.connect(self.cancel)
        win.delete_demand_requested.connect(self.delete_demand)
        win.retry_review_requested.connect(self.retry_review)
        self.release = None
        self.update_thread = self.update_worker = self.update_dialog = None
        self._manual_check = False
        win.wait_for_workers = lambda: self.thread is not None or self.update_thread is not None
        win.sidebar.set_version(VERSION)
        win.sidebar.update_check_requested.connect(self.check_updates)
        win.sidebar.update_requested.connect(self.show_update)
        for provider in credentials.TARGETS:
            try:
                win.set_key(provider, credentials.load_key(credentials.target_for(provider)))
            except (OSError, ValueError, AttributeError) as exc:
                win.set_status('warn', f'Não foi possível ler a chave salva: {exc}')

    @Slot(str, str)
    def save_key(self, provider: str, key: str):
        try:
            credentials.save_key(key, credentials.target_for(provider))
            self.win.set_status('done', 'Chave salva no Windows.')
        except (OSError, ValueError, AttributeError, KeyError) as exc:
            self.win.set_status('error', f'Não foi possível salvar a chave: {exc}')

    @Slot(str)
    def delete_key(self, provider: str):
        try:
            credentials.delete_key(credentials.target_for(provider))
            self.win.set_key(provider, '')
            self.win.set_status('done', 'Chave removida deste usuário do Windows.')
        except (OSError, AttributeError, KeyError) as exc:
            self.win.set_status('error', f'Não foi possível remover a chave: {exc}')

    @Slot()
    def cancel(self):
        if self.worker is not None:
            self.worker.request_cancel()

    @Slot(str)
    def delete_demand(self, folder: str):
        try:
            if self.win.busy:
                return
            recycle.to_recycle_bin(folder, self.win.out_picker.path(), self.win.confirmed_folder)
        except (OSError, RuntimeError) as exc:
            self.win.show_new()
            self.win.set_status('error', str(exc))
            return
        self.win.demand_deleted(folder)
        self.win.set_status('done', 'Demanda movida para a Lixeira.')

    def confirm_review(self, provider: str, retry: bool = False) -> bool:
        name = {'gemini': 'ao Google (Gemini)', 'deepseek': 'ao DeepSeek'}[provider]
        return Confirmation.ask(
            self.win, 'Enviar para revisão com IA?',
            f'A Dorinha enviará a transcrição e os dados técnicos de qualidade {name}. '
            'O áudio fica no computador.',
            'Revisar novamente' if retry else 'Transcrever e revisar', destructive=False,
        )

    @Slot(str)
    def retry_review(self, folder: str):
        if self.thread is not None or self.win.busy:
            return
        try:
            metadata = json.loads((Path(folder) / 'demanda.json').read_text(encoding='utf-8'))
            provider = metadata.get('provedor_revisao') or 'gemini'
            if provider not in credentials.TARGETS:
                raise ValueError('Provedor de revisão desconhecido.')
            key = credentials.load_key(credentials.target_for(provider)) or ''
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            self.win.demand_view.banner.setText('Não consegui preparar a revisão. Confira a configuração da demanda.')
            self.win.demand_view.banner.show()
            return
        if not key:
            key, accepted = QInputDialog.getText(self.win, 'Chave da API',
                f'Informe a chave do {provider.capitalize()} para revisar a transcrição.', QLineEdit.EchoMode.Password)
            if not accepted or not key.strip():
                return
            key = key.strip()
        if not self.confirm_review(provider, retry=True):
            return
        job = {'retry_folder': folder, 'file': metadata.get('video_original', Path(folder).name),
               'out_dir': str(Path(folder).parent), 'model': metadata.get('modelo_whisper', 'medium'),
               'review': True, 'provider': provider, 'provider_model': metadata.get('modelo_revisao'), 'api_key': key}
        self.win.begin(job)
        self.thread = QThread()
        self.worker = JobWorker(job)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self.win.apply_event)
        self.worker.job_created.connect(self.win.job_created)
        self.worker.done.connect(self.on_done)
        self.worker.failed.connect(self.on_failed)
        self.worker.cancelled.connect(self.on_cancelled)
        self.thread.start()

    @Slot(dict)
    def start(self, job: dict):
        if self.thread is not None:
            return
        if job['review']:
            provider = job.get('provider', 'gemini')
            if not self.confirm_review(provider):
                return
            if provider in credentials.TARGETS:
                try:
                    credentials.save_key(job['api_key'], credentials.target_for(provider))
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
        self.worker.cancelled.connect(self.on_cancelled)
        self.thread.start()

    def _cleanup(self):
        self.thread.quit()
        self.thread.wait()
        self.worker.deleteLater()
        self.thread.deleteLater()
        self.thread = self.worker = None
        self.win.resume_close()

    @Slot(str)
    def on_done(self, folder: str):
        self._cleanup()
        self.win.finish(folder)

    @Slot()
    def on_cancelled(self):
        self._cleanup()
        self.win.cancelled()

    @Slot(str, str)
    def on_failed(self, stage: str, message: str):
        self._cleanup()
        self.win.fail(stage, message)


    # ── Atualização ────────────────────────────────────────────────────────
    def _run_update(self, worker: UpdateWorker):
        self.update_thread = QThread()
        self.update_worker = worker
        worker.moveToThread(self.update_thread)
        self.update_thread.started.connect(worker.run)
        worker.found.connect(self.on_update_found)
        worker.progress.connect(self.on_update_progress)
        worker.downloaded.connect(self.on_update_downloaded)
        worker.failed.connect(self.on_update_failed)
        self.update_thread.start()

    def _update_cleanup(self):
        if self.update_thread is not None:
            self.update_thread.quit()
            self.update_thread.wait()
            self.update_worker.deleteLater()
            self.update_thread.deleteLater()
        self.update_thread = self.update_worker = None
        self.win.resume_close()

    @Slot()
    def check_updates(self, manual: bool = True):
        if self.update_thread is not None or self.update_dialog is not None or self.win.close_pending:
            return
        self._manual_check = manual
        self.win.sidebar.set_checking(True)
        self._run_update(UpdateWorker('check'))

    def check_updates_quietly(self):
        self.check_updates(manual=False)

    @Slot(object)
    def on_update_found(self, release):
        self._update_cleanup()
        updater.save_state(ultima_verificacao=time.time())
        self.win.sidebar.set_checking(False)
        if self.win.close_pending:
            return
        if updater.newer(release, VERSION):
            self.release = release
            self.win.sidebar.set_update_available(release.label)
            if self._manual_check:
                self.show_update()
        else:
            self.release = None
            self.win.sidebar.set_update_available(None)
            if self._manual_check:
                self.win.set_status('done', f'Você já tem a versão mais recente da Dorinha ({VERSION}).')

    @Slot()
    def show_update(self):
        if self.update_thread is not None or self.release is None or self.update_dialog is not None:
            return
        if self.win.busy:
            self.win.set_status('warn', 'Termine a transcrição antes de atualizar a Dorinha.')
            return
        dialog = UpdateDialog(VERSION, self.release.label, self.release.notes, updater.auto_enabled(), self.win)
        dialog.auto_changed.connect(self.set_auto_check)
        dialog.update_requested.connect(self.start_update_download)
        dialog.finished.connect(self.on_update_dialog_closed)
        self.update_dialog = dialog
        dialog.open()

    @Slot(bool)
    def set_auto_check(self, on: bool):
        updater.save_state(verificar_ao_abrir=on)

    @Slot()
    def on_update_dialog_closed(self):
        if self.update_dialog is not None:
            self.update_dialog.deleteLater()
        self.update_dialog = None

    @Slot()
    def start_update_download(self):
        if self.update_thread is not None or self.release is None or self.win.busy:
            if self.update_dialog:
                self.update_dialog.set_error('Aguarde a operação em andamento e tente de novo.')
            return
        self._run_update(UpdateWorker('download', self.release))
        if self.update_dialog:
            self.update_dialog.set_downloading()

    @Slot(float)
    def on_update_progress(self, fraction: float):
        if self.update_dialog is not None:
            self.update_dialog.set_progress(fraction)

    @Slot(str)
    def on_update_downloaded(self, path: str):
        self._update_cleanup()
        if self.update_dialog is not None:
            self.update_dialog.set_installing()
        try:
            updater.install(Path(path))
        except OSError as exc:
            self.on_update_failed(f'Não foi possível abrir o instalador: {exc}')
            return
        QTimer.singleShot(1200, self.quit_for_update)

    @Slot()
    def quit_for_update(self):
        self.win.closing_for_update = True
        self.win.close()
        QApplication.instance().quit()

    @Slot(str)
    def on_update_failed(self, message: str):
        self._update_cleanup()
        self.win.sidebar.set_checking(False)
        if self.update_dialog is not None:
            self.update_dialog.set_error(message)
        elif self._manual_check:
            self.win.set_status('warn', message)


def build_window() -> MainWindow:
    return MainWindow(STEPS, default_out_dir=str(Path.home() / 'Documents'))


def ui_test(out: str):
    """Smoke test for the packaged app (mirrors the Tkinter --ui-test)."""
    import traceback
    try:
        app = QApplication(sys.argv[:1])
        apply_theme(app)
        win = build_window()
        win.setWindowIcon(app.windowIcon())
        win.show()
        win.begin({'file': 'palestra.mp4', 'model': 'medium', 'review': False})
        win.apply_event({'stage': 'transcribe', 'step_index': 5, 'total_steps': 7, 'stage_label': 'Transcrição',
                         'detail_message': 'Transformando a fala em texto.', 'percent': 63,
                         'elapsed_seconds': 72, 'status': 'em_andamento',
                         'step_statuses': {'extract': 'concluido', 'transcribe': 'em_andamento', 'review': 'pulado'}})
        app.processEvents()
        assert not win.windowIcon().pixmap(32, 32).isNull(), 'Ícone da janela não carregou'
        if sys.platform == 'win32' and os.environ.get('QT_QPA_PLATFORM') != 'offscreen':
            import ctypes
            get_icon = ctypes.windll.user32.SendMessageW
            get_icon.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
            get_icon.restype = ctypes.c_ssize_t
            hwnd = int(win.winId())
            assert get_icon(hwnd, 0x007F, 0, 0) or get_icon(hwnd, 0x007F, 1, 0), 'Windows não recebeu o ícone da janela'
        assert win.progress.kicker.text().startswith('ETAPA 5 DE 7'), win.progress.kicker.text()
        assert win.progress.bar.value() == 630
        assert win.progress.clock.text().startswith('Decorrido'), win.progress.clock.text()
        win.confirm_close = lambda: True   # sem caixa de confirmação no teste automático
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
    win.setWindowIcon(app.windowIcon())
    controller = Controller(win)  # keep a reference: it owns the worker thread
    win.show()
    updater.clean_downloads()
    if updater.check_due():
        QTimer.singleShot(3000, controller.check_updates_quietly)
    code = app.exec()
    # The normal close path keeps processing Qt signals until both workers finish.
    for thread in (controller.thread, controller.update_thread):
        if thread is not None:
            thread.quit()
            thread.wait()
    sys.exit(code)


if __name__ == '__main__':
    main()
