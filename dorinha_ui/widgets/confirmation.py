"""One opaque, keyboard-accessible confirmation surface for all consequential actions."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .mascot import Mascot


class Confirmation(QDialog):
    def __init__(self, parent, title: str, message: str, yes: str, no: str = "Cancelar",
                 *, destructive: bool = True):
        super().__init__(parent)
        self.setObjectName("Confirmation")
        self.setWindowTitle(title)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setModal(True)
        self.setFixedWidth(490)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 22)
        layout.setSpacing(22)
        row = QHBoxLayout()
        row.setSpacing(16)
        row.addWidget(Mascot(size=76, mood="atenta", float_=False), 0, Qt.AlignTop)
        copy = QVBoxLayout()
        copy.setSpacing(8)
        self.heading = QLabel()
        self.heading.setProperty("role", "h2")
        self.body = QLabel()
        self.body.setToolTip(message)
        for label, text in ((self.heading, title), (self.body, message)):
            label.setTextFormat(Qt.PlainText)
            label.setWordWrap(True)
            label.setText(text)
            copy.addWidget(label)
        self.body.setMinimumHeight(self.body.heightForWidth(self.width() - 48 - 76 - 16))
        row.addLayout(copy, 1)
        layout.addLayout(row)
        actions = QHBoxLayout()
        actions.setSpacing(12)
        actions.addStretch()
        self.cancel = QPushButton(no)
        self.confirm = QPushButton(yes)
        self.confirm.setProperty("action", "danger" if destructive else "primary")
        for button in (self.cancel, self.confirm):
            button.setCursor(Qt.PointingHandCursor)
            button.setAutoDefault(True)
            actions.addWidget(button)
        self.cancel.clicked.connect(self.reject)
        self.confirm.clicked.connect(self.accept)
        layout.addLayout(actions)
        self.cancel.setDefault(True)
        self.cancel.setFocus()

    @classmethod
    def ask(cls, *args, **kwargs) -> bool:
        dialog = cls(*args, **kwargs)
        try:
            return dialog.exec() == QDialog.DialogCode.Accepted
        finally:
            dialog.deleteLater()
