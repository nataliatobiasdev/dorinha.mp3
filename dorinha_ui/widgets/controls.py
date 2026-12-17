"""Toggle switch, toggle row and segmented control."""
from __future__ import annotations

from PySide6.QtCore import Property, QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter
from PySide6.QtWidgets import QAbstractButton, QButtonGroup, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import tokens as T
from ..theme import qcolor, reduced_motion


class ToggleSwitch(QAbstractButton):
    """52×30 switch. OFF: grey track. ON: violet→blue gradient. Smooth knob movement."""

    def __init__(self, parent=None, checked: bool = False):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(T.SIZE["toggle_w"], T.SIZE["toggle_h"])
        self._pos = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(T.MOTION["base_ms"])
        self._anim.setEasingCurve(QEasingCurve.InOutCubic)
        self.toggled.connect(self._animate)

    def sizeHint(self):
        return QSize(T.SIZE["toggle_w"], T.SIZE["toggle_h"])

    def _get_knob(self):
        return self._pos

    def _set_knob(self, v):
        self._pos = v
        self.update()

    knob = Property(float, _get_knob, _set_knob)

    def _animate(self, on: bool):
        end = 1.0 if on else 0.0
        self._anim.stop()
        if reduced_motion():
            self._set_knob(end)
            return
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(end)
        self._anim.start()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        rad = r.height() / 2
        if self.isChecked():
            g = QLinearGradient(r.topLeft(), r.bottomRight())
            for pos, col in T.GRADIENT_TOGGLE:
                g.setColorAt(pos, QColor(col))
            p.setBrush(g)
        else:
            p.setBrush(qcolor("track_off"))
        p.setPen(qcolor("sky") if self.hasFocus() else Qt.NoPen)
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), rad, rad)
        k = T.SIZE["toggle_knob"]
        pad = (r.height() - k) / 2
        x = pad + self._pos * (r.width() - k - 2 * pad)
        p.setPen(QColor(45, 37, 68, 40))
        p.setBrush(qcolor("white"))
        p.drawEllipse(QRectF(x, pad, k, k))


class ToggleRow(QWidget):
    """Switch + title + hint. The whole row is clickable."""

    toggled = Signal(bool)

    def __init__(self, title: str, hint: str = "", checked: bool = False, parent=None):
        super().__init__(parent)
        self.switch = ToggleSwitch(checked=checked)
        self.switch.setAccessibleName(title)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)
        lay.addWidget(self.switch, 0, Qt.AlignVCenter)
        text = QVBoxLayout()
        text.setSpacing(2)
        t = QLabel(title)
        t.setProperty("role", "label")
        t.setStyleSheet("font-size: 15px;")
        text.addWidget(t)
        if hint:
            h = QLabel(hint)
            h.setProperty("role", "hint")
            h.setWordWrap(True)
            text.addWidget(h)
        lay.addLayout(text, 1)
        self.setCursor(Qt.PointingHandCursor)
        self.switch.toggled.connect(self.toggled)

    def mouseReleaseEvent(self, e):
        self.switch.toggle()

    def isChecked(self) -> bool:
        return self.switch.isChecked()

    def setChecked(self, v: bool):
        self.switch.setChecked(v)


class SegmentedControl(QWidget):
    """Exclusive pill options (Whisper model). Styled by #SegmentedControl in QSS."""

    changed = Signal(str)

    def __init__(self, options: list[str], current: str | None = None, parent=None):
        super().__init__(parent)
        self.setObjectName("SegmentedControl")
        self.setAttribute(Qt.WA_StyledBackground, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(4)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        for opt in options:
            b = QPushButton(opt)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setProperty("value", opt)
            self._group.addButton(b)
            lay.addWidget(b, 1)
        self._group.buttonToggled.connect(self._emit)
        self.setValue(current or options[0])

    def _emit(self, btn, checked):
        if checked:
            self.changed.emit(btn.property("value"))

    def value(self) -> str:
        b = self._group.checkedButton()
        return b.property("value") if b else ""

    def setValue(self, v: str):
        for b in self._group.buttons():
            if b.property("value") == v:
                b.setChecked(True)
