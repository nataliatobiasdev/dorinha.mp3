"""Dorinha UI kit for PySide6. See docs/DESIGN_SYSTEM.md."""
from .main_window import MainWindow
from .theme import apply_theme, style_title_bar

__all__ = ["MainWindow", "apply_theme", "style_title_bar"]
__version__ = "0.4.2"
