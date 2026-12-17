"""Progress and result scenes. All geometry is in logical units, independent of DPI."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QSize, Qt
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QSizePolicy

from .. import tokens as T
from ..theme import qcolor
from .mascot import MOODS, Mascot, animate, blend
from .portrait import draw_cat, sparkle

EXPRESSIONS = ("pensativa", "curiosa", "feliz", "concentrada")
HOLD = T.MOTION["expression_ms"] / 1000
BLEND = T.MOTION["blend_ms"] / 1000


class ThinkingDorinha(Mascot):
    def __init__(self, width: int = 320, parent=None):
        super().__init__(width, parent=parent)
        self.stop()
        self._hint = QSize(width, round(width * .5))
        self.setMinimumSize(200, 100)
        self.setMaximumSize(520, 190)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.resize(self._hint)
        self.setAccessibleName("Dorinha acompanhando a transcrição")

    def sizeHint(self):
        return self._hint

    def restart(self):
        self.stop()
        self._t = 0.
        self.start()
        self.update()

    def pose(self, t: float | None = None) -> dict:
        t = self._t if t is None else t
        index = int(t / HOLD) % len(EXPRESSIONS)
        expression = EXPRESSIONS[index]
        following = EXPRESSIONS[(index + 1) % len(EXPRESSIONS)]
        fraction = (t % HOLD - HOLD + BLEND) / BLEND
        k = blend(MOODS[expression], MOODS[following], fraction)
        return {"expression": expression, "face": animate(k, t)}

    def paintEvent(self, _):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.translate(self.width() / 2, self.height() / 2)
            scale = min(self.width() / 320, self.height() / 132)
            p.scale(scale, scale)
            k = self.pose()["face"]
            self._waves(p)
            for x, y, radius, color in ((-78, -31, 6, "gold"), (69, -40, 5, "paw"),
                                         (90, 40, 6, "lavender"), (-63, 41, 4, "paw")):
                sparkle(p, x, y, radius * (1 + .18 * math.sin(self._t * 2 + x)), color)
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor("amethyst", 25))
            p.drawEllipse(QPointF(0, 46), 46 - k.lift, 6)
            p.translate(-60, -60)
            draw_cat(p, k)

    def _waves(self, p):
        # Decorative waves. Keep rhythm independent of audio content and progress.
        for side in (-1, 1):
            for i in range(11):
                x = side * (73 + 8 * i)
                envelope = math.sin(math.pi * (i + 1) / 12)
                h = 1.5 + envelope * (10 + 7 * math.sin(self._t * 3.3 - i * 1.45 + side))
                pen = QPen(qcolor("lavender" if side < 0 else "wave", round(90 + 115 * envelope)),
                           4.6, Qt.SolidLine, Qt.RoundCap)
                p.setPen(pen)
                p.drawLine(QPointF(x, 6 - h), QPointF(x, 6 + h))


class ResultDorinha(Mascot):
    """A gentle, open-eyed expression for results that still need a human check."""

    def __init__(self, success: bool = True, width: int = 150, parent=None, *, attention=False):
        mood = ("atenta" if attention else "feliz") if success else "triste"
        super().__init__(width, mood, parent=parent)

    def pose(self, t: float | None = None) -> dict:
        return {"expression": self.mood, "face": animate(self._pose, self._t if t is None else t)}
