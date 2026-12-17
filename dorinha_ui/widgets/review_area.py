"""Revisão com IA: liga/desliga, abas por provedor (Gemini, DeepSeek) e tutoriais."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit, QStackedWidget,
                               QTextBrowser, QVBoxLayout, QWidget)

from ..theme import set_prop
from ..tutorials import SUMMARY, TUTORIALS
from .buttons import glass_button, pill_button
from .controls import SegmentedControl, ToggleRow
from .fields import Field, SecretEdit

PROVIDERS = [("gemini", "Gemini"), ("deepseek", "DeepSeek")]
LABEL_TO_ID = {label: pid for pid, label in PROVIDERS}
DEFAULT_MODELS = {"gemini": "gemini-3.5-flash-lite"}
KEY_PLACEHOLDER = {"gemini": "AIza…", "deepseek": "sk-…"}


class TutorialDialog(QDialog):
    def __init__(self, provider: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Como configurar: " + dict(PROVIDERS)[provider])
        self.resize(640, 640)
        self.setStyleSheet("QDialog { background: #FFFFFF; }")
        lay = QVBoxLayout(self)
        view = QTextBrowser()
        view.setOpenExternalLinks(True)
        view.setHtml(TUTORIALS[provider])
        view.setStyleSheet("QTextBrowser { background: #FFFFFF; border: none; font-size: 14px; }")
        lay.addWidget(view)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.button(QDialogButtonBox.Close).setText("Fechar")
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)


class ReviewArea(QWidget):
    changed = Signal()
    toggled = Signal(bool)
    save_key_requested = Signal(str, str)   # provider, key
    delete_key_requested = Signal(str)      # provider

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ReviewBox")
        self.setAttribute(Qt.WA_StyledBackground, True)
        rb = QVBoxLayout(self)
        rb.setContentsMargins(18, 16, 18, 16)
        rb.setSpacing(12)
        self.review = ToggleRow("Revisão com IA",
                                "Envia a transcrição e dados técnicos para revisão. O áudio fica no computador.")
        self.review.toggled.connect(self._on_toggle)
        rb.addWidget(self.review)

        self.panel = QWidget()
        pl = QVBoxLayout(self.panel)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(10)
        self.tabs = SegmentedControl([label for _, label in PROVIDERS], "Gemini")
        self.tabs.changed.connect(self._on_tab)
        pl.addWidget(self.tabs)
        self.stack = QStackedWidget()
        pl.addWidget(self.stack)
        rb.addWidget(self.panel)

        self.keys: dict[str, SecretEdit] = {}
        self.models: dict[str, QLineEdit] = {}
        self.save_buttons: dict[str, QWidget] = {}
        for pid, label in PROVIDERS:
            self.stack.addWidget(self._page(pid, label))
        self._on_toggle(False)

    def _page(self, pid: str, label: str) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        top = QHBoxLayout()
        summary = QLabel(SUMMARY[pid])
        summary.setProperty("role", "hint")
        summary.setWordWrap(True)
        top.addWidget(summary, 1)
        how = pill_button("Como configurar")
        how.setAccessibleName(f"Como configurar o {label}")
        how.clicked.connect(lambda _=False, p=pid: TutorialDialog(p, self).exec())
        top.addWidget(how, 0, Qt.AlignTop)
        lay.addLayout(top)
        row = QHBoxLayout()
        row.setSpacing(12)
        if pid in KEY_PLACEHOLDER:
            box = QWidget()
            kl = QHBoxLayout(box)
            kl.setContentsMargins(0, 0, 0, 0)
            kl.setSpacing(8)
            key = SecretEdit(KEY_PLACEHOLDER[pid])
            key.textChanged.connect(self.changed)
            kl.addWidget(key, 1)
            save, remove = glass_button("Salvar"), glass_button("Remover")
            for b in (save, remove):
                b.setProperty("size", "s")
                kl.addWidget(b)
            save.clicked.connect(lambda _=False, p=pid: self.save_key_requested.emit(p, self.keys[p].text().strip()))
            remove.clicked.connect(lambda _=False, p=pid: self.delete_key_requested.emit(p))
            key.textChanged.connect(lambda t, b=save: b.setEnabled(bool(t.strip())))
            save.setEnabled(False)
            self.keys[pid], self.save_buttons[pid] = key, save
            row.addWidget(Field("Chave da API", box, "Salva no Windows para este usuário."), 3)
        if pid in DEFAULT_MODELS:
            model = QLineEdit(DEFAULT_MODELS[pid])
            model.setPlaceholderText(DEFAULT_MODELS[pid])
            model.textChanged.connect(self.changed)
            self.models[pid] = model
            row.addWidget(Field("Modelo", model, "Veja “Como configurar”."), 2)
        lay.addLayout(row)
        return page

    # ── state ──
    def _on_toggle(self, on: bool):
        self.panel.setVisible(on)
        set_prop(self, "active", "true" if on else "false")
        self.toggled.emit(on)
        self.changed.emit()

    def _on_tab(self, label: str):
        self.stack.setCurrentIndex([l for _, l in PROVIDERS].index(label))
        self.changed.emit()

    def isChecked(self) -> bool:
        return self.review.isChecked()

    def setChecked(self, v: bool):
        self.review.setChecked(v)

    def provider(self) -> str:
        return LABEL_TO_ID[self.tabs.value()]

    def set_provider(self, pid: str):
        self.tabs.setValue(dict(PROVIDERS)[pid])

    def key(self) -> str:
        edit = self.keys.get(self.provider())
        return edit.text().strip() if edit else ""

    def set_key(self, pid: str, key: str):
        self.keys[pid].setText(key)

    def model(self) -> str:
        edit = self.models.get(self.provider())
        return (edit.text().strip() or DEFAULT_MODELS[self.provider()]) if edit else ""

    def problem(self) -> str | None:
        """Mensagem de validação, ou None se a configuração da aba atual estiver completa."""
        if not self.isChecked():
            return None
        if not self.key():
            return f"Informe a chave do {dict(PROVIDERS)[self.provider()]} ou desative a revisão."
        return None
