"""Window background and glass cards."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QWidget

from .. import tokens as T
from ..theme import qcolor


class Background(QWidget):
    """Central widget of every window: 135° pastel gradient + three soft color blobs.

    The blobs are radial gradients (cheap), not real blur. Put all content inside this widget.
    """

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect()
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0.0, qcolor("bg_1"))
        g.setColorAt(0.5, qcolor("bg_2"))
        g.setColorAt(1.0, qcolor("bg_3"))
        p.fillRect(r, g)
        w, h = r.width(), r.height()
        for cx, cy, rad, name, alpha in (
            (0.02 * w, 0.35 * h, 0.42 * h, "blob_pink", 150),
            (1.00 * w, 0.95 * h, 0.55 * h, "blob_sky", 170),
            (0.55 * w, -0.05 * h, 0.40 * h, "blob_lilac", 140),
        ):
            rg = QRadialGradient(QPointF(cx, cy), rad)
            rg.setColorAt(0.0, qcolor(name, alpha))
            rg.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(rg)
            p.drawEllipse(QPointF(cx, cy), rad, rad)


class GlassCard(QFrame):
    """Rounded translucent card (white 50%, 1px white border, soft violet shadow).

    Usage: card = GlassCard(); lay = QVBoxLayout(card); lay.setContentsMargins(30, 28, 30, 28)
    """

    def __init__(self, parent=None, radius: int = T.RADIUS["card"], shadow: bool = True):
        super().__init__(parent)
        self._radius = radius
        self.setAttribute(Qt.WA_StyledBackground, False)
        if shadow:
            blur, dx, dy, color, alpha = T.SHADOW["card"]
            eff = QGraphicsDropShadowEffect(self)
            c = QColor(color)
            c.setAlpha(alpha)
            eff.setBlurRadius(blur)
            eff.setOffset(dx, dy)
            eff.setColor(c)
            self.setGraphicsEffect(eff)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)
        p.fillPath(path, QColor(*T.GLASS["card"]))
        p.setPen(QPen(QColor(*T.GLASS["card_border"]), 1))
        p.drawPath(path)
