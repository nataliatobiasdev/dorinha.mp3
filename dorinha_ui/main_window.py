"""Dorinha main window: sidebar + one content card that switches between
"Nova transcrição" (form), "Transcrevendo" (progress) and "Demanda" (results).

No business logic here: the window emits signals and exposes slots. ui_main.Controller connects them
to pipeline.run_job (in a QThread) and to credentials.py.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QMainWindow, QStackedWidget, QVBoxLayout, QWidget

from . import demand as D
from . import tokens as T
from .theme import set_prop, style_title_bar
from .widgets import (Background, DemandView, DropZone, Field, GlassCard, PathPicker, PrimaryButton, ProgressView,
                      SecretEdit, SegmentedControl, Sidebar, StatusLabel, ToggleRow, glass_button)

MODELS = ["tiny", "base", "small", "medium", "large-v3"]
MODEL_HINTS = {
    "tiny": "Mais rápido, menos preciso.",
    "base": "Rápido. Bom para testes.",
    "small": "Leve e equilibrado.",
    "medium": "Equilibrado. Recomendado.",
    "large-v3": "Mais preciso, mais lento. Usa mais memória.",
}

# All user-facing copy (short and practical). See DESIGN_SYSTEM.md § 8.
TEXT = {
    "new": "Nova transcrição",
    "out": "Salvar em",
    "model": "Modelo",
    "review": "Revisar com DeepSeek",
    "review_hint": "Opcional. Envia só o texto, nunca o áudio.",
    "key": "Chave da API",
    "key_hint": "Fica salva no Windows, só para este usuário.",
    "save": "Salvar",
    "remove": "Remover",
    "cta": "Transcrever",
    "cta_review": "Transcrever e revisar",
    "st_no_file": "Escolha um arquivo.",
    "st_missing": "Arquivo não encontrado.",
    "st_no_out": "Escolha uma pasta válida para salvar.",
    "st_no_key": "Informe a chave da API ou desligue a revisão.",
    "st_ready": "Pronto para transcrever.",
    "open_other": "Escolha a pasta da demanda",
    "not_demand": "Essa pasta não é uma demanda do Dorinha.",
}


class MainWindow(QMainWindow):
    start_requested = Signal(dict)       # {"file", "out_dir", "model", "review", "api_key"}
    save_key_requested = Signal(str)
    delete_key_requested = Signal()

    PAGE_NEW, PAGE_PROGRESS, PAGE_DEMAND = range(3)

    def __init__(self, steps, default_out_dir: str | None = None):
        """steps: progress_tracker.STEPS."""
        super().__init__()
        self.setWindowTitle("Dorinha")
        self.setMinimumSize(T.SIZE["window_min_w"], T.SIZE["window_min_h"])
        self.resize(T.SIZE["window_w"], T.SIZE["window_h"])
        self.busy = False
        self._job_folder: str | None = None

        bg = Background()
        self.setCentralWidget(bg)
        root = QHBoxLayout(bg)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(20)

        self.sidebar = Sidebar()
        self.sidebar.new_requested.connect(self.show_new)
        self.sidebar.demand_selected.connect(self.open_demand)
        self.sidebar.open_other_requested.connect(self._choose_demand)
        root.addWidget(self.sidebar)

        card = GlassCard()
        cl = QVBoxLayout(card)
        cl.setContentsMargins(36, 32, 36, 28)
        self.pages = QStackedWidget()
        cl.addWidget(self.pages)
        root.addWidget(card, 1)

        self.pages.addWidget(self._build_form(default_out_dir or str(Path.home() / "Documents")))
        self.progress = ProgressView(steps)
        self.pages.addWidget(self.progress)
        self.demand_view = DemandView()
        self.demand_view.new_requested.connect(self.show_new)
        self.pages.addWidget(self.demand_view)

        self.refresh_recent()
        self.show_new()
        self._validate()
        style_title_bar(self)

    # ── Form ─────────────────────────────────────────────────────────────
    def _build_form(self, out_dir: str) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(20)
        h1 = QLabel(TEXT["new"])
        h1.setProperty("role", "h1")
        lay.addWidget(h1)

        self.drop = DropZone()
        self.drop.fileChanged.connect(self._validate)
        lay.addWidget(self.drop)

        self.out_picker = PathPicker("dir", out_dir)
        self.out_picker.pathChanged.connect(self._validate)
        self.out_picker.pathChanged.connect(lambda _: self.refresh_recent())
        lay.addWidget(Field(TEXT["out"], self.out_picker))

        self.model = SegmentedControl(MODELS, "medium")
        self.model_field = Field(TEXT["model"], self.model, MODEL_HINTS["medium"])
        self.model.changed.connect(lambda m: self.model_field.setHint(MODEL_HINTS[m]))
        lay.addWidget(self.model_field)

        self.review_box = QWidget()
        self.review_box.setObjectName("ReviewBox")
        self.review_box.setAttribute(Qt.WA_StyledBackground, True)
        rb = QVBoxLayout(self.review_box)
        rb.setContentsMargins(18, 16, 18, 16)
        rb.setSpacing(12)
        self.review = ToggleRow(TEXT["review"], TEXT["review_hint"], checked=False)
        self.review.toggled.connect(self._on_review)
        rb.addWidget(self.review)
        self.key_panel = QWidget()
        kl = QHBoxLayout(self.key_panel)
        kl.setContentsMargins(0, 0, 0, 0)
        kl.setSpacing(8)
        self.key = SecretEdit()
        self.key.textChanged.connect(self._validate)
        kl.addWidget(self.key, 1)
        self.save_key = glass_button(TEXT["save"])
        self.remove_key = glass_button(TEXT["remove"])
        for b in (self.save_key, self.remove_key):
            b.setProperty("size", "s")
            kl.addWidget(b)
        self.save_key.clicked.connect(lambda: self.save_key_requested.emit(self.key.text().strip()))
        self.remove_key.clicked.connect(self.delete_key_requested)
        self.key_field = Field(TEXT["key"], self.key_panel, TEXT["key_hint"])
        rb.addWidget(self.key_field)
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
        self.key_field.setVisible(on)
        set_prop(self.review_box, "active", "true" if on else "false")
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
        elif self.review.isChecked() and not self.key.text().strip():
            kind, msg = "warn", TEXT["st_no_key"]
        else:
            kind, msg = "ready", TEXT["st_ready"]
        self.status.set(kind, msg)
        self.cta.setEnabled(kind == "ready" and not self.busy)
        self.save_key.setEnabled(bool(self.key.text().strip()))

    def job(self) -> dict:
        review = self.review.isChecked()
        return {"file": self.drop.path(), "out_dir": self.out_picker.path(), "model": self.model.value(),
                "review": review, "api_key": self.key.text().strip() if review else ""}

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
            self.demand_view.kicker.setText("NÃO FOI CONCLUÍDA")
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

    def refresh_recent(self):
        self.sidebar.set_recent(D.recent(self.out_picker.path()) if hasattr(self, "out_picker") else [])

    # ── Slots for the controller ─────────────────────────────────────────
    @Slot(str)
    def set_key(self, key: str):
        self.key.setText(key)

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
        self.progress.stop()
        self.sidebar.setEnabled(True)
        self.refresh_recent()

    @Slot(str)
    def finish(self, folder: str):
        self._end()
        self.open_demand(folder, finished_now=True)

    @Slot(str, str)
    def fail(self, stage_label: str, message: str):
        self._end()
        text = f"Não foi possível concluir: {stage_label}. {message}".strip()
        if self._job_folder and Path(self._job_folder).is_dir():
            self.open_demand(self._job_folder, error=text + " Os arquivos já salvos estão abaixo.")
        else:
            self.show_new()
            self.status.set("error", text)
