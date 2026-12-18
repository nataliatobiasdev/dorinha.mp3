"""Demand page: what a finished (or opened) demand produced, with its quality verdict."""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from .. import tokens as T
from ..demand import QUALITY, Demand, DemandFile, human_size
from ..theme import set_prop
from .. import metrics
from .buttons import PrimaryButton, glass_button
from .dashboard import Dashboard, ErrorSummary
from .feedback import chip

# extension (or "dir") → (icon background token, stroke token, svg body)
_DOC = '<path d="M6 3h8l4 4v14H6z"/><path d="M9 12h6M9 16h4"/>'
_WAVE = '<path d="M4 12h2M8 8v8M12 5v14M16 8v8M20 12h0"/>'
_DATA = '<path d="M8 4H6v16h2M16 4h2v16h-2"/><path d="M10 10h4M10 14h4"/>'
_DIR = '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>'
ICONS = {
    ".docx": ("danger_bg", "raspberry", _DOC),
    ".txt": ("info_bg", "sapphire", _DOC),
    ".wav": ("success_bg", "eye_green_dark", _WAVE),
    ".json": ("neutral_bg", "amethyst", _DATA),
    ".jsonl": ("neutral_bg", "amethyst", _DATA),
    "dir": ("neutral_bg", "amethyst", _DIR),
}


def file_icon(f: DemandFile, size: int) -> QPixmap:
    key = "dir" if f.path.suffix == "" else f.path.suffix.lower()
    bg, ink, body = ICONS.get(key, ICONS[".txt"])
    if not f.exists:
        bg, ink = "neutral_bg", "muted_2"
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 40 40">'
           f'<rect width="40" height="40" rx="13" fill="{T.COLORS[bg]}"/>'
           f'<g transform="translate(9 9) scale(.92)" fill="none" stroke="{T.COLORS[ink]}" stroke-width="2" '
           f'stroke-linecap="round" stroke-linejoin="round">{body}</g></svg>')
    pm = QPixmap()
    pm.loadFromData(QByteArray(svg.encode()), "SVG")
    return pm


def open_path(path: Path):
    if hasattr(os, "startfile"):
        os.startfile(str(path))


class FileTile(QPushButton):
    """Big clickable card for a main file. Disabled when the file was not generated."""

    def __init__(self, f: DemandFile, compact: bool = False, parent=None):
        super().__init__(parent)
        self.file = f
        self.setProperty("variant", "row" if compact else "tile")
        self.setCursor(Qt.PointingHandCursor if f.exists else Qt.ArrowCursor)
        self.setEnabled(f.exists)
        self.setToolTip(str(f.path))
        self.setAccessibleName(f"{f.label}, {f.name}" + ("" if f.exists else ", não gerado"))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10) if compact else lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(12)
        icon = QLabel()
        icon.setPixmap(file_icon(f, 34 if compact else 40))
        lay.addWidget(icon, 0, Qt.AlignVCenter)
        col = QVBoxLayout()
        col.setSpacing(1)
        name = QLabel(f.label)
        name.setWordWrap(True)
        name.setStyleSheet(f"font-weight: 800; font-size: {14 if compact else 15}px; color: {T.COLORS['ink'] if f.exists else T.COLORS['muted_2']};")
        meta = QLabel(f"{f.name} · {human_size(f.size)}" if f.exists else f"{f.name} · não gerado")
        meta.setProperty("role", "hint")
        meta.setStyleSheet("font-size: 12px;")
        col.addWidget(name)
        col.addWidget(meta)
        lay.addLayout(col, 1)
        for w in (icon, name, meta):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
        if f.exists:
            self.clicked.connect(lambda: open_path(f.path))

    def sizeHint(self):
        return QSize(240, 58 if self.property("variant") == "row" else 72)


class DemandView(QWidget):
    new_requested = Signal()
    retry_review_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.demand: Demand | None = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(18)

        # header
        head = QHBoxLayout()
        head.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(4)
        self.kicker = QLabel("DEMANDA")
        self.kicker.setProperty("role", "caption")
        self.title = QLabel()
        self.title.setProperty("role", "h1")
        self.title.setStyleSheet("font-size: 22px;")   # nomes de arquivo longos: menor que o título das outras telas
        self.title.setTextFormat(Qt.PlainText)
        self.title.setWordWrap(True)
        self.folder = QLabel()
        self.folder.setProperty("role", "hint")
        self.folder.setTextFormat(Qt.PlainText)
        self.folder.setWordWrap(True)
        titles.addWidget(self.kicker)
        titles.addWidget(self.title)
        titles.addWidget(self.folder)
        head.addLayout(titles, 1)
        self.quality = chip("")
        head.addWidget(self.quality, 0, Qt.AlignTop)
        outer.addLayout(head)

        # quality banner
        self.banner = QLabel()
        self.banner.setTextFormat(Qt.PlainText)
        self.banner.setWordWrap(True)
        self.banner.setObjectName("Banner")
        outer.addWidget(self.banner)

        # scrollable content
        scroll = QScrollArea()
        self.scroll = scroll
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; } QScrollArea > QWidget > QWidget { background: transparent; }")
        body = QWidget()
        self.body = QVBoxLayout(body)
        self.body.setContentsMargins(0, 0, 6, 0)
        self.body.setSpacing(12)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        # footer
        foot = QHBoxLayout()
        foot.setSpacing(10)
        self.open_folder = glass_button("Abrir pasta")
        self.open_folder.clicked.connect(lambda: self.demand and open_path(self.demand.folder))
        self.open_doc = PrimaryButton("Abrir documento")
        self.retry_review = glass_button("Tentar revisão novamente")
        self.retry_review.setToolTip("Usa a transcrição salva, sem processar o áudio novamente.")
        self.retry_review.clicked.connect(lambda: self.demand and self.retry_review_requested.emit(str(self.demand.folder)))
        self.open_doc.clicked.connect(lambda: self.demand and self.demand.main_document and open_path(self.demand.main_document.path))
        foot.addStretch(1)
        foot.addWidget(self.retry_review)
        foot.addWidget(self.open_folder)
        foot.addWidget(self.open_doc)
        outer.addLayout(foot)

    def _clear(self):
        while self.body.count():
            item = self.body.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
            elif item.layout():
                lay = item.layout()
                while lay.count():
                    w = lay.takeAt(0).widget()
                    if w:
                        w.hide()
                        w.deleteLater()

    def _section(self, text: str):
        l = QLabel(text)
        l.setProperty("role", "label")
        self.body.addWidget(l)

    def show_demand(self, d: Demand, finished_now: bool = False):
        self.scroll.verticalScrollBar().setValue(0)
        self.demand = d
        self.kicker.setText("TRANSCRIÇÃO CONCLUÍDA" if finished_now else "DEMANDA")
        self.title.setText(Path(d.video_name).stem)
        self.title.setToolTip(d.video_name)
        self.folder.setText(f"{d.folder.name} · {d.modified:%d/%m/%Y %H:%M}" + ("" if d.review else " · sem revisão por IA"))
        self.folder.setToolTip(str(d.folder))

        if d.quality:
            kind, text, message = QUALITY[d.quality]
            self.quality.setText(text)
            set_prop(self.quality, "chip", kind)
            self.quality.show()
            msg = d.quality_note or message
            self.banner.setTextFormat(Qt.PlainText)
            self.banner.setText(msg)
            set_prop(self.banner, "tone", kind)
            self.banner.setVisible(d.quality != "APROVADA")
        else:
            self.quality.hide()
            self.banner.hide()

        self._clear()
        main = [f for f in d.files if f.group == "main"]
        tech = [f for f in d.files if f.group == "tech"]
        stats = metrics.load(d.folder)
        self.retry_review.setVisible(d.review and (d.folder / 'transcricao.txt').is_file()
                                     and (stats.failed or stats.incomplete_review or d.quality == 'REVISAO_INDISPONIVEL'))
        self.dashboard = None
        if stats.status in ("interrompido", "em_andamento"):
            self.kicker.setText("INTERROMPIDA" if stats.status == "interrompido" else "TRANSCRIÇÃO INCOMPLETA")
            self.banner.setText("A transcrição não terminou. Os arquivos disponíveis estão abaixo.")
            set_prop(self.banner, "tone", "info")
            self.banner.show()
        elif stats.warnings and not stats.finished:
            self.banner.setText(" ".join(stats.warnings))
            set_prop(self.banner, "tone", "info")
            self.banner.show()
        if stats.incomplete_review:
            self.quality.setText("Revisão incompleta")
        if stats.finished:
            self.dashboard = Dashboard(stats)
            self.body.addWidget(self.dashboard.hero)
        elif stats.failed:
            self.dashboard = ErrorSummary(stats)
            self.body.addWidget(self.dashboard)
        self._section("Arquivos")
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        for i, f in enumerate(main):
            grid.addWidget(FileTile(f), i // 2, i % 2)
        self.body.addLayout(grid)
        if stats.finished:
            self._section("Detalhes da transcrição")
            self.body.addWidget(self.dashboard)
        if tech:
            self.toggle_tech = QPushButton(f"Detalhes técnicos ({sum(f.exists for f in tech)})")
            self.toggle_tech.setProperty("variant", "link")
            self.toggle_tech.setCheckable(True)
            self.toggle_tech.setCursor(Qt.PointingHandCursor)
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.setSpacing(8)
            for f in tech:
                bl.addWidget(FileTile(f, compact=True))
            box.hide()
            self.toggle_tech.toggled.connect(box.setVisible)
            self.toggle_tech.toggled.connect(lambda on: self.toggle_tech.setText(
                ("Ocultar detalhes técnicos" if on else f"Detalhes técnicos ({sum(f.exists for f in tech)})")))
            self.body.addWidget(self.toggle_tech, 0, Qt.AlignLeft)
            self.body.addWidget(box)
        self.body.addStretch(1)
        doc = d.main_document
        self.open_doc.setEnabled(doc is not None)
        self.open_doc.setText("Abrir documento")
