"""Dorinha UI kit for PySide6. See DESIGN_SYSTEM.md at the repository root."""
from .main_window import MainWindow
from .theme import apply_theme, style_title_bar

__all__ = ["MainWindow", "apply_theme", "style_title_bar"]
__version__ = "0.2.1"
