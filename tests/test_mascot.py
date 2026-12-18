"""Regression checks for motion, static artwork, and result transitions."""
import json
import os
import tempfile
import unittest
from dataclasses import astuple
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

from dorinha_ui import demand
from dorinha_ui.theme import asset
from dorinha_ui.widgets.dashboard import CheckChip
from dorinha_ui.widgets.demand_view import DemandView
from dorinha_ui.widgets.mascot import Mascot
from dorinha_ui.widgets.thinking import EXPRESSIONS, HOLD, ResultDorinha, ThinkingDorinha

APP = QApplication.instance() or QApplication([])


class MascotTest(unittest.TestCase):
    def test_poses_are_continuous_even_at_wraparound(self):
        face = ThinkingDorinha()
        for index in range(1, len(EXPRESSIONS) + 1):
            boundary = index * HOLD
            left = face.pose(boundary - .00001)["face"]
            right = face.pose(boundary + .00001)["face"]
            for before, after in zip(astuple(left), astuple(right)):
                self.assertAlmostEqual(before, after, places=3)
        self.assertEqual(face.pose(2.1)["face"].openness, 0)
        self.assertEqual(face.pose(2.4)["face"].openness, 1)

    @patch("dorinha_ui.widgets.mascot.reduced_motion", return_value=False)
    def test_hidden_pages_suspend_and_resume_unless_stopped(self, _):
        face = ThinkingDorinha()
        face.start()
        self.assertFalse(face.running())
        face.show()
        self.assertTrue(face.running())
        face.hide()
        self.assertFalse(face.running())
        face.show()
        self.assertTrue(face.running())
        face.stop()
        face.hide()
        face.show()
        self.assertFalse(face.running())
        face.close()

    @patch.dict(os.environ, {"DORINHA_REDUCED_MOTION": "1"})
    def test_static_faces_need_no_timer(self):
        for face in (Mascot(), ThinkingDorinha(), ResultDorinha(), ResultDorinha(False)):
            face.show()
            face.start()
            self.assertFalse(face.running())
            self.assertFalse(face.grab().isNull())
            face.close()

    def test_icon_and_svg_variants(self):
        for mood in ("default", "listening", "happy", "sleep"):
            self.assertTrue(QSvgRenderer(asset("mascot", f"dorinha-{mood}.svg")).isValid())
        icon = QIcon(asset("app-icon.ico"))
        self.assertFalse(QIcon(asset("app-icon-256.png")).pixmap(32, 32).isNull())
        for size in (16, 24, 32, 48, 256):
            self.assertIn(QSize(size, size), icon.availableSizes())

    def test_switching_demand_hides_prior_face_immediately(self):
        view = DemandView()
        view.show()
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "transcricao.txt").write_text("Teste de transcrição.", encoding="utf-8")
            timing = {"status": "concluido", "etapas_segundos": {"transcribe": 1}}
            (d / "tempos_processamento.json").write_text(json.dumps(timing))
            view.show_demand(demand.load(d))
            first = view.dashboard.dorinha
            self.assertEqual(first.mood, "feliz")
            review = {"status": "REPROVADA", "origem": "local"}
            (d / "avaliacao_qualidade.json").write_text(json.dumps(review))
            view.show_demand(demand.load(d))
            self.assertFalse(first.isVisible())
            self.assertFalse(first.running())
            self.assertEqual(view.dashboard.dorinha.mood, "atenta")
            chips = view.dashboard.hero.findChildren(CheckChip)
            self.assertNotIn("Texto revisado", [chip.text for chip in chips])
        view.close()
