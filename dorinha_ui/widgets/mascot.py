"""Shared clock and expressions for the brand, update dialog, progress and results."""
from __future__ import annotations

import math
from dataclasses import fields, replace

from PySide6.QtCore import QElapsedTimer, Qt, QTimer
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from .. import tokens as T
from ..theme import reduced_motion
from .portrait import Pose, draw_cat

MOODS = {
    "default": Pose(),
    "listening": Pose(tilt=-3, perk=.7),
    "happy": Pose(joy=1),
    "sleep": Pose(sleep=1),
    "pensativa": Pose(tilt=-3, gaze_x=1.8, gaze_y=-1.6),
    "curiosa": Pose(tilt=5, perk=1),
    "feliz": Pose(joy=1),
    "concentrada": Pose(tilt=-1, gaze_y=1.2, perk=.25),
    "triste": Pose(tilt=-4, worry=1, gaze_y=1.4),
    "atenta": Pose(tilt=3, perk=.4),
}
LABELS = {
    "default": "Dorinha", "listening": "Dorinha ouvindo", "happy": "Dorinha feliz",
    "sleep": "Dorinha dormindo", "feliz": "Dorinha feliz", "triste": "Dorinha preocupada",
    "atenta": "Dorinha atenta",
}


def blend(a: Pose, b: Pose, fraction: float) -> Pose:
    """Smoothstep keeps velocity continuous at both ends of every transition."""
    if fraction >= 1:
        return b
    if fraction <= 0:
        return a
    s = fraction
    s = s * s * (3 - 2 * s)
    return Pose(*(getattr(a, f.name) * (1 - s) + getattr(b, f.name) * s for f in fields(Pose)))


def animate(k: Pose, t: float, intensity=1.) -> Pose:
    breath = math.sin(math.tau * t / 4.6)
    phase = t % 13.6
    distance = min(abs(phase - beat) for beat in (2.1, 5.6, 9.5, 9.84))
    blink = min(1., distance / .115)
    twitch = max(0., 1 - abs(phase - 4.6) / .28)
    return replace(k, openness=blink * blink * (3 - 2 * blink),
                   perk=k.perk + .8 * math.sin(twitch * math.pi / 2) ** 2,
                   lift=1.65 * intensity * breath,
                   tilt=k.tilt + intensity * math.sin(t * math.tau / 6.8) * 1.5)


class Mascot(QWidget):
    """Animation is requested independently of visibility, including before a page opens."""

    def __init__(self, size: int = 96, mood: str = "default", float_: bool = True, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._small = size < 80
        self._wanted = float_
        self.animated = float_ and not reduced_motion()
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.setInterval(T.MOTION["frame_ms"])
        self._timer.timeout.connect(self._tick)
        self._clock = QElapsedTimer()
        self._t = 0.
        self._offset = 0.
        self._changed_at = -1.
        self.setMood(mood)

    def setMood(self, mood: str):
        if self.running():
            self._source = self._current_pose()
            self._changed_at = self._t
        else:
            self._source = MOODS[mood]
        self._pose = MOODS[mood]
        self.mood = mood
        self.setAccessibleName(LABELS.get(mood, "Dorinha"))
        self.update()

    def _current_pose(self):
        return blend(self._source, self._pose, (self._t - self._changed_at) * 1000 / T.MOTION["blend_ms"])

    def running(self):
        return self._timer.isActive()

    def _sync(self):
        if self._wanted and self.animated and self.isVisible() and not self.window().isMinimized():
            if not self.running():
                self._offset = self._t
                self._clock.start()
                self._timer.start()
        else:
            self._timer.stop()

    def start(self):
        self._wanted = True
        self._sync()

    def stop(self):
        self._wanted = False
        self._timer.stop()

    def showEvent(self, e):
        super().showEvent(e)
        self._sync()

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def _tick(self):
        self._t = self._offset + self._clock.elapsed() / 1000
        self.update()

    def paintEvent(self, _):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.translate(self.width() / 2, self.height() / 2)
            s = min(self.width(), self.height()) / 124
            p.scale(s, s)
            p.translate(-60, -58 if self._small else -60)
            k = animate(self._current_pose(), self._t, .55 if self._small else 1)
            draw_cat(p, k, compact=self._small, paws=not self._small)
