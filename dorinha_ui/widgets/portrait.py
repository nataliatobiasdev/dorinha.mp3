"""Arte vetorial da Dorinha. A mesma prancheta de 120 unidades serve para o ícone e a animação."""
from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QLinearGradient, QPainter, QPainterPath, QPen, QTransform

from ..theme import qcolor


@dataclass(frozen=True)
class Pose:
    tilt: float = 0
    gaze_x: float = 0
    gaze_y: float = 0
    perk: float = 0
    joy: float = 0
    worry: float = 0
    sleep: float = 0
    openness: float = 1
    lift: float = 0


def _pen(color, width):
    return QPen(qcolor(color), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)


def _oval(p, x, y, rx, ry, fill):
    p.setPen(Qt.NoPen)
    p.setBrush(qcolor(fill) if isinstance(fill, str) else fill)
    p.drawEllipse(QPointF(x, y), rx, ry)


def _gradient(y, end, *colors):
    g = QLinearGradient(0, y, 0, end)
    for i, color in enumerate(colors):
        g.setColorAt(i / (len(colors) - 1), qcolor(color))
    return g


def sparkle(p, x, y, size, color):
    path = QPainterPath(QPointF(0, -size))
    for dx, dy in ((size * .8, 0), (0, size), (-size * .8, 0), (0, -size)):
        path.quadTo(path.currentPosition() * .20 + QPointF(dx, dy) * .20, QPointF(dx, dy))
    p.fillPath(path.translated(x, y), qcolor(color))


def _head(p, k, compact):
    ear = k.perk * 2 - k.worry * 6
    half = QPainterPath(QPointF(60, 26))
    half.cubicTo(55, 26, 50, 26.4, 45, 27.6)
    half.cubicTo(38, 22, 26, 12 - ear, 21, 16 - ear)
    half.cubicTo(16, 19 - ear, 16, 35, 17.5, 45)
    half.cubicTo(13, 51, 11, 58, 11, 67)
    half.cubicTo(11, 92, 33, 101, 60, 101)
    shape = QPainterPath(half)
    shape.connectPath(QTransform(-1, 0, 0, 1, 120, 0).map(half.toReversed()))
    shape.closeSubpath()
    p.setBrush(_gradient(82, 97, "white", "white", "fur_shadow"))
    p.setPen(_pen("outline", 4.2 if compact else 3.1))
    p.drawPath(shape)
    inner = QPainterPath(QPointF(24, 41))
    inner.cubicTo(22, 36, 22, 23 - ear, 25, 23 - ear)
    inner.quadTo(29, 23 - ear, 38, 31)
    inner.quadTo(30, 34, 24, 41)
    for side in (1, -1):
        p.save()
        if side < 0:
            p.translate(120, 0)
            p.scale(-1, 1)
        p.fillPath(inner, _gradient(24 - ear, 41, "paw", "danger_bg"))
        # Bigodes em forma de ondas sonoras.
        for i in range(1 if compact else 2):
            x = 6 - i * 5
            arc = QPainterPath(QPointF(x + 2, 60 - i * 3))
            arc.quadTo(x - 2 - i, 68, x + 2, 76 + i * 3)
            p.strokePath(arc, _pen("sky" if compact else "wave", 3.3 if compact else 2.6))
        p.restore()


def _eye(p, k, side, compact):
    p.save()
    p.translate(60 + side * 20 + k.gaze_x, 63 + k.gaze_y)
    # A pálpebra vira uma curva quando o olho se fecha, sem cobrir a pelagem.
    opening = k.openness * (1 - k.joy) * (1 - k.sleep)
    # The iris stays round behind the eyelids. Only the aperture changes.
    p.scale(1 + .05 * k.perk, 1 + .07 * k.perk)
    arch = k.joy * 11 - k.sleep * 7
    edge = 8 + 1.5 * opening
    y = arch * .27
    lid = QPainterPath(QPointF(-edge, y))
    top = -arch * .73 - 14.6 * opening
    bottom = -arch * .73 + 14.6 * opening
    handle = edge * (.35 + .65 * opening)
    lid.cubicTo(-handle, top, handle, top, edge, y)
    lid.cubicTo(handle, bottom, -handle, bottom, -edge, y)
    if opening > 0:
        p.save()
        p.setClipPath(lid)
        p.fillPath(lid, _gradient(-7, 11, "eye_green_dark", "eye_green", "mint"))
        _oval(p, 0, -1.7, 7.3, 8.2, "pupil")
        _oval(p, -3.5, -5, 3.6, 3.6, "white")
        _oval(p, 4.2, 2.3, 1.75, 1.75, "white")
        if not compact:
            _oval(p, -4, 7, 1.1, 1.1, "mint")
        p.restore()
    p.strokePath(lid, _pen("pupil", 3.6 - 1.55 * opening))
    if k.worry:
        p.setOpacity(k.worry)
        p.setPen(_pen("outline", 2.5))
        p.drawLine(QPointF(-5 * side, -19), QPointF(4 * side, -15))
    p.restore()


def _muzzle(p, k, compact):
    p.save()
    p.translate(60 + k.gaze_x * .7, 71 + k.gaze_y * .5)
    pink = QPainterPath(QPointF(-3.5, 0))
    pink.cubicTo(-4, -2.7, 4, -2.7, 3.5, 0)
    pink.quadTo(0, 6, -3.5, 0)
    p.fillPath(pink, qcolor("nose"))
    y = 5 + 1.6 * k.worry
    smile = QPainterPath(QPointF(-7, y))
    bend = 11 - 9 * k.worry
    smile.quadTo(-3, bend, 0, 5)
    smile.quadTo(3, bend, 7, y)
    if k.joy > .01:
        mouth = QPainterPath(smile)
        lip = 9 + 6 * k.joy
        mouth.cubicTo(5 + k.joy, 9 + 4 * k.joy, 2 + 2 * k.joy, lip, 0, 5 + 10 * k.joy)
        mouth.cubicTo(-2 - 2 * k.joy, lip, -5 - k.joy, 9 + 4 * k.joy, -7, y)
        p.fillPath(mouth, _gradient(7, 15, "mouth_shadow", "tongue", "paw"))
        smile = mouth
    p.strokePath(smile, _pen("outline", 3.1 if compact else 2.3))
    p.restore()


def draw_cat(p: QPainter, k: Pose, *, compact=False, paws=True):
    p.save()
    p.translate(60, 74 - k.lift)
    p.rotate(k.tilt)
    p.translate(-60, -74)
    _head(p, k, compact)
    for side in (-1, 1):
        x = 60 + 32 * side
        _oval(p, x, 77, 8.8, 4.7, _gradient(72, 82, "danger_bg", "paw_soft", "paw_soft"))
        if not compact:
            for dx in (-2, 2):
                p.setPen(_pen("paw", 1.4))
                p.drawLine(QPointF(x + dx + .6, 76), QPointF(x + dx - .6, 78))
        _eye(p, k, side, compact)
    _muzzle(p, k, compact)
    p.restore()
    if paws:
        for side in (-1, 1):
            x = 60 + 25 * side
            y = 98 - .35 * k.lift
            p.setPen(_pen("outline", 2.6))
            p.setBrush(_gradient(y, y + 10, "white", "fur_shadow"))
            p.drawEllipse(QPointF(x, y), 11, 8.5)
            p.setPen(_pen("outline", 1.7))
            for dx in (-3, 3):
                p.drawLine(QPointF(x + dx, y + 5), QPointF(x + dx, y + 8))
