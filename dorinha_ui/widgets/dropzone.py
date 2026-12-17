"""File drop zone: drag & drop or click to browse. Shows the chosen file."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import tokens as T
from ..demand import human_size
from ..theme import qcolor
from .buttons import glass_button

MEDIA_EXT = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".mp3", ".m4a", ".wav", ".flac", ".ogg", ".aac", ".wma", ".opus"}
MEDIA_FILTER = "Vídeo ou áudio (" + " ".join("*" + e for e in sorted(MEDIA_EXT)) + ");;Todos os arquivos (*)"


def _icon_svg(kind: str) -> bytes:
    c = T.COLORS
    if kind == "upload":
        body = f'<path d="M12 15V4M7 9l5-5 5 5" /><path d="M4 15v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>'
        stroke = c["amethyst"]
    else:  # media file
        body = '<rect x="3" y="5" width="13" height="14" rx="3"/><path d="M16 10l5-3v10l-5-3"/>'
        stroke = c["sapphire"]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{stroke}" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{body}</svg>').encode()


class _IconTile(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(60, 60)
        self.svg = QSvgWidget(self)
        self.svg.setFixedSize(28, 28)
        self.svg.move(16, 16)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        from PySide6.QtGui import QLinearGradient
        g = QLinearGradient(0, 0, self.width(), self.height())
        for pos, col in T.GRADIENT_ICON:
            g.setColorAt(pos, QColor(col))
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), 20, 20)
        p.fillPath(path, g)


class DropZone(QWidget):
    fileChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Escolher vídeo ou áudio")
        self.setMinimumHeight(104)
        self._path = ""
        self._hover = False
        lay = QHBoxLayout(self)
        lay.setContentsMargins(24, 16, 24, 16)
        lay.setSpacing(18)
        self.icon = _IconTile()
        lay.addWidget(self.icon, 0, Qt.AlignVCenter)
        col = QVBoxLayout()
        col.setSpacing(4)
        self.title = QLabel()
        self.title.setTextFormat(Qt.PlainText)
        self.title.setProperty("role", "h2")
        self.title.setStyleSheet("font-size: 19px;")
        self.sub = QLabel()
        self.sub.setWordWrap(True)
        self.sub.setProperty("role", "hint")
        self.sub.setStyleSheet("font-size: 14px;")
        col.addStretch(1)
        col.addWidget(self.title)
        col.addWidget(self.sub)
        col.addStretch(1)
        lay.addLayout(col, 1)
        self.change = glass_button("Trocar")
        self.change.clicked.connect(self.browse)
        lay.addWidget(self.change, 0, Qt.AlignVCenter)
        self._refresh()

    def sizeHint(self):
        return QSize(560, 130)

    # ── state ──
    def path(self) -> str:
        return self._path

    def setPath(self, path: str):
        self._path = path or ""
        self._refresh()
        self.fileChanged.emit(self._path)

    def _refresh(self):
        has = bool(self._path)
        self.icon.svg.load(_icon_svg("media" if has else "upload"))
        if has:
            p = Path(self._path)
            self.title.setText(self._elide(p.name))
            self.title.setToolTip(str(p))
            size = human_size(p.stat().st_size) if p.exists() else "arquivo não encontrado"
            self.sub.setText(f"{size} · arquivo selecionado")
        else:
            self.title.setText("Arraste um vídeo ou áudio aqui")
            self.title.setToolTip("")
            self.sub.setText("Ou clique para escolher um arquivo do computador.")
        self.change.setVisible(has)
        self.update()

    def _elide(self, text: str) -> str:
        fm = self.title.fontMetrics()
        return fm.elidedText(text, Qt.ElideMiddle, max(200, self.width() - 260))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._path:
            self.title.setText(self._elide(Path(self._path).name))

    def browse(self):
        start = str(Path(self._path).parent) if self._path else str(Path.home() / "Downloads")
        path, _ = QFileDialog.getOpenFileName(self, "Escolha o vídeo ou áudio", start, MEDIA_FILTER)
        if path:
            self.setPath(path)

    # ── interaction ──
    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.browse()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.browse()
        else:
            super().keyPressEvent(e)

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def dragEnterEvent(self, e):
        urls = e.mimeData().urls()
        if urls and urls[0].isLocalFile():
            e.acceptProposedAction()
            self._hover = True
            self.update()

    def dragLeaveEvent(self, e):
        self._hover = False
        self.update()

    def dropEvent(self, e):
        self._hover = False
        self.setPath(e.mimeData().urls()[0].toLocalFile())

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(r, 24, 24)
        fill = QColor(255, 255, 255, 220 if self._hover else 150)
        p.fillPath(path, fill)
        if self._path:
            pen = QPen(qcolor("sky"), 2)
        else:
            pen = QPen(qcolor("amethyst" if self._hover or self.hasFocus() else "lavender"), 2, Qt.DashLine)
            pen.setDashPattern([5, 4])
        if self.hasFocus():
            pen.setColor(qcolor("sky"))
        p.setPen(pen)
        p.drawPath(path)
