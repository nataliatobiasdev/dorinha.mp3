"""Buttons. PrimaryButton is painted; the others are QPushButton + QSS variant."""
from __future__ import annotations

from PySide6.QtCore import Property, QEasingCurve, QRectF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QPushButton

from .. import tokens as T
from ..theme import font, qcolor, reduced_motion


class PrimaryButton(QPushButton):
    """Pill button with the "Miau" gradient. One per screen.

    Hover: gradient sweeps back and forth (shimmer) and the shadow grows.
    Pressed: 8% darker. Disabled: flat lilac-grey with muted text.
    """

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setFont(font("button"))
        self.setFixedHeight(T.SIZE["primary_h"])
        self._shift = 0.0
        self._shimmer = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=T.MOTION["shimmer_ms"])
        self._shimmer.setEasingCurve(QEasingCurve.InOutSine)
        self._shimmer.setLoopCount(1)
        self._shimmer.valueChanged.connect(self._on_shift)
        self._shadow = QGraphicsDropShadowEffect(self)
        self._apply_shadow("primary")
        self.setGraphicsEffect(self._shadow)

    def sizeHint(self) -> QSize:
        fm = self.fontMetrics()
        return QSize(fm.horizontalAdvance(self.text()) + 56, T.SIZE["primary_h"])

    def _apply_shadow(self, key: str):
        blur, dx, dy, color, alpha = T.SHADOW[key]
        c = QColor(color)
        c.setAlpha(alpha if self.isEnabled() else 0)
        self._shadow.setBlurRadius(blur)
        self._shadow.setOffset(dx, dy)
        self._shadow.setColor(c)

    def _on_shift(self, v):
        # ping-pong 0 → 1 → 0 within one loop
        self._shift = v * 2 if v <= 0.5 else (1 - v) * 2
        self.update()

    def enterEvent(self, e):
        if self.isEnabled():
            self._apply_shadow("primary_hover")
            if not reduced_motion():
                self._shimmer.start()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._shimmer.stop()
        self._shift = 0.0
        self._apply_shadow("primary")
        self.update()
        super().leaveEvent(e)

    def hideEvent(self, e):
        self._shimmer.stop()
        self._shift = 0.0
        super().hideEvent(e)

    def changeEvent(self, e):
        super().changeEvent(e)
        if hasattr(self, "_shadow"):  # changeEvent fires during __init__ (font change)
            self._apply_shadow("primary")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(r, r.height() / 2, r.height() / 2)
        if self.isEnabled():
            w = r.width()
            off = self._shift * w * 0.5
            g = QLinearGradient(r.left() - off, r.top(), r.right() + w * 0.5 - off, r.bottom())
            for pos, col in T.GRADIENT_PRIMARY:
                c = QColor(col)
                if self.isDown():
                    c = c.darker(108)
                g.setColorAt(pos * 0.67, c)
            g.setColorAt(1.0, QColor(T.GRADIENT_PRIMARY[0][1]))
            p.fillPath(path, g)
            text_color = qcolor("white")
        else:
            p.fillPath(path, qcolor("disabled_bg"))
            text_color = qcolor("muted_2")
        if self.hasFocus():
            p.setPen(qcolor("sky"))
            p.drawPath(path)
        p.setPen(text_color)
        p.setFont(self.font())
        p.drawText(r, Qt.AlignCenter, self.text())


def glass_button(text: str, parent=None) -> QPushButton:
    """Secondary action ("Procurar"). Square-ish, 48 px high, glass."""
    b = QPushButton(text, parent)
    b.setProperty("variant", "glass")
    b.setCursor(Qt.PointingHandCursor)
    return b


def pill_button(text: str, parent=None) -> QPushButton:
    """Small tertiary action in a card header ("Abrir demanda")."""
    b = QPushButton(text, parent)
    b.setProperty("variant", "pill")
    b.setCursor(Qt.PointingHandCursor)
    return b


def danger_button(text: str, parent=None) -> QPushButton:
    """Destructive / cancel action ("Cancelar")."""
    b = QPushButton(text, parent)
    b.setProperty("variant", "danger")
    b.setCursor(Qt.PointingHandCursor)
    return b
