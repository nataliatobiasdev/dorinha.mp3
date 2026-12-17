"""Run python -m tools.export_mascot to regenerate the bundled artwork from the live portrait."""
import struct

from PySide6.QtCore import QBuffer, QIODevice, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPen
from PySide6.QtSvg import QSvgGenerator
from PySide6.QtWidgets import QApplication

from dorinha_ui.theme import ASSETS, qcolor
from dorinha_ui.tokens import GRADIENT_ICON
from dorinha_ui.widgets.mascot import MOODS
from dorinha_ui.widgets.portrait import draw_cat


def paint(p, mood, icon, compact=False):
    p.setRenderHint(QPainter.Antialiasing)
    if icon:
        background = QLinearGradient(0, 0, 120, 120)
        for pos, color in GRADIENT_ICON:
            background.setColorAt(pos, QColor(color))
        p.setPen(QPen(qcolor("white"), 2.5))
        p.setBrush(background)
        p.drawRoundedRect(QRectF(2, 2, 116, 116), 31, 31)
    p.translate(60, 60)
    scale = .94 if icon else .96
    p.scale(scale, scale)
    p.translate(-60, -58 if compact else -60)
    draw_cat(p, MOODS[mood], compact=compact, paws=not compact)


def svg(path, mood="default", icon=False):
    writer = QSvgGenerator()
    writer.setFileName(str(path))
    writer.setSize(QSize(256, 256) if icon else QSize(120, 120))
    writer.setViewBox(QRect(0, 0, 120, 120))
    with QPainter(writer) as p:
        paint(p, mood, icon)
    del writer
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("".join(line.rstrip() + "\n" for line in lines), encoding="utf-8")


def icon_png(size):
    img = QImage(size * 4, size * 4, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    with QPainter(img) as p:
        p.scale(img.width() / 120, img.height() / 120)
        paint(p, "default", True, compact=size < 48)
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    assert img.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(buf, "PNG")
    return bytes(buf.data())


def export():
    for mood in ("default", "listening", "happy", "sleep"):
        svg(ASSETS / "mascot" / f"dorinha-{mood}.svg", mood)
    svg(ASSETS / "app-icon.svg", icon=True)
    # ICO supports a PNG at each native shell size. A zero dimension encodes 256.
    sizes = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
    directory = struct.pack("<HHH", 0, 1, len(sizes))
    payload = bytearray()
    for size in sizes:
        png = icon_png(size)
        offset = 6 + 16 * len(sizes) + len(payload)
        directory += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), offset)
        payload.extend(png)
        if size == 256:
            (ASSETS / "app-icon-256.png").write_bytes(png)
    (ASSETS / "app-icon.ico").write_bytes(directory + payload)


if __name__ == "__main__":
    app = QApplication([])
    export()
