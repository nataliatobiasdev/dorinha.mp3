"""Status line, chips and the progress view driven by progress_tracker events."""
from __future__ import annotations

import time

from PySide6.QtCore import QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

from .. import tokens as T
from ..demand import friendly_duration
from ..theme import qcolor, set_prop
from .buttons import danger_button
from .playground import Playground

STATUS_KINDS = {  # kind → (dot token, text token)
    "idle": ("lavender", "ink_2"),
    "ready": ("success", "ink_2"),
    "warn": ("danger", "danger_fg"),
    "done": ("success", "success_fg"),
    "error": ("danger", "danger_fg"),
}


class _Dot(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        s = T.SIZE["status_dot"]
        self.setFixedSize(s, s)
        self.color = qcolor("lavender")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(self.color)
        p.drawEllipse(self.rect())


class StatusLabel(QWidget):
    """Colored dot + one short sentence that says what to do next."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self._dot = _Dot()
        self.text = QLabel()
        self.text.setWordWrap(True)
        lay.addWidget(self._dot, 0, Qt.AlignVCenter)
        lay.addWidget(self.text, 1)
        self.kind = "idle"

    def set(self, kind: str, text: str, tooltip: str = ""):
        self.kind = kind
        dot, fg = STATUS_KINDS[kind]
        self._dot.color = qcolor(dot)
        self._dot.update()
        self.text.setText(text)
        self.text.setToolTip(tooltip)
        self.text.setStyleSheet(f"font-size: 14px; font-weight: 700; color: {T.COLORS[fg]};")


def chip(text: str, kind: str = "neutral") -> QLabel:
    c = QLabel(text)
    c.setProperty("chip", kind)
    return c


# tracker status → (badge text or None for number, badge style, chip)
_STEP_LOOK = {
    "pendente": (None, "pending", None),
    "em_andamento": (None, "active", ("Em curso", "info")),
    "concluido": ("", "done", None),   # ✓ desenhado: as fontes do app não têm o glifo
    "pulado": ("–", "skipped", ("Pulada", "neutral")),
    "falhou": ("!", "error", ("Falhou", "danger")),
}


def _badge_css(style: str) -> str:
    c = T.COLORS
    base = "border-radius:13px; font-family:Fredoka; font-weight:600; font-size:13px;"
    return base + {
        "pending": f"background:{c['white']}; border:2px solid {c['track_off']}; color:{c['muted']};",
        "active": f"background:{c['amethyst']}; color:{c['white']};",
        "done": f"background:{c['success']}; color:{c['white']};",
        "skipped": f"background:{c['neutral_bg']}; border:2px dashed {c['lavender']}; color:{c['muted']};",
        "error": f"background:{c['danger_bg']}; border:2px solid {c['danger']}; color:{c['danger_fg']};",
    }[style]


def _tick_pixmap(size: int = 14, color: str = "white", ratio: float = 2.0) -> QPixmap:
    pm = QPixmap(int(size * ratio), int(size * ratio))
    pm.setDevicePixelRatio(ratio)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    k = size / 14
    p.setPen(QPen(qcolor(color), 2.2 * k, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    path = QPainterPath(QPointF(3 * k, 7.5 * k))
    path.lineTo(QPointF(5.8 * k, 10.2 * k))
    path.lineTo(QPointF(11 * k, 4 * k))
    p.drawPath(path)
    p.end()
    return pm


class _Step(QWidget):
    def __init__(self, index: int, title: str, parent=None):
        super().__init__(parent)
        self.index = index
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 4)
        lay.setSpacing(10)
        self.badge = QLabel()
        self.badge.setFixedSize(26, 26)
        self.badge.setAlignment(Qt.AlignCenter)
        self.title = QLabel(title)
        self.chip = chip("")
        lay.addWidget(self.badge)
        lay.addWidget(self.title, 1)
        lay.addWidget(self.chip)
        self.set_state("pendente")

    def set_state(self, state: str):
        if getattr(self, "_state", None) == state:
            return
        self._state = state
        text, style, tag = _STEP_LOOK.get(state, _STEP_LOOK["pendente"])
        if state == "concluido":
            self.badge.setPixmap(_tick_pixmap())
        else:
            self.badge.setPixmap(QPixmap())
            self.badge.setText(text or str(self.index))
        self.badge.setStyleSheet(_badge_css(style))
        muted = state in ("pendente", "pulado")
        self.title.setStyleSheet(f"font-weight: {700 if state == 'em_andamento' else 600}; color: {T.COLORS['muted'] if muted else T.COLORS['ink']};")
        if tag:
            self.chip.setText(tag[0])
            set_prop(self.chip, "chip", tag[1])
            self.chip.show()
        else:
            self.chip.hide()


class ProgressView(QWidget):
    """Shown while a job runs. Feed it progress_tracker events with apply_event(event).

    steps: list of (stage, label) — pass progress_tracker.STEPS.
    """

    cancel_requested = Signal()

    def __init__(self, steps, parent=None, cancellable: bool = False):
        super().__init__(parent)
        self._order = [s for s, _ in steps]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(T.SPACE["l"])
        self.playground = Playground()
        lay.addWidget(self.playground, 3)

        top = QHBoxLayout()
        top.setSpacing(20)
        head = QVBoxLayout()
        head.setSpacing(4)
        self.kicker = QLabel("")
        self.kicker.setProperty("role", "caption")
        self.title = QLabel("Preparando…")
        self.title.setProperty("role", "h2")
        self.title.setTextFormat(Qt.PlainText)
        self.title.setWordWrap(True)
        self.file = QLabel("")
        self.file.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.file.setTextFormat(Qt.PlainText)
        self.file.setProperty("role", "hint")
        head.addStretch(1)
        for w in (self.kicker, self.title, self.file):
            head.addWidget(w)
        head.addStretch(1)
        top.addLayout(head, 1)
        lay.addLayout(top)

        bar_row = QVBoxLayout()
        bar_row.setSpacing(8)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setAccessibleName("Progresso total")
        bar_row.addWidget(self.bar)
        nums = QHBoxLayout()
        self.percent = QLabel("0%")
        self.percent.setStyleSheet(f"font-family: Fredoka; font-size: 20px; font-weight: 600; color: {T.COLORS['amethyst']};")
        self.clock = QLabel("")
        self.clock.setStyleSheet(f"font-size: 14px; color: {T.COLORS['ink_2']};")
        nums.addWidget(self.percent)
        nums.addStretch(1)
        nums.addWidget(self.clock)
        bar_row.addLayout(nums)
        lay.addLayout(bar_row)

        grid = QGridLayout()
        grid.setHorizontalSpacing(28)
        grid.setVerticalSpacing(6)
        self.rows = {}
        half = (len(steps) + 1) // 2
        for i, (stage, label) in enumerate(steps):
            row = _Step(i + 1, label)
            self.rows[stage] = row
            grid.addWidget(row, i % half, i // half)
        lay.addLayout(grid, 2)
        lay.addStretch(1)
        self.cancel = danger_button("Cancelar")
        self.cancel.clicked.connect(self.cancel_requested)
        self.cancel.setVisible(cancellable)
        lay.addWidget(self.cancel, 0, Qt.AlignLeft)

        self._started = None
        self._last = None
        self._last_at = None
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)

    def start(self, file_name: str, model: str, review: bool):
        self.title.setStyleSheet("")
        self.file.setToolTip(f"{file_name} · Whisper {model}")
        self._fit_file()
        self.kicker.setText(f"ETAPA 1 DE {len(self._order)}")
        self.title.setText("Preparando o áudio…")
        self.bar.setValue(0)
        self.percent.setText("0%")
        self.clock.setText("")
        self.playground.start()
        for stage, row in self.rows.items():
            row.set_state("pulado" if stage == "review" and not review else "pendente")
        self._started = time.monotonic()
        self._last = None
        self._timer.start()

    def _fit_file(self):
        self.file.setText(self.file.fontMetrics().elidedText(self.file.toolTip(), Qt.ElideMiddle, self.file.width()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_file()

    def stop(self):
        self._timer.stop()
        self.playground.stop()

    def apply_event(self, e: dict):
        """Event dict from progress_tracker.ProgressTracker."""
        self._last, self._last_at = e, time.monotonic()
        self.kicker.setText(f"ETAPA {e['step_index']} DE {e['total_steps']} · {e['stage_label'].upper()}")
        self.title.setText(e["detail_message"])
        pct = float(e.get("percent") or 0)
        self.bar.setValue(int(pct * 10))
        self.percent.setText(f"{pct:.0f}%")
        for stage, state in (e.get("step_statuses") or {}).items():
            if stage in self.rows:
                self.rows[stage].set_state(state)
        if e.get("status") == "falhou":
            self.title.setStyleSheet(f"color: {T.COLORS['danger_fg']};")
        else:
            self.title.setStyleSheet("")
        self._tick()

    def _tick(self):
        if self._started is None:
            return
        self.clock.setText(f"Decorrido: {friendly_duration(time.monotonic() - self._started)}")
