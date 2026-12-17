"""The Dorinha mascot (white cat, green eyes, sound-wave whiskers)."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, Qt
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import QWidget

from .. import tokens as T
from ..theme import asset, reduced_motion

MOODS = {
    "default": "dorinha-default.svg",     # idle, forms, sidebar
    "listening": "dorinha-listening.svg",  # while transcribing
    "happy": "dorinha-happy.svg",          # finished successfully
    "sleep": "dorinha-sleep.svg",          # empty states
}


class Mascot(QWidget):
    """Fixed-size box with the SVG inside; the SVG floats up and down (unless reduced motion).

    m = Mascot(size=96, mood="default", float_=True); m.setMood("happy")
    """

    def __init__(self, size: int = 96, mood: str = "default", float_: bool = True, parent=None):
        super().__init__(parent)
        amp = T.MOTION["float_px"] if float_ else 0
        self.setFixedSize(size, size + amp * 2)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAccessibleName("Dorinha")
        self._svg = QSvgWidget(self)
        self._svg.setFixedSize(size, size)
        self._svg.move(0, amp)
        self.setMood(mood)
        self._anim = None
        if float_ and not reduced_motion():
            a = QPropertyAnimation(self._svg, b"pos", self)
            a.setDuration(T.MOTION["float_ms"])
            a.setStartValue(QPoint(0, amp))
            a.setKeyValueAt(0.5, QPoint(0, 0))
            a.setEndValue(QPoint(0, amp))
            a.setEasingCurve(QEasingCurve.InOutSine)
            a.setLoopCount(-1)
            a.start()
            self._anim = a

    def setMood(self, mood: str):
        self._svg.load(asset("mascot", MOODS[mood]))
