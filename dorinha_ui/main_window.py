"""Dorinha main window: sidebar + one content card that switches between
"Nova transcrição" (form), "Transcrevendo" (progress) and "Demanda" (results).

No business logic here: the window emits signals and exposes slots. ui_main.Controller connects them
to pipeline.run_job (in a QThread) and to credentials.py.
"""
from __future__ import annotations

from pathlib import Path
from PySide6.QtCore import QObject, QRunnable, QThreadPool, QSettings
import recycle

from PySide6.QtCore import Qt, Signal, Slot, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLabel, QMainWindow, QScrollArea,
                               QStackedWidget, QVBoxLayout, QWidget)

from . import demand as D
from . import tokens as T
from .theme import set_prop, style_title_bar
from .widgets.confirmation import Confirmation
from .widgets import (Background, DemandView, DropZone, Field, GlassCard, PathPicker, PrimaryButton, ProgressView,
                      ReviewArea, SegmentedControl, Sidebar, StatusLabel)

MODELS = ["medium", "large-v3", "large-v3-turbo"]
MODEL_HINTS = {
    "medium": "Recomendado para o dia a dia. Equilibra velocidade e precisão.",
    "large-v3": "Prioriza a precisão. Usa mais memória e pode levar mais tempo.",
    "large-v3-turbo": "Uma opção mais rápida que o large-v3 para gravações difíceis.",
}

AUDIO_MODES = {"Automático": "auto", "Testar e escolher": "testar", "Desligado": "off"}
AUDIO_HINTS = {
    "Automático": "Analisa a gravação e aplica apenas os filtros necessários.",
    "Testar e escolher": "Compara filtros em trechos da gravação. Pode levar alguns minutos.",
    "Desligado": "Mantém o áudio original, sem filtros.",
}

# All user-facing copy (short and practical). See DESIGN_SYSTEM.md § 8.
TEXT = {
    "new": "Nova transcrição",
    "out": "Salvar em",
    "model": "Modelo de transcrição",
    "cta": "Transcrever",
    "cta_review": "Transcrever e revisar",
    "st_no_file": "Escolha um arquivo.",
    "st_missing": "Arquivo não encontrado.",
    "st_no_out": "Escolha uma pasta válida para salvar.",
    "st_ready": "Pronto para transcrever.",
    "open_other": "Escolha a pasta da demanda",
    "not_demand": "Escolha uma pasta de transcrição criada pela Dorinha.",
}


class RecentResults(QObject):
    ready = Signal(int, list)


class ScanRecent(QRunnable):
    def __init__(self, generation, folder, hidden):
        super().__init__()
        self.generation, self.folder, self.hidden = generation, folder, hidden
        self.results = RecentResults()

    def run(self):
        items = D.recent(self.folder, hidden=self.hidden)
        self.results.ready.emit(self.generation, items)


class MainWindow(QMainWindow):
    start_requested = Signal(dict)       # {"file", "out_dir", "model", "review", "provider", "api_key", "provider_model"}
    save_key_requested = Signal(str, str)   # provider, key
    delete_key_requested = Signal(str)      # provider
    cancel_requested = Signal()
    delete_demand_requested = Signal(str)   # folder
    retry_review_requested = Signal(str)

    PAGE_NEW, PAGE_PROGRESS, PAGE_DEMAND = range(3)

    def __init__(self, steps, default_out_dir: str | None = None):
        """steps: progress_tracker.STEPS."""
        super().__init__()
        self.setWindowTitle("Dorinha")
        self.setMinimumSize(T.SIZE["window_min_w"], T.SIZE["window_min_h"])
        self.resize(*self._initial_size())
        self.busy = False
        self.close_pending = False
        self.wait_for_workers = lambda: False
        self._job_folder: str | None = None

        bg = Background()
        self.setCentralWidget(bg)
        root = QHBoxLayout(bg)
        m = T.SIZE["page_margin"]
        root.setContentsMargins(m, m, m, m)
        root.setSpacing(m)

        self._recent_id = 0
        self._recents_timer = QTimer(self, singleShot=True, interval=300)
        self._recents_timer.timeout.connect(self.refresh_recent)
        self._settings = QSettings("Dorinha", "Recentes")
        self.confirmed_folder = None
        self.sidebar = Sidebar()
        self.sidebar.hide_requested.connect(self._hide_recent)
        self.sidebar.new_requested.connect(self.show_new)
        self.sidebar.demand_selected.connect(self.open_demand)
        self.sidebar.open_other_requested.connect(self._choose_demand)
        self.sidebar.delete_requested.connect(self._confirm_delete)
        root.addWidget(self.sidebar)

        # Keep animated repaints local. A graphics effect would rasterize the entire page per frame.
        card = GlassCard(shadow=False)
        cl = QVBoxLayout(card)
        cl.setContentsMargins(T.SIZE["card_pad_x"], T.SIZE["card_pad_top"], T.SIZE["card_pad_x"], T.SIZE["card_pad_bottom"])
        self.pages = QStackedWidget()
        cl.addWidget(self.pages)
        root.addWidget(card, 1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; } QScrollArea > QWidget > QWidget { background: transparent; }")
        scroll.setWidget(self._build_form(default_out_dir or str(Path.home() / "Documents")))
        self.pages.addWidget(scroll)
        self.progress = ProgressView(steps, cancellable=True)
        self.progress.cancel.setText("Interromper")
        self.progress.cancel_requested.connect(self._confirm_cancel)
        self.pages.addWidget(self.progress)
        self.demand_view = DemandView()
        self.demand_view.new_requested.connect(self.show_new)
        self.demand_view.retry_review_requested.connect(self.retry_review_requested)
        self.pages.addWidget(self.demand_view)

        self.refresh_recent()
        self.show_new()
        self._validate()
        style_title_bar(self)

    @staticmethod
    def _initial_size() -> tuple[int, int]:
        """Tamanho padrão, limitado à área útil da tela (sem barra de tarefas e com folga para a barra de título)."""
        w, h = T.SIZE["window_w"], T.SIZE["window_h"]
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            w = max(T.SIZE["window_min_w"], min(w, area.width() - 48))
            h = max(T.SIZE["window_min_h"], min(h, area.height() - 48))
        return w, h

    # ── Form ─────────────────────────────────────────────────────────────
    def _build_form(self, out_dir: str) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(T.SIZE["form_gap"])
        h1 = QLabel(TEXT["new"])
        h1.setProperty("role", "h1")
        lay.addWidget(h1)

        self.drop = DropZone()
        self.drop.fileChanged.connect(self._validate)
        lay.addWidget(self.drop)

        self.out_picker = PathPicker("dir", out_dir)
        self.out_picker.pathChanged.connect(self._validate)
        self.out_picker.pathChanged.connect(self._queue_recents)
        lay.addWidget(Field(TEXT["out"], self.out_picker))

        self.model = SegmentedControl(MODELS, "medium")
        self.model_field = Field(TEXT["model"], self.model, MODEL_HINTS["medium"])
        self.model.changed.connect(lambda m: self.model_field.setHint(MODEL_HINTS[m]))
        lay.addWidget(self.model_field)

        self.audio_mode = SegmentedControl(list(AUDIO_MODES), "Automático")
        self.audio_field = Field("Tratamento do áudio", self.audio_mode, AUDIO_HINTS["Automático"])
        self.audio_mode.changed.connect(lambda m: self.audio_field.setHint(AUDIO_HINTS[m]))
        lay.addWidget(self.audio_field)

        self.review_box = ReviewArea()
        self.review = self.review_box   # isChecked/setChecked
        self.review_box.toggled.connect(self._on_review)
        self.review_box.changed.connect(self._validate)
        self.review_box.save_key_requested.connect(self.save_key_requested)
        self.review_box.delete_key_requested.connect(self.delete_key_requested)
        lay.addWidget(self.review_box)

        lay.addStretch(1)
        foot = QHBoxLayout()
        foot.setSpacing(16)
        self.status = StatusLabel()
        foot.addWidget(self.status, 1)
        self.cta = PrimaryButton(TEXT["cta"])
        self.cta.clicked.connect(self._start)
        foot.addWidget(self.cta)
        lay.addLayout(foot)
        self._on_review(False)
        return w

    def _on_review(self, on: bool):
        if not hasattr(self, "cta"):
            return
        self.cta.setText(TEXT["cta_review"] if on else TEXT["cta"])
        self.cta.updateGeometry()
        self._validate()

    def _validate(self, *_):
        f, out = self.drop.path(), self.out_picker.path()
        if not f:
            kind, msg = "idle", TEXT["st_no_file"]
        elif not Path(f).is_file():
            kind, msg = "warn", TEXT["st_missing"]
        elif not out or not Path(out).is_dir():
            kind, msg = "warn", TEXT["st_no_out"]
        elif self.review_box.problem():
            kind, msg = "warn", self.review_box.problem()
        else:
            kind, msg = "ready", TEXT["st_ready"]
        self.status.set(kind, msg)
        self.cta.setEnabled(kind == "ready" and not self.busy)

    def job(self) -> dict:
        review = self.review.isChecked()
        return {"file": self.drop.path(), "out_dir": self.out_picker.path(), "model": self.model.value(),
                "review": review, "provider": self.review_box.provider(),
                "audio_mode": AUDIO_MODES[self.audio_mode.value()],
                "api_key": self.review_box.key() if review else "",
                "provider_model": self.review_box.model() if review else ""}

    def _start(self):
        self.start_requested.emit(self.job())

    # ── Navigation ───────────────────────────────────────────────────────
    @Slot()
    def show_new(self):
        if self.busy:
            self.pages.setCurrentIndex(self.PAGE_PROGRESS)
            return
        self.pages.setCurrentIndex(self.PAGE_NEW)
        self.sidebar.select_new()
        self._validate()

    @Slot(str)
    def open_demand(self, folder: str, finished_now: bool = False, error: str | None = None):
        if self.busy:
            return
        self.demand_view.show_demand(D.load(folder), finished_now=finished_now)
        if error:
            self.demand_view.banner.setText(error)
            set_prop(self.demand_view.banner, "tone", "danger")
            self.demand_view.banner.show()
            self.demand_view.kicker.setText("TRANSCRIÇÃO INCOMPLETA")
        self.pages.setCurrentIndex(self.PAGE_DEMAND)
        self.sidebar.select_demand(folder)

    def _choose_demand(self):
        folder = QFileDialog.getExistingDirectory(self, TEXT["open_other"], self.out_picker.path())
        if not folder:
            return
        if not D.is_demand(folder):
            self.show_new()
            self.status.set("warn", TEXT["not_demand"])
            return
        self.open_demand(folder)

    def _queue_recents(self, *_):
        self._recent_id += 1
        self._recents_timer.start()

    def _hidden(self):
        return self._settings.value("hidden", [], type=list)

    def _hide_recent(self, folder):
        if not self.busy and self._ask("Remover dos recentes?", "Os arquivos ficam na pasta. Você pode abri-la de novo a qualquer momento.", "Remover dos recentes"):
            hidden = self._hidden()
            hidden.append(D.path_key(folder))
            self._settings.setValue("hidden", hidden[-500:])
            self.demand_deleted(folder)

    def refresh_recent(self):
        self._recents_timer.stop()
        self._recent_id += 1
        task = ScanRecent(self._recent_id, self.out_picker.path(), set(self._hidden()))
        task.results.ready.connect(self._recent_ready, Qt.QueuedConnection)
        QThreadPool.globalInstance().start(task)

    @Slot(int, list)
    def _recent_ready(self, generation, items):
        if generation == self._recent_id:
            self.sidebar.set_recent(items)
            if self.pages.currentIndex() == self.PAGE_DEMAND and self.demand_view.demand:
                self.sidebar.select_demand(str(self.demand_view.demand.folder))

    # ── Slots for the controller ─────────────────────────────────────────
    @Slot(str, str)
    def set_key(self, provider: str, key: str):
        self.review_box.set_key(provider, key)

    # ── Interromper, fechar e excluir ────────────────────────────────────
    def _ask(self, title: str, text: str, yes: str, no: str = "Cancelar") -> bool:
        return Confirmation.ask(self, title, text, yes, no)

    def _confirm_cancel(self):
        if self.busy and self._ask("Interromper a transcrição?",
                                   "A Dorinha vai parar no próximo ponto seguro. Os arquivos já salvos serão mantidos.",
                                   "Interromper", "Continuar"):
            self.progress.cancel.setEnabled(False)
            self.progress.cancel.setText("Interrompendo…")
            self.cancel_requested.emit()

    def confirm_close(self) -> bool:
        if self.busy:
            return self._ask("Fechar a Dorinha?",
                             "Uma transcrição está em andamento. Se fechar agora, ela será interrompida.",
                             "Fechar e interromper", "Continuar transcrevendo")
        return self._ask("Fechar a Dorinha?", "Os arquivos salvos continuarão disponíveis na pasta de cada transcrição.", "Fechar")

    def resume_close(self):
        if self.close_pending and not self.wait_for_workers():
            QTimer.singleShot(0, self.close)

    def closeEvent(self, event):
        if self.close_pending:
            event.setAccepted(not self.wait_for_workers())
            return
        if getattr(self, "closing_for_update", False):   # o instalador vai abrir a Dorinha de novo
            event.accept()
            return
        if self.confirm_close():
            if self.busy:
                self.cancel_requested.emit()
            if self.wait_for_workers():
                self.close_pending = True
                self.setEnabled(False)
                self.setWindowTitle("Dorinha · Finalizando…")
                self.progress.cancel.setText("Interrompendo…")
                event.ignore()
                return
            event.accept()
        else:
            event.ignore()

    def _confirm_delete(self, folder: str):
        if self.busy:
            return
        try:
            identity = recycle.verify(folder, self.out_picker.path())
        except (OSError, RuntimeError) as exc:
            self.show_new()
            self.status.set("warn", str(exc))
            return
        name = str(Path(folder).absolute())
        name = "\u200b".join(name[i:i+16] for i in range(0, len(name), 16))
        if self._ask("Mover para a Lixeira?", f"A pasta inteira será enviada à Lixeira do Windows.\n\n{name}\n\n"
                     "Para manter os arquivos, cancele e use × em Gerenciar.", "Mover para a Lixeira"):
            self.confirmed_folder = identity
            self.delete_demand_requested.emit(folder)
            self.confirmed_folder = None

    @Slot(str)
    def demand_deleted(self, folder: str):
        current = self.demand_view.demand.folder if getattr(self.demand_view, "demand", None) else None
        self.refresh_recent()
        if current is not None and Path(current) == Path(folder):
            self.show_new()

    @Slot(str, str)
    def set_status(self, kind: str, text: str):
        self.status.set(kind, text)

    def begin(self, job: dict):
        self.busy = True
        self._job_folder = None
        self.sidebar.setEnabled(False)
        self.progress.start(Path(job["file"]).name, job["model"], job["review"])
        self.pages.setCurrentIndex(self.PAGE_PROGRESS)

    @Slot(dict)
    def apply_event(self, event: dict):
        self.progress.apply_event(event)

    @Slot(str)
    def job_created(self, folder: str):
        self._job_folder = folder

    def _end(self):
        self.busy = False
        self.progress.cancel.setEnabled(True)
        self.progress.cancel.setText("Interromper")
        self.progress.stop()
        self.sidebar.setEnabled(True)
        self.refresh_recent()

    @Slot(str)
    def finish(self, folder: str):
        self._end()
        self.open_demand(folder, finished_now=True)

    @Slot()
    def cancelled(self):
        self._end()
        if self._job_folder and Path(self._job_folder).is_dir():
            self.open_demand(self._job_folder, error="Transcrição interrompida. Os arquivos já salvos estão abaixo.")
            self.demand_view.kicker.setText("INTERROMPIDA")
        else:
            self.show_new()
            self.status.set("warn", "Transcrição interrompida.")

    @Slot(str, str)
    def fail(self, stage_label: str, message: str):
        self._end()
        text = f"Não foi possível concluir: {stage_label}. {message}".strip()
        if self._job_folder and Path(self._job_folder).is_dir():
            self.open_demand(self._job_folder, error=text + " Os arquivos já salvos estão abaixo.")
        else:
            self.show_new()
            self.status.set("error", text)
