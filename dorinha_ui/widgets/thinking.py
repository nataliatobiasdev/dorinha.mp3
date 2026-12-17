"""A carinha da Dorinha pensando enquanto a transcrição roda (tela de progresso) e no resultado.

O rosto segue as medidas do SVG da mascote (viewBox 120) e alterna expressões: pensativa, curiosa,
feliz e concentrada. Tudo é calculado a partir do tempo (pose(t)), sem estado aleatório.
ResultDorinha mostra só a carinha: feliz (deu certo) ou triste (deu erro).
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .. import tokens as T
from ..theme import qcolor, reduced_motion

CANVAS_W, CANVAS_H = 320.0, 165.0
FACE_SCALE = 1.2                     # 120 unidades do SVG → 144 px na tela lógica
FACE_ORIGIN = QPointF(88, 18)        # canto superior esquerdo do rosto na tela lógica
SOUND = "#6EB8FF"

EXPRESSIONS = ["pensativa", "curiosa", "feliz", "concentrada"]
HOLD = 3.4        # segundos em cada expressão


def _alpha(color: str, a: int) -> QColor:
    c = QColor(color)
    c.setAlpha(a)
    return c


class ThinkingDorinha(QWidget):
    def __init__(self, width: int = 320, parent=None):
        super().__init__(parent)
        self.setFixedSize(width, round(width * CANVAS_H / CANVAS_W))
        self.setAccessibleName("Dorinha pensando enquanto transcreve")
        self._t = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self.animated = not reduced_motion()

    def running(self) -> bool:
        return self._timer.isActive()

    def start(self):
        if self.animated:
            self._timer.start()

    def stop(self):
        self._timer.stop()

    def hideEvent(self, e):
        self.stop()
        super().hideEvent(e)

    def _tick(self):
        self._t += 0.033
        self.update()

    # ── Pose no instante t ────────────────────────────────────────────────
    def pose(self, t: float | None = None) -> dict:
        t = self._t if t is None else t
        index = int(t // HOLD) % len(EXPRESSIONS)
        expression = EXPRESSIONS[index]
        since = t % HOLD
        pop = 1 - 0.05 * math.exp(-since * 9) * math.cos(since * 22)   # quique ao trocar de expressão
        blink_phase = (t + 1.3) % 2.9
        blink = 1.0 if blink_phase > 0.14 else abs(blink_phase - 0.07) / 0.07
        tilt = {"pensativa": -6, "curiosa": 9, "feliz": 0, "concentrada": -2}[expression]
        return {"expression": expression, "pop": pop, "blink": blink, "tilt": tilt * min(1.0, since * 4),
                "float": 3 * math.sin(t * 1.6),
 "wave": (math.sin(t * 5) + 1) / 2}

    # ── Desenho ────────────────────────────────────────────────────────────
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        s = min(self.width() / CANVAS_W, self.height() / CANVAS_H)
        p.translate((self.width() - CANVAS_W * s) / 2, (self.height() - CANVAS_H * s) / 2)
        p.scale(s, s)
        k = self.pose()
        self._shadow(p)
        p.save()
        p.translate(FACE_ORIGIN + QPointF(0, k["float"]))
        p.scale(FACE_SCALE, FACE_SCALE)
        p.translate(60, 110)                    # quique e inclinação a partir do queixo
        p.rotate(k["tilt"])
        p.scale(1 / k["pop"], k["pop"])
        p.translate(-60, -110)
        self._face(p, k)
        p.restore()
        p.end()

    def _shadow(self, p: QPainter):
        p.setPen(Qt.NoPen)
        p.setBrush(_alpha(T.COLORS["amethyst"], 24))
        p.drawEllipse(QPointF(160, 155), 52, 7)

    def _face(self, p: QPainter, k: dict):
        e = k["expression"]
        ink = QPen(qcolor("ink"), 3.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        # ondinhas de som (pulsam quando está concentrada)
        p.setBrush(Qt.NoBrush)
        strength = 0.35 + 0.65 * k["wave"] if e == "concentrada" else 1.0
        p.setPen(QPen(_alpha(SOUND, round(255 * strength)), 3.5, Qt.SolidLine, Qt.RoundCap))
        for path in () if e == "triste" else ("M14 62 Q8 70 14 78", "M7 56 Q-1 70 7 84", "M106 62 Q112 70 106 78", "M113 56 Q121 70 113 84"):
            nums = [float(x) for x in path.replace("M", "").replace("Q", "").split()]
            arc = QPainterPath(QPointF(nums[0], nums[1]))
            arc.quadTo(QPointF(nums[2], nums[3]), QPointF(nums[4], nums[5]))
            p.drawPath(arc)
        # orelhas (curiosa: mais em pé; triste: caídas para os lados)
        perk = 3 if e == "curiosa" else 0
        droop = (9, 9) if e == "triste" else (0, 0)
        for outer, inner in ((((24, 54), (29 - perk - droop[0], 14 - perk + droop[1]), (54, 34)),
                              ((31, 44), (33 - perk - droop[0] * 0.7, 25 - perk + droop[1] * 0.7), (45, 35))),
                             (((96, 54), (91 + perk + droop[0], 14 - perk + droop[1]), (66, 34)),
                              ((89, 44), (87 + perk + droop[0] * 0.7, 25 - perk + droop[1] * 0.7), (75, 35)))):
            p.setPen(ink)
            p.setBrush(qcolor("white"))
            p.drawPolygon([QPointF(*pt) for pt in outer])
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor("paw_soft"))
            p.drawPolygon([QPointF(*pt) for pt in inner])
        # rosto
        p.setPen(ink)
        p.setBrush(qcolor("white"))
        p.drawEllipse(QPointF(60, 68), 44, 38)
        p.setPen(Qt.NoPen)
        p.setBrush(_alpha(T.COLORS["paw_soft"], 255 if e == "feliz" else 200))
        p.drawEllipse(QPointF(29, 80), 7, 4)
        p.drawEllipse(QPointF(91, 80), 7, 4)
        # nariz
        nose = QPainterPath(QPointF(57, 76))
        nose.lineTo(QPointF(63, 76))
        nose.lineTo(QPointF(60, 79.5))
        nose.closeSubpath()
        p.setPen(QPen(qcolor("paw"), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(qcolor("paw"))
        p.drawPath(nose)
        self._eyes(p, e, k["blink"])
        self._mouth(p, e)

    def _eyes(self, p: QPainter, e: str, blink: float):
        if e == "feliz":
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(qcolor("eye_green_dark"), 4, Qt.SolidLine, Qt.RoundCap))
            for x in (42, 78):
                arc = QPainterPath(QPointF(x - 9, 68))
                arc.quadTo(QPointF(x, 58), QPointF(x + 9, 68))
                p.drawPath(arc)
            return
        look = {"pensativa": (3.5, -3.5), "curiosa": (0, 0), "concentrada": (0, 2.5), "triste": (0, 2.5)}[e]
        r = 11 if e == "curiosa" else 9.5
        for x in (42, 78):
            p.save()
            p.translate(x, 66)
            p.scale(1, max(0.08, blink))
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor("eye_green"))
            p.drawEllipse(QPointF(0, 0), r, r)
            p.setBrush(qcolor("eye_green_dark"))
            p.drawEllipse(QPointF(look[0], 1 + look[1]), r * 0.53, r * 0.53)
            p.setBrush(qcolor("white"))
            p.drawEllipse(QPointF(3.5 + look[0] * 0.4, -3.5 + look[1] * 0.4), 3.2, 3.2)
            p.drawEllipse(QPointF(-3, 4.5), 1.5, 1.5)
            if e == "concentrada":              # pálpebra baixa: olhar focado
                p.setBrush(qcolor("white"))
                p.drawRect(QRectF(-r - 1, -r - 1, 2 * r + 2, r * 0.85))
                p.setPen(QPen(qcolor("ink"), 3, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(-r + 1, -r * 0.15), QPointF(r - 1, -r * 0.15))
            if e == "triste":                   # pálpebra caída para fora: carinha tristonha
                outward = -1 if x < 60 else 1
                lid = QPainterPath(QPointF(-r - 2, -r - 2))
                lid.lineTo(QPointF(r + 2, -r - 2))
                lid.lineTo(QPointF(r + 2, -r * (0.1 if outward > 0 else 0.55)))
                lid.lineTo(QPointF(-r - 2, -r * (0.55 if outward > 0 else 0.1)))
                lid.closeSubpath()
                p.setBrush(qcolor("white"))
                p.drawPath(lid)
                p.setPen(QPen(qcolor("ink"), 2.6, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(-r, -r * (0.55 if outward > 0 else 0.1)), QPointF(r, -r * (0.1 if outward > 0 else 0.55)))
            p.restore()
        if e == "triste":                       # lagriminha
            tear = QPainterPath(QPointF(38, 77))
            tear.quadTo(QPointF(34, 84), QPointF(38, 86))
            tear.quadTo(QPointF(42, 84), QPointF(38, 77))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(SOUND))
            p.drawPath(tear)

    def _mouth(self, p: QPainter, e: str):
        pen = QPen(qcolor("ink"), 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        if e == "feliz":
            path = QPainterPath(QPointF(52, 81))
            path.quadTo(QPointF(60, 92), QPointF(68, 81))
            path.closeSubpath()
            p.setPen(pen)
            p.setBrush(qcolor("paw"))
            p.drawPath(path)
        elif e == "triste":
            path = QPainterPath(QPointF(53, 87))
            path.quadTo(QPointF(60, 80.5), QPointF(67, 87))
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        elif e == "curiosa":
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor("ink"))
            p.drawEllipse(QPointF(60, 84.5), 3.5, 3.2)
        elif e == "pensativa":
            path = QPainterPath(QPointF(55, 84))
            path.quadTo(QPointF(60, 82), QPointF(66, 83))
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        else:
            path = QPainterPath(QPointF(53.5, 81))
            path.quadTo(QPointF(56.75, 85.5), QPointF(60, 81))
            path.quadTo(QPointF(63.25, 85.5), QPointF(66.5, 81))
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)


class ResultDorinha(ThinkingDorinha):
    """Carinha do resultado, sem enfeites: feliz (deu certo) ou triste (deu erro)."""

    def __init__(self, success: bool = True, width: int = 150, parent=None):
        self.success = success
        self.canvas = (140.0, 150.0)
        QWidget.__init__(self, parent)
        self.setFixedSize(width, round(width * self.canvas[1] / self.canvas[0]))
        self.setAccessibleName("Dorinha feliz: missão cumprida" if success else "Dorinha triste: a demanda deu erro")
        self._t = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self.animated = not reduced_motion()

    def showEvent(self, e):
        self.start()
        super().showEvent(e)

    def pose(self, t: float | None = None) -> dict:
        t = self._t if t is None else t
        speed = 1.0 if self.success else 0.6
        return {"expression": "feliz" if self.success else "triste", "pop": 1.0, "blink": 1.0,
                "tilt": (4 * math.sin(t * 1.4)) if self.success else -5, "float": 2.5 * math.sin(t * 1.6 * speed),
                "wave": 1.0}

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        cw, ch = self.canvas
        s = min(self.width() / cw, self.height() / ch)
        p.translate((self.width() - cw * s) / 2, (self.height() - ch * s) / 2)
        p.scale(s, s)
        k = self.pose()
        p.setPen(Qt.NoPen)
        p.setBrush(_alpha(T.COLORS["amethyst"], 24))
        p.drawEllipse(QPointF(70, 142), 40, 5.5)
        p.save()
        p.translate(QPointF(10, 18 + k["float"]))
        p.translate(60, 110)
        p.rotate(k["tilt"])
        p.translate(-60, -110)
        self._face(p, k)
        p.restore()
        p.end()
