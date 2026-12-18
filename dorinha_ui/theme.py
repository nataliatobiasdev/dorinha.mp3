"""Applies the Dorinha theme to a QApplication: fonts, palette, stylesheet, Windows 11 effects."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from string import Template

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPalette
from PySide6.QtWidgets import QApplication, QWidget

from . import tokens as T

PKG_DIR = Path(__file__).resolve().parent
ASSETS = PKG_DIR / "assets"


def asset(*parts: str) -> str:
    """Absolute path to a bundled asset (works from source and from a PyInstaller bundle)."""
    base = Path(getattr(sys, "_MEIPASS", PKG_DIR.parent)) / "dorinha_ui" / "assets"
    if not base.exists():
        base = ASSETS
    return str(base.joinpath(*parts))


def qcolor(name: str, alpha: int | None = None) -> QColor:
    c = QColor(T.COLORS[name])
    if alpha is not None:
        c.setAlpha(alpha)
    return c


def font(role: str) -> QFont:
    """QFont for a typography role from tokens.TYPE (e.g. "h1", "button", "hint")."""
    family, px, weight = T.TYPE[role]
    f = QFont(family)
    f.setPixelSize(px)
    f.setWeight(QFont.Weight(weight))
    return f


def load_fonts() -> None:
    for file in T.FONT_FILES:
        if QFontDatabase.addApplicationFont(asset("fonts", file)) < 0:
            print(f"[dorinha_ui] font not loaded: {file}", file=sys.stderr)


def build_stylesheet() -> str:
    values = dict(T.COLORS)
    values.update(
        font_body=T.FONT_BODY,
        font_display=T.FONT_DISPLAY,
        r_field=T.RADIUS["field"],
        r_row=T.RADIUS["row"],
        r_inner=T.RADIUS["inner"],
        r_card=T.RADIUS["card"],
        grad_0=T.GRADIENT_PRIMARY[0][1], grad_1=T.GRADIENT_PRIMARY[1][1], grad_2=T.GRADIENT_PRIMARY[2][1],
        prog_0=T.GRADIENT_PROGRESS[0][1], prog_1=T.GRADIENT_PROGRESS[1][1], prog_2=T.GRADIENT_PROGRESS[2][1],
    )
    qss = (PKG_DIR / "styles" / "dorinha.qss").read_text(encoding="utf-8")
    return Template(qss).substitute(values)


def apply_theme(app: QApplication) -> None:
    """Call once, right after creating the QApplication and before building windows."""
    app.setStyle("Fusion")  # predictable base for QSS on every Windows version
    load_fonts()
    base = QFont(T.FONT_BODY)
    base.setPixelSize(15)
    app.setFont(base)

    pal = app.palette()
    pal.setColor(QPalette.Window, qcolor("bg_1"))
    pal.setColor(QPalette.WindowText, qcolor("ink"))
    pal.setColor(QPalette.Base, qcolor("white"))
    pal.setColor(QPalette.Text, qcolor("ink"))
    pal.setColor(QPalette.Button, qcolor("white"))
    pal.setColor(QPalette.ButtonText, qcolor("ink"))
    pal.setColor(QPalette.Highlight, qcolor("lavender"))
    pal.setColor(QPalette.HighlightedText, qcolor("ink"))
    pal.setColor(QPalette.PlaceholderText, qcolor("muted_2"))
    app.setPalette(pal)

    # PNG is decoded by Qt itself, including in packaged builds without the ICO plugin.
    app.setWindowIcon(QIcon(asset("app-icon-256.png")))
    app.setStyleSheet(build_stylesheet())


def style_title_bar(window: QWidget) -> None:
    """Windows 11: tint the native title bar to the background color.

    Optional dependency `pywinstyles`. On other OSes / Windows 10 this is a no-op.
    We keep the NATIVE title bar (snap layouts, accessibility, drag & resize all work).
    """
    if sys.platform != "win32":
        return
    try:
        import pywinstyles  # type: ignore
        pywinstyles.change_header_color(window, color=T.COLORS["bg_1"])
        pywinstyles.change_title_color(window, color=T.COLORS["ink"])
        pywinstyles.change_border_color(window, color=T.COLORS["bg_1"])
    except Exception:
        pass


def reduced_motion() -> bool:
    """True when the user turned animations off (Windows "Animation effects") or DORINHA_REDUCED_MOTION=1."""
    if os.environ.get("DORINHA_REDUCED_MOTION") == "1":
        return True
    if sys.platform == "win32":
        try:
            import ctypes
            SPI_GETCLIENTAREAANIMATION = 0x1042
            enabled = ctypes.c_int(1)
            ctypes.windll.user32.SystemParametersInfoW(SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(enabled), 0)
            return not enabled.value
        except Exception:
            return False
    return False


def set_prop(widget: QWidget, name: str, value) -> None:
    """Change a dynamic property and re-polish so QSS selectors like [active="true"] update."""
    widget.setProperty(name, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


__all__ = ["apply_theme", "style_title_bar", "font", "qcolor", "asset", "reduced_motion", "set_prop", "Qt"]
