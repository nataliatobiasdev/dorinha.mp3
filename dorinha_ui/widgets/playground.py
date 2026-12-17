"""Animações fofas: a Dorinha brincando com um novelo e a cena que acompanha a transcrição."""
from __future__ import annotations

import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..theme import asset, qcolor, reduced_motion
from .surfaces import GlassCard


# ── Dorinha brincando ───────────────────────────────────────────────────────────
class PlayfulDorinha(QWidget):
    """A gatinha balança a cabeça e o rabo e dá patadas num novelo que quica; corações sobem.

    Desenhada com QPainter sobre a cabeça em SVG. Sem animação quando o Windows pede menos movimento.
    """

    def __init__(self, size: int = 170, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, int(size * 0.86))
        self.setAccessibleName("Dorinha brincando com um novelo")
        self._head = QSvgRenderer(asset("mascot", "dorinha-happy.svg"), self)
        self._t = 0.0
        self._hearts: list[list[float]] = []   # x, y, idade, tamanho
        self._rng = random.Random(7)
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self.animated = not reduced_motion()
        if not self.animated:
            self._t = 0.6   # pose parada simpática

    def showEvent(self, e):
        if self.animated:
            self._timer.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def _tick(self):
        self._t += 0.033
        if self._rng.random() < 0.025 and len(self._hearts) < 5:
            self._hearts.append([0.55 + self._rng.uniform(-0.12, 0.12), 0.18, 0.0, self._rng.uniform(0.7, 1.1)])
        for h in self._hearts:
            h[1] -= 0.006
            h[2] += 0.033
        self._hearts = [h for h in self._hearts if h[2] < 1.8]
        self.update()

    def _heart(self, p: QPainter, c: QPointF, s: float, color: QColor):
        path = QPainterPath()
        path.moveTo(c.x(), c.y() + 3 * s)
        path.cubicTo(c.x() - 7 * s, c.y() - 2 * s, c.x() - 3 * s, c.y() - 7 * s, c.x(), c.y() - 3 * s)
        path.cubicTo(c.x() + 3 * s, c.y() - 7 * s, c.x() + 7 * s, c.y() - 2 * s, c.x(), c.y() + 3 * s)
        p.fillPath(path, color)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        k = w / 170.0
        p.scale(k, k)
        t = self._t
        ink = qcolor("ink")
        pen = QPen(ink, 3.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

        # sombra no chão
        p.setPen(Qt.NoPen)
        p.setBrush(qcolor("lavender", 70))
        p.drawEllipse(QRectF(32, 132, 122, 12))

        # rabo (balança)
        swing = math.sin(t * 2.4) * 10
        tail = QPainterPath(QPointF(138, 120))
        tail.cubicTo(QPointF(162, 116), QPointF(166 + swing * 0.3, 92), QPointF(152 + swing, 78))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(ink, 13, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(tail)
        p.setPen(QPen(qcolor("white"), 7.5, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(tail)

        # corpo
        p.setPen(pen)
        p.setBrush(qcolor("white"))
        p.drawEllipse(QRectF(56, 88, 88, 50))

        # novelo: rola e quica na frente da gatinha
        roll = math.sin(t * 1.6)
        bx = 34 + 14 * roll
        by = 124 - abs(math.sin(t * 3.2)) * 12
        r = 13
        # fio solto
        thread = QPainterPath(QPointF(bx + 4, by + r - 2))
        thread.cubicTo(QPointF(bx + 30, by + 22), QPointF(70, 150), QPointF(112, 141))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(qcolor("paw"), 2, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(thread)
        p.setPen(QPen(qcolor("raspberry"), 2.2))
        p.setBrush(qcolor("paw"))
        p.drawEllipse(QPointF(bx, by), r, r)
        p.save()
        p.translate(bx, by)
        p.rotate(roll * 140)
        p.setPen(QPen(qcolor("paw_soft"), 1.8, Qt.SolidLine, Qt.RoundCap))
        for off in (-6, 0, 6):
            arc = QPainterPath(QPointF(-r + 3, off))
            arc.quadTo(QPointF(0, off - 7), QPointF(r - 3, off))
            p.drawPath(arc)
        p.restore()

        # patinha que bate no novelo
        reach = max(0.0, math.sin(t * 3.2 + 0.4))
        px, py = 62 - 12 * reach + 6 * roll, 120 - 10 * reach
        p.setPen(pen)
        p.setBrush(qcolor("white"))
        p.drawEllipse(QPointF(px, py), 9.5, 8)
        p.setPen(Qt.NoPen)
        p.setBrush(qcolor("paw_soft"))
        for dx, dy, rr in ((-4, -3, 2), (0, -4.5, 2), (4, -3, 2), (0, 1.5, 3)):
            p.drawEllipse(QPointF(px + dx, py + dy), rr, rr)
        # outra patinha apoiada
        p.setPen(pen)
        p.setBrush(qcolor("white"))
        p.drawEllipse(QPointF(98, 134), 10, 7)

        # cabeça (inclina acompanhando o novelo)
        p.save()
        p.translate(96, 96)
        p.rotate(-6 + 5 * roll)
        self._head.render(p, QRectF(-50, -88, 100, 100))
        p.restore()

        # corações
        for x, y, age, size in self._hearts:
            alpha = int(230 * max(0.0, 1 - age / 1.8))
            self._heart(p, QPointF(x * 170, y * 170 + 30 - age * 18), 1.3 * size, qcolor("paw", alpha))
        if not self.animated:
            self._heart(p, QPointF(120, 22), 1.4, qcolor("paw", 220))
            self._heart(p, QPointF(136, 8), 1.0, qcolor("sky", 200))


# Frases que vão trocando enquanto a transcrição roda.
MESSAGES = [
    "A Dorinha está de orelhas em pé, ouvindo cada palavra.",
    "Desenrolando o novelo da fala, fio por fio.",
    "Pontuando as frases com a pontinha da patinha.",
    "Caçando palavras escondidas no meio do ruído.",
    "Arrumando os parágrafos como quem ajeita almofadas.",
    "Ronronando de concentração…",
    "Pode pegar um café: a Dorinha cuida daqui.",
    "Cada miado vira vírgula, cada pausa vira ponto.",
]


class _Floaters(QWidget):
    """Notas musicais que saem da Dorinha, viram corações e somem; borboletas e brilhos."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(120)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._t = 0.0
        self._rng = random.Random(11)
        self._items: list[dict] = []
        self._sparkles = [(self._rng.random(), self._rng.uniform(0.1, 0.9), self._rng.uniform(0, 6.28)) for _ in range(9)]
        self.animated = not reduced_motion()
        if not self.animated:   # cena parada com alguns elementos
            for i in range(6):
                self._items.append({"x": 0.12 + i * 0.15, "y": 0.35 + 0.25 * (i % 2), "age": 0.4 + 0.1 * i,
                                    "speed": 0.0, "kind": "note" if i % 2 == 0 else "heart", "hue": i % 3})

    def step(self, dt: float):
        self._t += dt
        if self._rng.random() < 0.06:
            self._items.append({"x": 0.0, "y": self._rng.uniform(0.35, 0.8), "age": 0.0,
                                "speed": self._rng.uniform(0.07, 0.12), "kind": "note", "hue": self._rng.randrange(3),
                                "wob": self._rng.uniform(0, 6.28)})
        for it in self._items:
            it["age"] += dt
            it["x"] += it["speed"] * dt
            it["y"] -= 0.02 * dt
            if it["kind"] == "note" and it["x"] > 0.55:
                it["kind"] = "heart"   # a fala vira palavra querida
        self._items = [it for it in self._items if it["x"] < 1.05 and it["age"] < 14]
        self.update()

    def _note(self, p: QPainter, c: QPointF, color: QColor, s: float = 1.0):
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.save()
        p.translate(c)
        p.rotate(-18)
        p.drawEllipse(QRectF(-5 * s, -3.5 * s, 10 * s, 7 * s))
        p.restore()
        p.setPen(QPen(color, 2 * s, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(c.x() + 4 * s, c.y() - 1 * s), QPointF(c.x() + 4 * s, c.y() - 16 * s))
        flag = QPainterPath(QPointF(c.x() + 4 * s, c.y() - 16 * s))
        flag.quadTo(QPointF(c.x() + 11 * s, c.y() - 12 * s), QPointF(c.x() + 9 * s, c.y() - 6 * s))
        p.setBrush(Qt.NoBrush)
        p.drawPath(flag)

    def _heart(self, p: QPainter, c: QPointF, s: float, color: QColor):
        path = QPainterPath()
        path.moveTo(c.x(), c.y() + 4 * s)
        path.cubicTo(c.x() - 8 * s, c.y() - 2 * s, c.x() - 4 * s, c.y() - 8 * s, c.x(), c.y() - 4 * s)
        path.cubicTo(c.x() + 4 * s, c.y() - 8 * s, c.x() + 8 * s, c.y() - 2 * s, c.x(), c.y() + 4 * s)
        p.fillPath(path, color)

    def _sparkle(self, p: QPainter, c: QPointF, r: float, color: QColor):
        path = QPainterPath(QPointF(c.x(), c.y() - r))
        for a, b in ((QPointF(c.x() + r * 0.25, c.y() - r * 0.25), QPointF(c.x() + r, c.y())),
                     (QPointF(c.x() + r * 0.25, c.y() + r * 0.25), QPointF(c.x(), c.y() + r)),
                     (QPointF(c.x() - r * 0.25, c.y() + r * 0.25), QPointF(c.x() - r, c.y())),
                     (QPointF(c.x() - r * 0.25, c.y() - r * 0.25), QPointF(c.x(), c.y() - r))):
            path.lineTo(a)
            path.lineTo(b)
        p.fillPath(path, color)

    def _butterfly(self, p: QPainter, c: QPointF, flap: float, color: str):
        p.save()
        p.translate(c)
        open_ = 0.35 + 0.65 * abs(math.sin(flap))
        p.setPen(Qt.NoPen)
        for side in (-1, 1):
            p.setBrush(qcolor(color, 210))
            p.drawEllipse(QRectF(side * 1 - (9 * open_ if side < 0 else 0), -9, 9 * open_, 9))
            p.setBrush(qcolor(color, 150))
            p.drawEllipse(QRectF(side * 1 - (7 * open_ if side < 0 else 0), -1, 7 * open_, 7))
        p.setPen(QPen(qcolor("ink"), 1.8, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(0, -8), QPointF(0, 6))
        p.restore()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        t = self._t
        colors = ("amethyst", "paw", "sky")
        for x, y, ph in self._sparkles:
            a = 0.5 + 0.5 * math.sin(t * 2.2 + ph) if self.animated else 0.7
            self._sparkle(p, QPointF(x * w, y * h), 3 + 3 * a, qcolor("lavender", int(60 + 150 * a)))
        for it in self._items:
            fade = min(1.0, it["age"] * 2) * max(0.0, min(1.0, (1.05 - it["x"]) * 4))
            wob = math.sin(t * 3 + it.get("wob", 0)) * 6 if self.animated else 0
            c = QPointF(it["x"] * w, it["y"] * h + wob)
            color = qcolor(colors[it["hue"]], int(230 * fade))
            if it["kind"] == "note":
                self._note(p, c, color)
            else:
                self._heart(p, c, 1.2, qcolor("paw", int(230 * fade)))
        # duas borboletas passeando
        for i, color in enumerate(("sky", "paw_soft")):
            ph = t * (0.18 + 0.05 * i) + i * 2.1
            bx = w * (0.55 + 0.38 * math.sin(ph))
            by = h * (0.32 + 0.18 * math.sin(ph * 2.3 + i))
            self._butterfly(p, QPointF(bx, by), t * 9 + i, color)


class Playground(GlassCard):
    """Cartão animado da tela de progresso: Dorinha com o novelo, notas que viram corações e frases fofas."""

    def __init__(self, parent=None):
        super().__init__(parent, radius=20, shadow=False)
        self.setAccessibleName("Dorinha brincando enquanto transcreve")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 10, 20, 12)
        lay.setSpacing(4)
        row = QHBoxLayout()
        row.setSpacing(0)
        self.dorinha = PlayfulDorinha(140)
        self.floaters = _Floaters()
        row.addWidget(self.dorinha, 0, Qt.AlignBottom)
        row.addWidget(self.floaters, 1)
        lay.addLayout(row)
        self.message = QLabel(MESSAGES[0])
        self.message.setProperty("role", "hint")
        self.message.setAlignment(Qt.AlignCenter)
        self.message.setStyleSheet("font-size: 14px; font-style: italic;")
        lay.addWidget(self.message)
        self._index = 0
        self._frame = QTimer(self)
        self._frame.setInterval(33)
        self._frame.timeout.connect(lambda: self.floaters.step(0.033))
        self._words = QTimer(self)
        self._words.setInterval(7000)
        self._words.timeout.connect(self.next_message)

    def next_message(self):
        self._index = (self._index + 1) % len(MESSAGES)
        self.message.setText(MESSAGES[self._index])

    def start(self):
        self._index = 0
        self.message.setText(MESSAGES[0])
        self._words.start()
        if self.floaters.animated:
            self._frame.start()

    def stop(self):
        self._frame.stop()
        self._words.stop()

    def hideEvent(self, e):
        self.stop()
        super().hideEvent(e)
