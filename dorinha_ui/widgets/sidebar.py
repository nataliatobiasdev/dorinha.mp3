"""Left navigation: brand, "Nova transcrição", recent demands, open another folder."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, Qt, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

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


class Sidebar(GlassCard):
    new_requested = Signal()
    demand_selected = Signal(str)
    open_other_requested = Signal()
    delete_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(248)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 20, 16, 16)
        lay.setSpacing(6)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        brand.addWidget(Mascot(size=48, mood="default"))
        name = QLabel("Dorinha")
        name.setStyleSheet(f"font-family: Fredoka; font-size: 24px; font-weight: 700; color: {T.COLORS['ink']};")
        brand.addWidget(name, 1)
        lay.addLayout(brand)
        lay.addSpacing(14)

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
        self.recent_box = QVBoxLayout()
        self.recent_box.setSpacing(2)
        lay.addLayout(self.recent_box)
        self.empty = QLabel("Nenhuma demanda nesta pasta ainda.")
        self.empty.setProperty("role", "hint")
        self.empty.setWordWrap(True)
        self.empty.setContentsMargins(10, 0, 0, 0)
        lay.addWidget(self.empty)
        lay.addStretch(1)

        other = QPushButton("  Abrir outra demanda")
        other.setIcon(_svg_icon(FOLDER, T.COLORS["amethyst"], 18))
        other.setIconSize(QSize(18, 18))
        other.setProperty("variant", "pill")
        other.setCursor(Qt.PointingHandCursor)
        other.clicked.connect(self.open_other_requested)
        lay.addWidget(other)
        self._recent_buttons: dict[str, QPushButton] = {}
        self._rows: list[QWidget] = []
        self._trash: list[QPushButton] = []

    def _on_manage(self, on: bool):
        self.manage.setText("Concluir" if on else "Gerenciar")
        for t in self._trash:
            t.setVisible(on)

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
            fm = self.fontMetrics()
            b = QPushButton(fm.elidedText(stem, Qt.ElideRight, 150) + f"\n{d.modified:%d/%m · %H:%M}")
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
            trash = QPushButton()
            trash.setIcon(_svg_icon(TRASH, T.COLORS["danger"], 18))
            trash.setIconSize(QSize(18, 18))
            trash.setFixedSize(32, 32)
            trash.setCursor(Qt.PointingHandCursor)
            trash.setToolTip("Excluir esta demanda (vai para a Lixeira)")
            trash.setAccessibleName("Excluir demanda " + stem)
            trash.setStyleSheet("QPushButton { border: none; background: transparent; border-radius: 16px; }"
                                "QPushButton:hover { background: rgba(229, 72, 77, 0.12); }")
            trash.clicked.connect(lambda _=False, f=folder: self.delete_requested.emit(f))
            trash.setVisible(self.manage.isChecked())
            rl.addWidget(trash, 0, Qt.AlignVCenter)
            self._trash.append(trash)
            self._rows.append(row)
            self.recent_box.addWidget(row)
            self._recent_buttons[str(Path(folder))] = b
