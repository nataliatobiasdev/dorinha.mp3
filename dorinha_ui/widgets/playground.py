"""Cartão da tela de progresso: a carinha da Dorinha pensando, com emojis saindo da cabeça."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout

from .surfaces import GlassCard
from .thinking import ThinkingDorinha


class Playground(GlassCard):
    """Mostra a Dorinha mudando de expressão enquanto a transcrição roda. Sem texto."""

    def __init__(self, parent=None):
        super().__init__(parent, radius=20, shadow=False)
        self.setAccessibleName("Dorinha pensando enquanto transcreve")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 8, 16, 8)
        self.dorinha = ThinkingDorinha(300)
        lay.addStretch(1)
        lay.addWidget(self.dorinha, 0, Qt.AlignCenter)
        lay.addStretch(1)

    def start(self):
        self.dorinha._t = 0.0
        self.dorinha.start()

    def stop(self):
        self.dorinha.stop()

    def hideEvent(self, e):
        self.stop()
        super().hideEvent(e)
