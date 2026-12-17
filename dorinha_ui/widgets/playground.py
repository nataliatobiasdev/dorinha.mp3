"""Responsive stage for the progress animation."""
from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout

from .. import tokens as T
from .surfaces import GlassCard
from .thinking import ThinkingDorinha


class Playground(GlassCard):
    def __init__(self, parent=None):
        super().__init__(parent, radius=T.RADIUS["inner"], shadow=False)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.dorinha = ThinkingDorinha(420)
        lay.addStretch(1)
        lay.addWidget(self.dorinha, 6)
        lay.addStretch(1)
        self.setMaximumHeight(self.dorinha.maximumHeight())

    def start(self):
        self.dorinha.restart()

    def stop(self):
        self.dorinha.stop()
