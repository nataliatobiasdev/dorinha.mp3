"""Labelled form fields."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from .buttons import glass_button

MEDIA_FILTER = "Vídeo ou áudio (*.mp4 *.mkv *.mov *.avi *.webm *.mp3 *.m4a *.wav *.flac *.ogg *.aac);;Todos os arquivos (*)"


class Field(QWidget):
    """Label (14/800) above a control, optional hint (13, muted) below. Vertical gap 6 px."""

    def __init__(self, label: str, control: QWidget, hint: str = "", parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.label = QLabel(label)
        self.label.setProperty("role", "label")
        self.label.setBuddy(control)
        lay.addWidget(self.label)
        lay.addWidget(control)
        self.hint = QLabel(hint)
        self.hint.setProperty("role", "hint")
        self.hint.setWordWrap(True)
        self.hint.setVisible(bool(hint))
        lay.addWidget(self.hint)

    def setHint(self, text: str):
        self.hint.setText(text)
        self.hint.setVisible(bool(text))


class PathPicker(QWidget):
    """Line edit + "Procurar" glass button. mode="file" (media) or "dir"."""

    pathChanged = Signal(str)

    def __init__(self, mode: str = "file", path: str = "", placeholder: str = "", parent=None):
        super().__init__(parent)
        self._mode = mode
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.edit = QLineEdit(path)
        self.edit.setPlaceholderText(placeholder)
        self.edit.setReadOnly(mode == "file")
        self.edit.setToolTip(path)
        self.button = glass_button("Procurar")
        self.button.setAccessibleName("Procurar " + ("arquivo" if mode == "file" else "pasta"))
        lay.addWidget(self.edit, 1)
        lay.addWidget(self.button)
        self.button.clicked.connect(self._browse)
        self.edit.textChanged.connect(self._changed)

    def _changed(self, text: str):
        self.edit.setToolTip(text)
        self.pathChanged.emit(text)

    def _browse(self):
        start = self.path() or str(Path.home())
        if self._mode == "file":
            path, _ = QFileDialog.getOpenFileName(self, "Escolha o arquivo", start, MEDIA_FILTER)
        else:
            path = QFileDialog.getExistingDirectory(self, "Salvar em", start)
        if path:
            self.setPath(path)

    def path(self) -> str:
        return self.edit.text().strip()

    def setPath(self, p: str):
        self.edit.setText(p)
        self.edit.setCursorPosition(0)


class SecretEdit(QLineEdit):
    """Password-style input for the API key. Never persisted."""

    def __init__(self, placeholder: str = "sk-…", parent=None):
        super().__init__(parent)
        self.setEchoMode(QLineEdit.Password)
        self.setPlaceholderText(placeholder)
        self.setClearButtonEnabled(True)
