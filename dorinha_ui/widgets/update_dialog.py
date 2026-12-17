"""Janela de atualização: novidades da versão nova, download com progresso e instalação."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QLabel, QProgressBar, QTextBrowser, QVBoxLayout

from .. import tokens as T
from .buttons import PrimaryButton, glass_button
from .mascot import Mascot


class UpdateDialog(QDialog):
    """update_requested: a pessoa clicou em "Atualizar agora". auto_changed: caixa "procurar ao abrir"."""

    update_requested = Signal()
    auto_changed = Signal(bool)

    def __init__(self, current: str, new: str, notes: str, auto: bool, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Atualizar a Dorinha")
        self.setModal(True)
        self.resize(560, 600)
        self.setStyleSheet("QDialog { background: #FFFFFF; }")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        head = QHBoxLayout()
        head.setSpacing(14)
        self.mascot = Mascot(size=84, mood="happy")
        head.addWidget(self.mascot, 0, Qt.AlignVCenter)
        col = QVBoxLayout()
        col.setSpacing(2)
        kicker = QLabel("NOVA VERSÃO")
        kicker.setProperty("role", "caption")
        title = QLabel(f"Dorinha {new} disponível")
        title.setProperty("role", "h2")
        sub = QLabel(f"Você está na versão {current}. Suas demandas, modelos e chaves continuam onde estão.")
        sub.setProperty("role", "hint")
        sub.setWordWrap(True)
        for w in (kicker, title, sub):
            col.addWidget(w)
        head.addLayout(col, 1)
        lay.addLayout(head)

        self.notes = QTextBrowser()
        self.notes.setOpenExternalLinks(True)
        self.notes.setMarkdown(notes or "Sem notas para esta versão.")
        self.notes.setStyleSheet(f"QTextBrowser {{ background: {T.COLORS['bg_1']}; border: none; border-radius: 14px; "
                                 "padding: 10px; font-size: 14px; }")
        lay.addWidget(self.notes, 1)

        self.status = QLabel("A Dorinha vai baixar e verificar o instalador. "
                             "O aplicativo será reiniciado após a atualização.")
        self.status.setProperty("role", "hint")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.hide()
        lay.addWidget(self.bar)

        self.auto = QCheckBox("Procurar atualizações ao abrir a Dorinha (uma vez por dia)")
        self.auto.setChecked(auto)
        self.auto.toggled.connect(self.auto_changed)
        lay.addWidget(self.auto)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.later = glass_button("Agora não")
        self.later.clicked.connect(self.reject)
        self.go = PrimaryButton("Atualizar agora")
        self.go.clicked.connect(self._start)
        buttons.addWidget(self.later)
        buttons.addWidget(self.go)
        lay.addLayout(buttons)
        self._working = False

    def _start(self):
        self.update_requested.emit()

    def set_downloading(self):
        self._working = True
        self.mascot.setMood("listening")
        self.status.setStyleSheet("")
        self.go.setEnabled(False)
        self.later.setEnabled(False)
        self.go.setText("Baixando…")
        self.status.setText("Baixando o instalador…")
        self.bar.setValue(0)
        self.bar.show()

    def set_progress(self, fraction: float):
        self.bar.setValue(int(max(0.0, min(1.0, fraction)) * 1000))
        self.status.setText(f"Baixando o instalador… {fraction:.0%}")

    def set_installing(self):
        self.mascot.setMood("happy")
        self.bar.setValue(1000)
        self.go.setText("Instalando…")
        self.status.setText("Instalador conferido. A Dorinha vai fechar, atualizar e abrir de novo em instantes.")

    def set_error(self, message: str):
        self._working = False
        self.bar.hide()
        self.go.setEnabled(True)
        self.later.setEnabled(True)
        self.mascot.setMood("triste")
        self.go.setText("Tentar novamente")
        self.status.setText(message)
        self.status.setStyleSheet(f"color: {T.COLORS['danger_fg']};")

    def reject(self):
        if not self._working:   # durante o download, não fecha pela metade
            super().reject()
