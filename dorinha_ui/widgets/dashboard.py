"""Painel da demanda: resumo, gráficos e expressão da Dorinha conforme o resultado."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtCore import QPoint, QRect
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QLayout, QSizePolicy, QToolTip, QVBoxLayout, QWidget

from .. import metrics as M
from .. import tokens as T
from ..theme import font, qcolor
from .feedback import chip
from .thinking import ResultDorinha
from .surfaces import GlassCard

INK, MUTED = T.COLORS["ink"], T.COLORS["muted"]
SERIES = "amethyst"      # cor única das séries (AA sobre o vidro)
ALERT = "raspberry"      # destaque com rótulo: minutos para conferir


def _label(text: str, role: str = "hint", wrap: bool = True) -> QLabel:
    lab = QLabel(text)
    lab.setProperty("role", role)
    lab.setWordWrap(wrap)
    return lab


def _card(title: str | None = None, subtitle: str | None = None):
    card = GlassCard(radius=T.RADIUS["inner"], shadow=False)
    lay = QVBoxLayout(card)
    lay.setContentsMargins(20, 16, 20, 18)
    lay.setSpacing(8)
    if title:
        t = QLabel(title)
        t.setFont(font("button_s"))
        t.setStyleSheet(f"color: {INK};")
        lay.addWidget(t)
    if subtitle:
        lay.addWidget(_label(subtitle))
    return card, lay


class FlowLayout(QLayout):
    """Itens lado a lado que quebram linha quando falta espaço (etiquetas do painel)."""

    def __init__(self, parent=None, spacing: int = 6):
        super().__init__(parent)
        self._items = []
        self._gap = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientations(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._place(QRect(0, 0, width, 0), dry=True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._place(rect, dry=False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        w = max((it.minimumSize().width() for it in self._items), default=0)
        h = max((it.sizeHint().height() for it in self._items), default=0)
        return QSize(w, h)

    def _place(self, rect, dry):
        x, y, line = rect.x(), rect.y(), 0
        for it in self._items:
            hint = it.sizeHint()
            if x + hint.width() > rect.right() + 1 and line > 0:
                x, y, line = rect.x(), y + line + self._gap, 0
            if not dry:
                it.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._gap
            line = max(line, hint.height())
        return y + line - rect.y()


class ResponsiveRow(QWidget):
    """Cartões numa grade cujo número de colunas depende da largura disponível."""

    def __init__(self, widgets, wide_cols: int, min_card: int, parent=None):
        super().__init__(parent)
        self.cards, self.wide_cols, self.min_card = list(widgets), wide_cols, min_card
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(12)
        self.cols = 0
        self._arrange(wide_cols)

    def _arrange(self, cols):
        if cols == self.cols:
            return
        self.cols = cols
        for w in self.cards:
            self.grid.removeWidget(w)
        for c in range(4):
            self.grid.setColumnStretch(c, 0)
        for i, w in enumerate(self.cards):
            self.grid.addWidget(w, i // cols, i % cols)
        for c in range(cols):
            self.grid.setColumnStretch(c, 1)

    def resizeEvent(self, e):
        width = e.size().width()
        cols = self.wide_cols
        while cols > 1 and (width - 12 * (cols - 1)) / cols < self.min_card:
            cols = cols // 2 if cols % 2 == 0 and cols > 2 else cols - 1
        self._arrange(cols)
        super().resizeEvent(e)

    def minimumSizeHint(self):
        return QSize(self.min_card, super().minimumSizeHint().height())


def _flow(widgets) -> QWidget:
    box = QWidget()
    flow = FlowLayout(box)
    for w in widgets:
        flow.addWidget(w)
    box.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
    return box


def _check(p: QPainter, x: float, y: float, size: float = 16, bg: str = "success_bg", fg: str = "success_fg"):
    """Selo redondo com ✓ desenhado (as fontes do app não têm o glifo)."""
    p.setPen(Qt.NoPen)
    p.setBrush(qcolor(bg))
    p.drawEllipse(QRectF(x, y, size, size))
    k = size / 16
    p.setPen(QPen(qcolor(fg), 2 * k, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    tick = QPainterPath(QPointF(x + 4.5 * k, y + 8.5 * k))
    tick.lineTo(QPointF(x + 7.2 * k, y + 11 * k))
    tick.lineTo(QPointF(x + 11.8 * k, y + 5.5 * k))
    p.drawPath(tick)


class CheckChip(QWidget):
    """Pílula verde com ✓: uma conquista da demanda."""

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self.text = text
        self._font = font("caption")
        self._font.setPixelSize(12)
        w = QFontMetricsF(self._font).horizontalAdvance(text)
        self.setFixedSize(int(w + 36), 24)
        self.setAccessibleName(text + ", concluído")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(qcolor("success_bg"))
        p.drawRoundedRect(QRectF(self.rect()), 12, 12)
        _check(p, 5, 4, 16, "white", "success_fg")
        p.setFont(self._font)
        p.setPen(qcolor("success_fg"))
        p.drawText(QRectF(26, 0, self.width() - 30, self.height()), Qt.AlignVCenter | Qt.AlignLeft, self.text)


class CheckLine(QWidget):
    """Linha de texto com ✓ desenhado à esquerda."""

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(22, 0, 0, 0)
        lab = _label(text)
        lay.addWidget(lab)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        _check(p, 0, (self.height() - 16) / 2, 16)


def _big(text: str, px: int = 30) -> QLabel:
    lab = QLabel(text)
    lab.setStyleSheet(f"font-family: {T.FONT_DISPLAY}; font-size: {px}px; font-weight: 700; color: {INK};")
    return lab


# ── Peças de gráfico ───────────────────────────────────────────────────────────
class Ring(QWidget):
    """Anel de progresso com o número no centro."""

    def __init__(self, fraction: float | None, text: str, color: str = SERIES, size: int = 64, parent=None):
        super().__init__(parent)
        self.fraction, self.text, self.color = fraction, text, color
        self.setFixedSize(size, size)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(5, 5, -5, -5)
        p.setPen(QPen(qcolor("divider"), 7, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(rect, 0, 360 * 16)
        if self.fraction is not None:
            p.setPen(QPen(qcolor(self.color), 7, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(rect, 90 * 16, -int(360 * 16 * max(0.0, min(1.0, self.fraction))))
        f = font("button_s")
        f.setPixelSize(15 if len(self.text) <= 4 else 13)
        p.setFont(f)
        p.setPen(qcolor("ink"))
        p.drawText(self.rect(), Qt.AlignCenter, self.text)


class ConfidenceChart(QWidget):
    """Área da confiança do Whisper por minuto, com linha de referência e minutos baixos marcados."""

    PAD_L, PAD_R, PAD_T, PAD_B = 38, 12, 12, 24

    def __init__(self, timeline: list[tuple[float, float]], threshold: float, parent=None):
        super().__init__(parent)
        self.timeline, self.threshold = timeline, threshold
        self.hover: int | None = None
        self.setMinimumHeight(170)
        self.setMouseTracking(True)
        lows = [M.clock(s) for s, v in timeline if v < threshold]
        self.setAccessibleName("Gráfico da confiança do Whisper por minuto")
        self.setAccessibleDescription(f"Minutos abaixo de {round(threshold * 100)}%: " + (", ".join(lows) if lows else "nenhum"))

    def sizeHint(self):
        return QSize(600, 180)

    def _geo(self):
        r = QRectF(self.rect()).adjusted(self.PAD_L, self.PAD_T, -self.PAD_R, -self.PAD_B)
        n = len(self.timeline)
        def pt(i, v):
            x = r.left() + (r.width() * self.timeline[i][0] / self.timeline[-1][0] if n > 1 else r.width() / 2)
            return QPointF(x, r.bottom() - r.height() * v)
        return r, pt

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r, pt = self._geo()
        small = font("hint")
        small.setPixelSize(11)
        p.setFont(small)
        # grade e eixo y
        for v in (0, 0.5, 1):
            y = r.bottom() - r.height() * v
            p.setPen(QPen(qcolor("divider"), 1))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(qcolor("muted"))
            p.drawText(QRectF(0, y - 8, self.PAD_L - 6, 16), Qt.AlignRight | Qt.AlignVCenter, f"{int(v * 100)}%")
        if not self.timeline:
            return
        pts = [pt(i, v) for i, (_, v) in enumerate(self.timeline)]
        # Leave intervals without measurements blank. A contiguous run has its own area.
        line = QPainterPath()
        first = 0
        for i, point in enumerate(pts):
            if not i or self.timeline[i][0] - self.timeline[i-1][0] > M.BUCKET_SECONDS:
                first = i
                line.moveTo(point)
                area = QPainterPath(point)
            else:
                a = pts[i-1]
                mid = (a.x() + point.x()) / 2
                for path in (line, area):
                    path.cubicTo(QPointF(mid, a.y()), QPointF(mid, point.y()), point)
            if i == len(pts)-1 or self.timeline[i+1][0] - self.timeline[i][0] > M.BUCKET_SECONDS:
                if i == first:
                    p.setPen(Qt.NoPen)
                    p.setBrush(qcolor(SERIES))
                    p.drawEllipse(point, 3, 3)
                area.lineTo(QPointF(point.x(), r.bottom()))
                area.lineTo(QPointF(pts[first].x(), r.bottom()))
                area.closeSubpath()
                p.fillPath(area, qcolor(SERIES, 30))
        # linha de referência
        y = r.bottom() - r.height() * self.threshold
        p.setPen(QPen(qcolor("ink_2"), 1.5, Qt.CustomDashLine))
        pen = p.pen()
        pen.setDashPattern([4, 3])
        p.setPen(pen)
        p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
        p.setPen(qcolor("ink_2"))
        p.drawText(QRectF(r.left() + 6, y + 3, 200, 14), Qt.AlignLeft, f"conferir abaixo de {round(self.threshold * 100)}%")
        # série
        p.setPen(QPen(qcolor(SERIES), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(line)
        # minutos baixos: pontos com anel na cor da superfície
        for (start, v), q in zip(self.timeline, pts):
            if v < self.threshold:
                p.setPen(QPen(QColor(255, 255, 255, 235), 2))
                p.setBrush(qcolor(ALERT))
                p.drawEllipse(q, 4.5, 4.5)
        # eixo x: início, meio, fim
        p.setPen(qcolor("muted"))
        n = len(self.timeline)
        for i in sorted({0, n // 2, n - 1}):
            q = pts[i]
            if 0 < i < n-1 and min(q.x() - pts[0].x(), pts[-1].x() - q.x()) < 84:
                continue
            label = M.clock(self.timeline[i][0])
            align = Qt.AlignLeft if i == 0 else (Qt.AlignRight if i == n - 1 else Qt.AlignHCenter)
            box = QRectF(q.x() - (0 if i == 0 else (60 if i == n - 1 else 30)), r.bottom() + 6, 60, 14)
            p.drawText(box, align, label)
        # hover
        if self.hover is not None:
            q = pts[self.hover]
            p.setPen(QPen(qcolor("lavender"), 1))
            p.drawLine(QPointF(q.x(), r.top()), QPointF(q.x(), r.bottom()))
            p.setPen(QPen(QColor(255, 255, 255, 235), 2))
            p.setBrush(qcolor(SERIES))
            p.drawEllipse(q, 5, 5)

    def mouseMoveEvent(self, e):
        if not self.timeline:
            return
        r, pt = self._geo()
        n = len(self.timeline)
        i = min(range(n), key=lambda j: abs(e.position().x() - pt(j, 0).x()))
        if i != self.hover:
            self.hover = i
            start, v = self.timeline[i]
            note = " · conferir com o áudio" if v < self.threshold else ""
            QToolTip.showText(e.globalPosition().toPoint(),
                              f"{M.clock(start)}–{M.clock(start + M.BUCKET_SECONDS)}: {int(round(v * 100))}%{note}", self)
            self.update()

    def leaveEvent(self, e):
        self.hover = None
        QToolTip.hideText()
        self.update()
        super().leaveEvent(e)


class StageBars(QWidget):
    """Barras horizontais do tempo por etapa (cor única; o valor fica na ponta)."""

    ROW = 26

    def __init__(self, stages: list[tuple[str, str, float]], parent=None):
        super().__init__(parent)
        self.stages = [s for s in stages if s[2] >= 0.5] or stages
        self.setMinimumHeight(self.ROW * len(self.stages) + 4)
        total = sum(s[2] for s in self.stages) or 1
        self.setToolTip("\n".join(f"{label}: {M.friendly(sec)} ({sec / total:.0%})" for _, label, sec in self.stages))

    def sizeHint(self):
        return QSize(320, self.ROW * len(self.stages) + 4)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = font("hint")
        f.setPixelSize(12)
        p.setFont(f)
        fm = QFontMetricsF(f)
        badge = 22
        label_w = badge + max((fm.horizontalAdvance(s[1]) for s in self.stages), default=0) + 10
        value_w = 70
        top = max((s[2] for s in self.stages), default=1) or 1
        avail = max(10.0, self.width() - label_w - value_w)
        for i, (_, label, sec) in enumerate(self.stages):
            y = i * self.ROW + 4
            _check(p, 0, y, 16)
            p.setFont(f)
            p.setPen(qcolor("ink_2"))
            p.drawText(QRectF(badge, y, label_w - badge - 8, 16), Qt.AlignLeft | Qt.AlignVCenter, label)
            w = max(3.0, avail * sec / top)
            bar = QPainterPath()
            bar.addRoundedRect(QRectF(label_w, y + 2, w, 12), 4, 4)
            p.fillPath(bar, qcolor(SERIES, 235 if sec == top else 140))
            p.setPen(qcolor("ink"))
            p.drawText(QRectF(label_w + w + 6, y, value_w, 16), Qt.AlignLeft | Qt.AlignVCenter, M.friendly(sec))


# ── Painel ─────────────────────────────────────────────────────────────────────
class Dashboard(QWidget):
    def __init__(self, m: M.Metrics, parent=None):
        super().__init__(parent)
        self.metrics = m
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self.hero = self._hero(m)
        lay.addWidget(self.hero)
        kpis = self._kpis(m)
        if kpis:
            lay.addWidget(ResponsiveRow(kpis, len(kpis), 165))
        if m.timeline:
            lay.addWidget(self._confidence(m))
        pair = [w for w in (self._time(m), self._audio(m)) if w]
        if pair:
            lay.addWidget(ResponsiveRow(pair, len(pair), 330))
        if m.review_status and not m.local_warning:
            lay.addWidget(self._review(m))

    def _hero(self, m: M.Metrics):
        card = GlassCard(radius=T.RADIUS["inner"], shadow=False)
        row = QHBoxLayout(card)
        row.setContentsMargins(16, 12, 22, 12)
        row.setSpacing(16)
        attention = bool(m.warnings or m.low_minutes or m.review_status in ("REPROVADA", "APROVADA_COM_RESSALVAS", "REVISAO_INDISPONIVEL"))
        self.dorinha = ResultDorinha(width=120, attention=attention)
        row.addWidget(self.dorinha, 0, Qt.AlignVCenter)
        col = QVBoxLayout()
        col.setSpacing(6)
        kicker = _label("TRECHOS PARA CONFERIR" if attention else "TRANSCRIÇÃO PRONTA", "caption", wrap=False)
        color = "info_fg" if attention else "success_fg"
        kicker.setStyleSheet(f"color: {T.COLORS[color]};")
        col.addWidget(kicker)
        if m.audio_seconds and m.words:
            head = f"{_minutes(m.audio_seconds)} de áudio · {M.thousands(m.words)} palavras"
        elif m.words:
            head = f"{M.thousands(m.words)} palavras transcritas"
        else:
            head = "Resumo da demanda"
        title = _big(head, 24)
        title.setWordWrap(True)
        col.addWidget(title)
        bits = []
        if m.total_seconds:
            bits.append(f"processamento em {M.friendly(m.total_seconds)}")
        if m.model:
            bits.append(f"modelo {m.model}" + (f" na {m.device}" if m.device else ""))
        if bits:
            line = " · ".join(bits)
            sub = _label(line[:1].upper() + line[1:])
            sub.setStyleSheet("font-size: 14px;")
            col.addWidget(sub)
        if m.warnings:
            note = _label(" ".join(m.warnings))
            note.setTextFormat(Qt.PlainText)
            note.setWordWrap(True)
            note.setStyleSheet(f"color: {T.COLORS['info_fg']}; font-size: 14px;")
            col.addWidget(note)
        col.addWidget(_flow(CheckChip(text) for text in self._achievements(m)))
        chips = []
        if m.audio_mode:
            text = f"Tratamento: {m.audio_mode}" + (f" · {m.chosen_treatment}" if m.chosen_treatment else "")
            chips.append(chip(text, "neutral"))
        if m.incomplete_review:
            chips.append(chip("Texto original preservado", "info"))
        elif m.review_status == "REVISAO_INDISPONIVEL":
            chips.append(chip("Revisão indisponível", "info"))
        elif m.local_warning:
            chips.append(chip("Revisão online ignorada", "neutral"))
        elif m.review_provider:
            chips.append(chip(f"Revisão: {m.review_provider}", "info"))
        if m.low_minutes:
            chips.append(chip(f"{len(m.low_minutes)} min para conferir", "danger"))
        if chips:
            col.addWidget(_flow(chips))
        row.addLayout(col, 1)
        return card

    @staticmethod
    def _achievements(m: M.Metrics):
        keys = {s[0] for s in m.stages}
        out = []
        if "analyze" in keys:
            out.append("Áudio analisado")
        if m.filtered:
            out.append("Áudio tratado")
        elif m.audio_mode:
            out.append("Áudio original")
        if "transcribe" in keys or m.words:
            out.append("Fala transcrita")
        if m.review_status and not m.local_warning and not m.incomplete_review:
            out.append("Texto revisado")
        return out

    def _kpi(self, title: str, value: str, note: str, ring: tuple[float | None, str] | None = None, tip: str = ""):
        card, lay = _card()
        lay.setContentsMargins(16, 14, 16, 14)
        top = QHBoxLayout()
        top.setSpacing(10)
        col = QVBoxLayout()
        col.setSpacing(2)
        cap = _label(title.upper(), "caption")
        col.addWidget(cap)
        if ring is None:
            col.addWidget(_big(value))
        top.addLayout(col, 1)
        if ring is not None:
            top.addWidget(Ring(ring[0], ring[1]), 0, Qt.AlignRight)
        lay.addLayout(top)
        lay.addWidget(_label(note))
        card.setToolTip(tip)
        card.setAccessibleName(f"{title}: {value}. {note}")
        return card

    def _kpis(self, m: M.Metrics):
        out = []
        if m.coverage is not None:
            note = ("quase toda a fala detectada tem texto" if m.coverage >= 0.95 else
                    "a maior parte da fala detectada tem texto" if m.coverage >= 0.8 else "parte da fala pode ter ficado de fora")
            out.append(self._kpi("Cobertura estimada", f"{m.coverage:.0%}", note,
                                 (m.coverage, f"{m.coverage * 100:.0f}%"),
                                 "Estimativa pela duração dos trechos com texto e da voz detectada. Abaixo de 80%, trechos podem ter sido pulados."))
        if m.confidence is not None:
            out.append(self._kpi("Confiança média", f"{m.confidence:.0%}", "indicador do Whisper, não taxa de acerto",
                                 (m.confidence, f"{m.confidence * 100:.0f}%"),
                                 "Média de exp(avg_logprob) ponderada pela duração. Serve para comparar trechos, não como porcentagem de acerto."))
        if m.words_per_minute:
            out.append(self._kpi("Ritmo da fala", f"{m.words_per_minute:.0f}", "palavras por minuto",
                                 tip="Palestras costumam ficar entre 110 e 160 palavras por minuto."))
        if m.transcribe_speed:
            per_min = 60 / m.transcribe_speed
            out.append(self._kpi("Velocidade", f"{M.decimal(m.transcribe_speed)}×",
                                 ("mais rápido que ouvir: " if m.transcribe_speed >= 1 else "") + f"1 min de áudio a cada {M.friendly(per_min)}",
                                 tip="Minutos de áudio transcritos por minuto de processamento. Acima de 1× é mais rápido que ouvir."))
        return out

    def _confidence(self, m: M.Metrics):
        if m.low_minutes:
            lows = ", ".join(M.clock(s) for s in m.low_minutes[:6]) + ("…" if len(m.low_minutes) > 6 else "")
            sub = f"Confira no áudio os minutos destacados em rosa ({lows})."
        else:
            sub = "Confiança acima do limite do começo ao fim."
        card, lay = _card("Confiança minuto a minuto", sub)
        lay.addWidget(ConfidenceChart(m.timeline, M.LOW_CONFIDENCE))
        return card

    def _time(self, m: M.Metrics):
        if not m.stages:
            return None
        total = sum(s[2] for s in m.stages) or 1
        big = max(m.stages, key=lambda s: s[2])
        card, lay = _card("Etapas concluídas", f"Etapa mais longa · {big[1]} ({big[2] / total:.0%} do tempo)")
        lay.addWidget(StageBars(m.stages))
        lay.addStretch(1)
        return card

    def _audio(self, m: M.Metrics):
        if m.lufs is None and not m.problems and not m.treatments:
            return None
        card, lay = _card("Qualidade do áudio")
        if m.lufs is not None:
            level = "baixo" if m.lufs < -20 else ("alto" if m.lufs > -9 else "bom")
            lay.addWidget(_label(f"Volume médio {M.decimal(m.lufs)} LUFS ({level}; o ideal fica perto de −16)."))
        lay.addWidget(_label("DIAGNÓSTICO", "caption"))
        lay.addWidget(_flow(chip(name, "danger" if m.problems else "success")
                            for name in (m.problems or ["Nenhum problema"])))
        if m.treatments:
            lay.addWidget(_label("FILTROS APLICADOS", "caption"))
            for t in m.treatments[:4]:
                lay.addWidget(CheckLine(t))
        lay.addStretch(1)
        return card

    def _review(self, m: M.Metrics):
        names = {"APROVADA": "Aprovada", "APROVADA_COM_RESSALVAS": "Aprovada com ressalvas", "REPROVADA": "Reprovada"}
        card, lay = _card(f"Revisado com {m.review_provider}" if m.review_provider else "Revisão da IA")
        top = QHBoxLayout()
        top.setSpacing(14)
        if m.review_score is not None:
            top.addWidget(Ring(m.review_score / 10, M.decimal(m.review_score), size=70), 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(3)
        status = QLabel("Revisão incompleta" if m.incomplete_review else names.get(m.review_status, m.review_status or ""))
        status.setFont(font("button_s"))
        status.setStyleSheet(f"color: {INK};")
        col.addWidget(status)
        who = " · ".join(x for x in (m.review_provider, m.review_model) if x)
        col.addWidget(_label(("Nota de coesão de 0 a 10" + (f" · {who}" if who else "")) if m.review_score is not None else who))
        if m.attention:
            col.addWidget(_label(f"{len(m.attention)} trechos marcados para conferir com o áudio:"))
        top.addLayout(col, 1)
        lay.addLayout(top)
        for a in m.attention[:3]:
            box = QLabel(f"<b>“{_esc(a.get('trecho', ''))}”</b><br><span style='color:{MUTED}'>{_esc(a.get('motivo', ''))}</span>")
            box.setWordWrap(True)
            box.setTextFormat(Qt.RichText)
            box.setStyleSheet(f"background: rgba(255,255,255,170); border-radius: 12px; padding: 8px 12px; color: {INK};")
            lay.addWidget(box)
        if len(m.attention) > 3:
            lay.addWidget(_label(f"E mais {len(m.attention) - 3} no documento, na seção “Trechos para conferir com o áudio”."))
        return card


class ErrorSummary(GlassCard):
    """Resumo de uma demanda que terminou com erro: motivo e próximos passos."""

    def __init__(self, m: M.Metrics, parent=None):
        super().__init__(parent, radius=T.RADIUS["inner"], shadow=False)
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 12, 22, 12)
        row.setSpacing(16)
        self.dorinha = ResultDorinha(success=False, width=120)
        row.addWidget(self.dorinha, 0, Qt.AlignVCenter)
        col = QVBoxLayout()
        col.setSpacing(6)
        retry_review = m.review_status == 'REVISAO_INDISPONIVEL'
        kicker = _label("REVISÃO INDISPONÍVEL" if retry_review else "ERRO NO PROCESSAMENTO", "caption", wrap=False)
        kicker.setStyleSheet(f"color: {T.COLORS['danger_fg']};")
        col.addWidget(kicker)
        title = _big("Transcrição salva" if retry_review else "Não foi possível concluir a transcrição", 24)
        title.setWordWrap(True)
        col.addWidget(title)
        if m.error:
            reason = m.error if len(m.error) <= 220 else m.error[:217] + "…"
            why = _label(reason)
            why.setTextFormat(Qt.PlainText)
            why.setStyleSheet(f"font-size: 14px; color: {T.COLORS['ink_2']};")
            why.setTextInteractionFlags(Qt.TextSelectableByMouse)
            col.addWidget(why)
        hint = _label("Os arquivos já salvos estão abaixo. Use “Tentar revisão novamente” para reenviar somente o texto."
                      if retry_review else "Os arquivos já salvos estão abaixo. Consulte erro.txt nos detalhes técnicos. "
                      "Para tentar novamente, clique em “Nova transcrição”.")
        col.addWidget(hint)
        col.addStretch(1)
        row.addLayout(col, 1)


def _minutes(seconds: float) -> str:
    """'36 min', '1 h 05 min' ou '45 s' para o título."""
    seconds = int(round(seconds))
    if seconds < 60:
        return f"{seconds} s"
    h, mnt = divmod(round(seconds / 60), 60)
    return f"{h} h {mnt:02d} min" if h else f"{mnt} min"


def _esc(text: str) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
