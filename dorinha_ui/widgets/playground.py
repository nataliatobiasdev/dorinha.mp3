"""A Dorinha brincando com o novelo (tela de progresso e resumo da missão).

Inspirada nas animações clássicas de "gato brincando com novelo": a gatinha deitada de barriga para
cima numa almofada redonda, segurando o novelo com as quatro patinhas. Uma ilustração só, no traço
da mascote (pelagem branca, contorno tinta, bochechas rosadas, ondinhas de som azuis), com movimento
pequeno e contínuo: o novelo rola e balança, as patinhas acompanham, o rabo abana, a barriga respira
e uma orelha mexe de vez em quando. Sem textos nem enfeites voando.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QWidget

from .. import tokens as T
from ..theme import qcolor, reduced_motion
from .surfaces import GlassCard

# Tela de desenho lógica; o widget escala para o tamanho dele mantendo a proporção.
CANVAS_W, CANVAS_H = 220.0, 150.0
LINE = 2.6
SOUND = "#6EB8FF"           # ondinhas de som da mascote
CUSHION = "#E6DDFF"
CUSHION_RING = "#D3C6FF"
CUSHION_TOP = "#F3EEFF"
BELLY = "#FFF0F6"
YARN_DARK = "#E0558C"


def _alpha(color: str, a: int) -> QColor:
    c = QColor(color)
    c.setAlpha(a)
    return c


class PlayfulDorinha(QWidget):
    """A cena animada. size é a largura em pixels; a altura segue a proporção da cena."""

    def __init__(self, size: int = 220, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, round(size * CANVAS_H / CANVAS_W))
        self.setAccessibleName("Dorinha brincando com um novelo de lã")
        self._t = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self.animated = not reduced_motion()
        if not self.animated:
            self._t = 0.9   # pose parada simpática

    # ── Ciclo ──────────────────────────────────────────────────────────────
    def showEvent(self, e):
        if self.animated:
            self._timer.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def running(self) -> bool:
        return self._timer.isActive()

    def _tick(self):
        self._t += 0.033
        self.update()

    # ── Pose no instante t (separada do desenho para poder ser testada) ───
    def pose(self, t: float | None = None) -> dict:
        t = self._t if t is None else t
        roll = math.sin(t * 2.1)                     # vai e volta do novelo
        ball = QPointF(90 + 3 * roll, 54 + 2.4 * math.sin(t * 4.2 + 0.6))
        twitch = 0.0
        phase = t % 4.6                               # a orelha mexe rapidinho a cada ~4,6 s
        if phase < 0.28:
            twitch = math.sin(phase / 0.28 * math.pi)
        return {
            "ball": ball,
            "spin": 38 * roll,                        # graus: o novelo gira enquanto rola
            "breath": 1 + 0.03 * math.sin(t * 1.9),
            "tail": math.sin(t * 1.5),
            "knead": (math.sin(t * 4.2), math.sin(t * 4.2 + math.pi)),
            "head": -12 + 3 * math.sin(t * 2.1 - 0.5),
            "ear": twitch,
        }

    # ── Desenho ────────────────────────────────────────────────────────────
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = min(self.width() / CANVAS_W, self.height() / CANVAS_H)
        p.translate((self.width() - CANVAS_W * s) / 2, (self.height() - CANVAS_H * s) / 2)
        p.scale(s, s)
        k = self.pose()
        self._cushion(p)
        self._tail(p, k["tail"])
        legs = self._legs(k)
        for start, end in legs[:2]:            # patas de trás atrás do novelo
            self._limb(p, start, end, 13)
        self._body(p, k["breath"])
        self._ball(p, k["ball"], k["spin"])
        self._thread(p, k["ball"])
        for start, end in legs[2:]:            # patas da frente abraçando o novelo
            self._limb(p, start, end, 13)
        for _, end in legs:
            self._paw(p, end)
        self._head(p, QPointF(166, 84), k["head"], k["ear"])
        p.end()

    def _outline(self, width: float = LINE) -> QPen:
        return QPen(qcolor("ink"), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

    def _cushion(self, p: QPainter):
        p.setPen(Qt.NoPen)
        p.setBrush(_alpha(T.COLORS["amethyst"], 26))
        p.drawEllipse(QPointF(110, 136), 96, 10)
        p.setBrush(QColor(CUSHION))
        p.setPen(QPen(QColor(CUSHION_RING), 2))
        p.drawEllipse(QPointF(110, 124), 92, 18)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(CUSHION_TOP))
        p.drawEllipse(QPointF(110, 120), 74, 11)
        p.setPen(QPen(QColor(CUSHION_RING), 1.4, Qt.DashLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(110, 124), 84, 14.5)

    def _limb(self, p: QPainter, a: QPointF, b: QPointF, width: float, curve: float = 0.0):
        path = QPainterPath(a)
        mid = (a + b) / 2 + QPointF(curve, 0)
        path.quadTo(mid, b)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(qcolor("ink"), width + 2 * LINE, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
        p.setPen(QPen(qcolor("white"), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)

    def _tail(self, p: QPainter, swing: float):
        base = QPointF(52, 106)
        tip = QPointF(14 + 4 * swing, 74 - 6 * swing)
        path = QPainterPath(base)
        path.cubicTo(QPointF(30, 118), QPointF(6 - 6 * swing, 102), tip)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(qcolor("ink"), 9 + 2 * LINE, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
        p.setPen(QPen(qcolor("white"), 9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)

    def _legs(self, k: dict) -> list[tuple[QPointF, QPointF]]:
        b = k["ball"]
        k1, k2 = k["knead"]
        return [  # (quadril/ombro, patinha no novelo)
            (QPointF(58, 92), b + QPointF(-24 + 1.2 * k1, 2 + 1.5 * k1)),     # pata de trás, de cima
            (QPointF(68, 96), b + QPointF(-16 + 1.2 * k2, 17 + 1.0 * k2)),    # pata de trás, de baixo
            (QPointF(122, 88), b + QPointF(19 + 1.2 * k2, 13 - 1.0 * k2)),    # pata da frente, de baixo
            (QPointF(128, 82), b + QPointF(23 + 1.0 * k1, -3 + 1.5 * k1)),    # pata da frente, de cima
        ]

    def _body(self, p: QPainter, breath: float):
        ry = 23 * breath
        p.setPen(self._outline())
        p.setBrush(qcolor("white"))
        p.drawEllipse(QPointF(102, 102 - (ry - 23)), 58, ry + 3)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(BELLY))
        p.drawEllipse(QPointF(100, 96 - (ry - 23)), 34, 11 * breath)

    def _thread(self, p: QPainter, ball: QPointF):
        start = ball + QPointF(-6, 22)      # o fio escorrega pela barriga até a almofada
        path = QPainterPath(start)
        path.cubicTo(start + QPointF(-4, 16), QPointF(70, 100), QPointF(62, 112))
        path.cubicTo(QPointF(56, 122), QPointF(72, 130), QPointF(86, 128))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(qcolor("raspberry"), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)

    def _ball(self, p: QPainter, c: QPointF, spin: float):
        r = 23.0
        p.setPen(QPen(qcolor("raspberry"), LINE))
        p.setBrush(qcolor("paw"))
        p.drawEllipse(c, r, r)
        p.save()
        clip = QPainterPath()
        clip.addEllipse(c, r - 1.2, r - 1.2)
        p.setClipPath(clip)
        p.translate(c)
        p.rotate(spin)
        p.setPen(QPen(QColor(YARN_DARK), 1.8, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        for off in (-12, -4, 4, 12):          # voltas da lã
            p.drawArc(QRectF(-r * 1.6 + off, -r * 1.3, r * 2.2, r * 2.6), -60 * 16, 120 * 16)
        p.rotate(70)
        for off in (-8, 2):
            p.drawArc(QRectF(-r * 1.5 + off, -r * 1.2, r * 2.0, r * 2.4), -55 * 16, 110 * 16)
        p.restore()
        p.setPen(Qt.NoPen)
        p.setBrush(_alpha("#FFFFFF", 120))
        p.drawEllipse(c + QPointF(-7, -8), 5, 3.2)

    def _paw(self, p: QPainter, c: QPointF):
        # só o feijãozinho rosa na ponta da pata (a ponta redonda já é desenhada pelo traço)
        p.setPen(Qt.NoPen)
        p.setBrush(qcolor("paw_soft"))
        p.drawEllipse(c, 2.6, 2.3)

    def _head(self, p: QPainter, c: QPointF, angle: float, ear: float):
        p.save()
        p.translate(c)
        p.rotate(angle)
        # ondinhas de som (assinatura da Dorinha), do lado livre do rosto
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(SOUND), 2.4, Qt.SolidLine, Qt.RoundCap))
        for dx, h in ((35, 8), (41, 12)):
            arc = QPainterPath(QPointF(dx, 3 - h))
            arc.quadTo(QPointF(dx + 4, 3), QPointF(dx, 3 + h))
            p.drawPath(arc)
        # orelhas
        for side in (-1, 1):
            p.save()
            if side == 1 and ear:
                p.translate(16, -16)      # gira em torno da base da orelha
                p.rotate(16 * ear)
                p.translate(-16, 16)
            outer = QPainterPath(QPointF(side * 27, -8))
            outer.lineTo(QPointF(side * 23, -37))
            outer.lineTo(QPointF(side * 5, -23))
            outer.closeSubpath()
            p.setPen(self._outline())
            p.setBrush(qcolor("white"))
            p.drawPath(outer)
            inner = QPainterPath(QPointF(side * 22.5, -14))
            inner.lineTo(QPointF(side * 21, -30))
            inner.lineTo(QPointF(side * 11, -22))
            inner.closeSubpath()
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor("paw_soft"))
            p.drawPath(inner)
            p.restore()
        # rosto
        p.setPen(self._outline())
        p.setBrush(qcolor("white"))
        p.drawEllipse(QPointF(0, 0), 30, 25)
        p.setPen(Qt.NoPen)
        p.setBrush(qcolor("paw_soft"))
        p.drawEllipse(QPointF(-19, 8), 5.5, 3.2)
        p.drawEllipse(QPointF(19, 8), 5.5, 3.2)
        # olhinhos felizes
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(qcolor("eye_green_dark"), 2.8, Qt.SolidLine, Qt.RoundCap))
        for side in (-1, 1):
            eye = QPainterPath(QPointF(side * 17, 1))
            eye.quadTo(QPointF(side * 11, -7), QPointF(side * 5, 1))
            p.drawPath(eye)
        # nariz e boquinha
        nose = QPainterPath(QPointF(-2.6, 5))
        nose.lineTo(QPointF(2.6, 5))
        nose.lineTo(QPointF(0, 7.8))
        nose.closeSubpath()
        p.setPen(QPen(qcolor("paw"), 1.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(qcolor("paw"))
        p.drawPath(nose)
        mouth = QPainterPath(QPointF(-5.5, 9))
        mouth.quadTo(QPointF(-2.8, 13), QPointF(0, 9.6))
        mouth.quadTo(QPointF(2.8, 13), QPointF(5.5, 9))
        p.setPen(self._outline(1.8))
        p.setBrush(Qt.NoBrush)
        p.drawPath(mouth)
        p.restore()


class Playground(GlassCard):
    """Cartão da tela de progresso com a Dorinha brincando, centralizada. Sem texto."""

    def __init__(self, parent=None):
        super().__init__(parent, radius=20, shadow=False)
        self.setAccessibleName("Dorinha brincando enquanto transcreve")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 10)
        self.dorinha = PlayfulDorinha(250)
        lay.addStretch(1)
        lay.addWidget(self.dorinha, 0, Qt.AlignCenter)
        lay.addStretch(1)

    def start(self):
        if self.dorinha.animated and self.isVisible():
            self.dorinha._timer.start()

    def stop(self):
        self.dorinha._timer.stop()

    def hideEvent(self, e):
        self.stop()
        super().hideEvent(e)
