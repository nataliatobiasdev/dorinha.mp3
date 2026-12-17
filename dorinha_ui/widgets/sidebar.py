"""Left navigation: brand, "Nova transcrição", recent demands, open another folder."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, Qt, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from .. import tokens as T
from ..demand import Demand, QUALITY
from .mascot import Mascot
from .surfaces import GlassCard


def _svg_icon(body: str, color: str, size: int = 20) -> QIcon:
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
           f'stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">{body.replace("COLOR", color)}</svg>')
    pm = QPixmap()
    pm.loadFromData(QByteArray(svg.encode()), "SVG")
    return QIcon(pm)


PLUS = '<path d="M12 5v14M5 12h14"/>'
FOLDER = '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>'
TRASH = '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/>'
DOT = '<circle cx="12" cy="12" r="5" fill="COLOR" stroke="none"/>'
GIFT = '<path d="M4 11h16v9H4zM3 7h18v4H3zM12 7v13M12 7c-1.5-3-5-3-5-1s3 1 5 1c2 0 5 1 5-1s-3.5-2-5 1"/>'


class Sidebar(GlassCard):
    new_requested = Signal()
    demand_selected = Signal(str)
    open_other_requested = Signal()
    hide_requested = Signal(str)
    delete_requested = Signal(str)
    update_check_requested = Signal()   # "Procurar atualização"
    update_requested = Signal()         # "Atualizar para X"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(T.SIZE["sidebar_w"])
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 18, 14, 14)
        lay.setSpacing(6)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        self.mascot = Mascot(size=58, float_=False)
        brand.addWidget(self.mascot)
        name = QLabel("Dorinha")
        name.setStyleSheet(f"font-family: Fredoka; font-size: 25px; font-weight: 700; color: {T.COLORS['ink']};")
        brand.addWidget(name, 1)
        lay.addLayout(brand)
        lay.addSpacing(12)

        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.new_btn = QPushButton("  Nova transcrição")
        self.new_btn.setIcon(_svg_icon(PLUS, T.COLORS["raspberry"]))
        self.new_btn.setIconSize(QSize(20, 20))
        self._nav(self.new_btn)
        self.new_btn.clicked.connect(self.new_requested)
        lay.addWidget(self.new_btn)

        lay.addSpacing(16)
        head = QHBoxLayout()
        head.setContentsMargins(10, 0, 0, 4)
        cap = QLabel("RECENTES")
        cap.setProperty("role", "caption")
        head.addWidget(cap, 1)
        self.manage = QPushButton("Gerenciar")
        self.manage.setCheckable(True)
        self.manage.setCursor(Qt.PointingHandCursor)
        self.manage.setToolTip("Mostrar a opção de excluir demandas")
        self.manage.setStyleSheet(f"QPushButton {{ border: none; background: transparent; font-size: 12px; font-weight: 700; "
                                  f"color: {T.COLORS['amethyst']}; padding: 2px 6px; }}"
                                  f"QPushButton:checked {{ color: {T.COLORS['raspberry']}; }}")
        self.manage.toggled.connect(self._on_manage)
        head.addWidget(self.manage)
        lay.addLayout(head)
        recent = QWidget()
        self.recent_box = QVBoxLayout(recent)
        self.recent_box.setContentsMargins(0, 0, 0, 0)
        self.recent_box.setSpacing(2)
        self.recent_box.setAlignment(Qt.AlignTop)
        listing = QScrollArea()
        listing.setWidgetResizable(True)
        listing.setFrameShape(QFrame.NoFrame)
        listing.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        listing.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        listing.setWidget(recent)
        self.empty = QLabel("Suas transcrições aparecerão aqui.")
        self.empty.setProperty("role", "hint")
        self.empty.setWordWrap(True)
        self.empty.setContentsMargins(10, 0, 0, 0)
        lay.addWidget(self.empty)
        lay.addWidget(listing, 1)

        other = QPushButton("  Abrir outra demanda")
        other.setIcon(_svg_icon(FOLDER, T.COLORS["amethyst"], 18))
        other.setIconSize(QSize(18, 18))
        other.setProperty("variant", "pill")
        other.setCursor(Qt.PointingHandCursor)
        other.clicked.connect(self.open_other_requested)
        lay.addWidget(other)

        # Rodapé: versão instalada e atualização.
        self.update_btn = QPushButton()
        self.update_btn.setIcon(_svg_icon(GIFT, T.COLORS["white"], 18))
        self.update_btn.setIconSize(QSize(18, 18))
        self.update_btn.setCursor(Qt.PointingHandCursor)
        self.update_btn.setStyleSheet(
            "QPushButton { border: none; border-radius: 16px; padding: 8px 12px; font-weight: 800; font-size: 13px; color: white; "
            "background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #C9306B, stop:0.5 #6B46D9, stop:1 #2A6FC4); }"
            "QPushButton:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #D8457E, stop:0.5 #7C5AE6, stop:1 #3A80D4); }")
        self.update_btn.clicked.connect(self.update_requested)
        self.update_btn.hide()
        lay.addSpacing(4)
        lay.addWidget(self.update_btn)
        foot = QHBoxLayout()
        foot.setContentsMargins(10, 2, 2, 0)
        self.version = QLabel("")
        self.version.setProperty("role", "hint")
        self.version.setStyleSheet("font-size: 12px;")
        foot.addWidget(self.version, 1)
        self.check_btn = QPushButton("Procurar atualização")
        self.check_btn.setCursor(Qt.PointingHandCursor)
        self.check_btn.setStyleSheet(f"QPushButton {{ border: none; background: transparent; font-size: 12px; font-weight: 700; "
                                     f"color: {T.COLORS['amethyst']}; padding: 2px 4px; }}"
                                     f"QPushButton:hover {{ color: {T.COLORS['ink']}; }}"
                                     f"QPushButton:disabled {{ color: {T.COLORS['muted_2']}; }}")
        self.check_btn.clicked.connect(self.update_check_requested)
        foot.addWidget(self.check_btn)
        lay.addLayout(foot)
        self._recent_buttons: dict[str, QPushButton] = {}
        self._rows: list[QWidget] = []
        self._trash: list[QPushButton] = []

    def set_version(self, version: str):
        self.version.setText(f"Versão {version}")

    def set_checking(self, on: bool):
        self.update_btn.setEnabled(not on)
        self.check_btn.setEnabled(not on)
        self.check_btn.setText("Procurando…" if on else "Procurar atualização")

    def set_update_available(self, version: str | None):
        """Mostra "Atualizar para X" (ou esconde, com None)."""
        self.update_btn.setVisible(bool(version))
        if version:
            self.update_btn.setText(f"  Atualizar para {version}")
            self.update_btn.setToolTip(f"A versão {version} da Dorinha está disponível.")
            self.update_btn.setAccessibleName(f"Atualizar a Dorinha para a versão {version}")

    def _on_manage(self, on: bool):
        self.manage.setText("Concluir" if on else "Gerenciar")
        for t in self._trash:
            t.setVisible(on)
        for b in self._recent_buttons.values():
            self._label_recent(b)

    def _label_recent(self, b):
        b.ensurePolished()
        width = 90 if self.manage.isChecked() else 154
        name = b.fontMetrics().elidedText(b.property("stem"), Qt.ElideRight, width)
        b.setText(name.replace("&", "&&") + "\n" + b.property("date"))

    def _nav(self, btn: QPushButton):
        btn.setCheckable(True)
        btn.setProperty("variant", "nav")
        btn.setCursor(Qt.PointingHandCursor)
        self.group.addButton(btn)

    def select_new(self):
        self.new_btn.setChecked(True)

    def select_demand(self, folder: str):
        b = self._recent_buttons.get(str(Path(folder)))
        if b:
            b.setChecked(True)
        else:  # an older demand opened from elsewhere: clear the selection
            self.group.setExclusive(False)
            for x in self.group.buttons():
                x.setChecked(False)
            self.group.setExclusive(True)

    def set_recent(self, demands: list[Demand]):
        for b in self._recent_buttons.values():
            self.group.removeButton(b)
        for r in self._rows:
            self.recent_box.removeWidget(r)
            r.setParent(None)
            r.deleteLater()
        self._recent_buttons.clear()
        self._rows.clear()
        self._trash.clear()
        self.empty.setVisible(not demands)
        self.manage.setVisible(bool(demands))
        if not demands:
            self.manage.setChecked(False)
        for d in demands:
            stem = Path(d.video_name).stem
            b = QPushButton()
            b.setProperty("stem", stem)
            b.setProperty("date", d.modified.strftime("%d/%m · %H:%M"))
            b.setToolTip(f"{d.video_name}\n{d.folder}")
            color = {"success": "success", "info": "sky", "danger": "danger"}.get(QUALITY[d.quality][0], "lavender") if d.quality else "lavender"
            b.setIcon(_svg_icon(DOT, T.COLORS[color], 14))
            b.setIconSize(QSize(14, 14))
            self._nav(b)
            b.setProperty("variant", "recent")
            folder = str(d.folder)
            b.clicked.connect(lambda _=False, f=folder: self.demand_selected.emit(f))
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(2)
            rl.addWidget(b, 1)
            hide = QPushButton("×")
            hide.setFixedSize(26, 30)
            hide.setToolTip("Remover dos recentes e manter os arquivos")
            hide.setAccessibleName("Remover dos recentes " + stem)
            hide.setCursor(Qt.PointingHandCursor)
            hide.setStyleSheet(f"QPushButton {{ color: {T.COLORS['ink']}; border: 0; font-size: 20px; }}")
            hide.clicked.connect(lambda _=False, f=folder: self.hide_requested.emit(f))
            hide.setVisible(self.manage.isChecked())
            rl.addWidget(hide)
            trash = QPushButton()
            trash.setIcon(_svg_icon(TRASH, T.COLORS["danger"], 18))
            trash.setIconSize(QSize(18, 18))
            trash.setFixedSize(32, 32)
            trash.setCursor(Qt.PointingHandCursor)
            trash.setToolTip("Mover a pasta da demanda para a Lixeira")
            trash.setAccessibleName("Excluir demanda " + stem)
            trash.setStyleSheet("QPushButton { border: none; background: transparent; border-radius: 16px; }"
                                "QPushButton:hover { background: rgba(229, 72, 77, 0.12); }")
            trash.clicked.connect(lambda _=False, f=folder: self.delete_requested.emit(f))
            trash.setVisible(self.manage.isChecked())
            rl.addWidget(trash, 0, Qt.AlignVCenter)
            self._trash.extend((trash, hide))
            self._rows.append(row)
            self.recent_box.addWidget(row)
            self._recent_buttons[str(Path(folder))] = b
            self._label_recent(b)
