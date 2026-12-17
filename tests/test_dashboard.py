"""Painel da demanda e animações (PySide6 offscreen)."""
import json
import math
import os
import sys
import tempfile
import unittest
import wave
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['DORINHA_REDUCED_MOTION'] = '0'
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication  # noqa: E402

from dorinha_ui import apply_theme, demand, metrics  # noqa: E402
from dorinha_ui.widgets.dashboard import Dashboard  # noqa: E402
from dorinha_ui.widgets.demand_view import DemandView  # noqa: E402
from dorinha_ui.widgets.playground import Playground  # noqa: E402
from dorinha_ui.widgets.thinking import ResultDorinha, ThinkingDorinha  # noqa: E402

APP = QApplication.instance() or QApplication([])
apply_theme(APP)


def finished_demand(root, review=True, minutes=4):
    d = Path(root) / 'palestra_ok'
    d.mkdir()
    with wave.open(str(d / 'audio_original.wav'), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b'\0\0' * 16000 * 60 * minutes)
    (d / 'demanda.json').write_text(json.dumps({'video_original': 'C:/v/palestra.mp4', 'revisao_ia': review,
                                                'modelo_whisper': 'medium', 'tratamento_audio': 'auto'}), encoding='utf-8')
    (d / 'transcricao.txt').write_text('Olá, turma. ' * 150, encoding='utf-8')   # 300 palavras
    (d / 'transcricao.docx').write_bytes(b'x')
    with (d / 'segmentos.jsonl').open('w', encoding='utf-8') as fh:
        for minute in range(minutes):
            lp = -1.5 if minute == minutes - 1 else -0.3     # último minuto com confiança baixa
            for start in (0, 30):
                fh.write(json.dumps({'inicio': minute * 60 + start, 'fim': minute * 60 + start + 25, 'texto': 'x',
                                     'avg_logprob': lp, 'no_speech_prob': 0.1}) + '\n')
    (d / 'confianca_transcricao.json').write_text(json.dumps({'cobertura_fala': 0.97, 'fala_detectada_segundos': 200,
                                                              'avisos': []}), encoding='utf-8')
    (d / 'tempos_processamento.json').write_text(json.dumps({
        'status': 'concluido', 'duracao_total_segundos': 300,
        'etapas_segundos': {'extract': 5, 'analyze': 3, 'cleanup': 0.2, 'transcribe': 120, 'review': 20, 'document': 0.1},
        'detalhes': {'dispositivo': 'cpu', 'modelo': 'medium', 'tratamento_audio': 'auto'}}), encoding='utf-8')
    (d / 'diagnostico_audio.json').write_text(json.dumps({
        'lufs_integrado': -21.0, 'problemas': ['volume_baixo', 'abafada'],
        'tratamentos': ['Passa-altas em 70 Hz: remove ruído grave.']}), encoding='utf-8')
    if review:
        (d / 'avaliacao_qualidade.json').write_text(json.dumps({
            'status': 'APROVADA_COM_RESSALVAS', 'score_coesao': '7,5', 'provedor': 'gemini', 'modelo': 'gemini-x',
            'trechos_atencao': [{'trecho': f'trecho {i}', 'motivo': 'nome próprio'} for i in range(5)]}), encoding='utf-8')
    return d


class MetricsTest(unittest.TestCase):
    def test_reads_everything_already_recorded(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = metrics.load(finished_demand(tmp))
            self.assertTrue(m.finished)
            self.assertAlmostEqual(m.audio_seconds, 240)
            self.assertEqual(m.words, 300)
            self.assertAlmostEqual(m.words_per_minute, 90)           # 300 palavras em 200 s de fala
            self.assertAlmostEqual(m.transcribe_speed, 2.0)          # 240 s de áudio em 120 s
            self.assertEqual(len(m.timeline), 4)
            self.assertAlmostEqual(m.timeline[0][1], math.exp(-0.3))
            self.assertEqual(m.low_minutes, [180])
            self.assertEqual([s[0] for s in m.stages], ['extract', 'analyze', 'cleanup', 'transcribe', 'review', 'document'])
            self.assertEqual(m.problems, ['Volume baixo', 'Voz abafada'])
            self.assertEqual(m.treatments, ['Passa-altas em 70 Hz'])
            self.assertEqual((m.review_score, m.review_provider, len(m.attention)), (7.5, 'Gemini', 5))
            self.assertEqual((m.device, m.audio_mode), ('CPU', 'Automático'))

    def test_empty_or_failed_folder_has_no_panel(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(metrics.load(tmp).empty)
            self.assertFalse(metrics.load(tmp).finished)
            d = finished_demand(tmp)
            timing = json.loads((d / 'tempos_processamento.json').read_text(encoding='utf-8'))
            timing['status'] = 'falhou'
            (d / 'tempos_processamento.json').write_text(json.dumps(timing), encoding='utf-8')
            self.assertFalse(metrics.load(d).finished)

    def test_formatting(self):
        self.assertEqual(metrics.clock(2205), '36:45')
        self.assertEqual(metrics.clock(3735), '1:02:15')
        self.assertEqual(metrics.friendly(48), '48 s')
        self.assertEqual(metrics.friendly(2095), '34 min 55 s')
        self.assertEqual(metrics.thousands(4947), '4.947')
        self.assertEqual(metrics.decimal(1.18), '1,2')


class DashboardTest(unittest.TestCase):
    def labels(self, widget):
        from PySide6.QtWidgets import QLabel
        return ' '.join(l.text() for l in widget.findChildren(QLabel))

    def test_full_dashboard_celebrates_and_flags_minutes(self):
        with tempfile.TemporaryDirectory() as tmp:
            dash = Dashboard(metrics.load(finished_demand(tmp)))
            text = self.labels(dash)
            self.assertIn('MISSÃO CUMPRIDA', text)
            self.assertIn('4 min de fala viraram 300 palavras', text)
            self.assertIn('1 min pedem uma ouvida', text)
            self.assertIn('Revisado com Gemini', text)
            self.assertIn('E mais 2 no documento', text)
            from dorinha_ui.widgets.dashboard import CheckChip
            self.assertIn('Texto revisado', [c.text for c in dash.findChildren(CheckChip)])

    def test_without_review_or_timeline_still_builds(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = finished_demand(tmp, review=False)
            (d / 'segmentos.jsonl').unlink()
            dash = Dashboard(metrics.load(d))
            from dorinha_ui.widgets.dashboard import CheckChip, ConfidenceChart
            self.assertEqual(dash.findChildren(ConfidenceChart), [])
            self.assertNotIn('Texto revisado', [c.text for c in dash.findChildren(CheckChip)])
            self.assertNotIn('Revisado com', self.labels(dash))

    def test_demand_view_shows_panel_only_when_finished(self):
        with tempfile.TemporaryDirectory() as tmp:
            view = DemandView()
            view.show_demand(demand.load(finished_demand(tmp)))
            self.assertIsNotNone(view.dashboard)
            other = Path(tmp) / 'sem_tempos'
            other.mkdir()
            (other / 'demanda.json').write_text(json.dumps({'video_original': 'C:/v/a.mp4'}), encoding='utf-8')
            view.show_demand(demand.load(other))
            self.assertIsNone(view.dashboard)


class PlaygroundTest(unittest.TestCase):
    def test_thinking_face_runs_and_stops_without_text(self):
        from PySide6.QtWidgets import QLabel
        pg = Playground()
        pg.show()
        pg.start()
        if pg.dorinha.animated:
            self.assertTrue(pg.dorinha.running())
        self.assertEqual(pg.findChildren(QLabel), [])        # sem frases
        pg.stop()
        self.assertFalse(pg.dorinha.running())
        pg.close()

    def test_expressions_cycle(self):
        d = ThinkingDorinha(320)
        seen = [d.pose(t)['expression'] for t in (0.5, 4.0, 7.5, 11.0, 14.0)]
        self.assertEqual(seen[:4], ['pensativa', 'curiosa', 'feliz', 'concentrada'])
        self.assertEqual(seen[4], 'pensativa')                # volta ao começo
        self.assertNotIn('emojis', d.pose(1.0))               # progresso sem emojis
        self.assertFalse(d.grab().isNull())

    def test_result_faces(self):
        ok, bad = ResultDorinha(True), ResultDorinha(False)
        self.assertEqual(ok.pose(0)['expression'], 'feliz')
        self.assertEqual(bad.pose(0)['expression'], 'triste')
        self.assertNotIn('badge', ok.pose(0))                 # só a carinha, sem emojis
        self.assertFalse(bad.grab().isNull())


class ErrorSummaryTest(unittest.TestCase):
    def _folder(self, tmp, status, error):
        folder = Path(tmp)
        (folder / 'tempos_processamento.json').write_text(json.dumps({'status': status}), encoding='utf-8')
        if error is not None:
            (folder / 'erro.txt').write_text('Traceback (most recent call last):\n  File "x.py"\n' + error, encoding='utf-8')
        return folder

    def test_error_shows_sad_dorinha(self):
        from dorinha_ui.widgets.dashboard import ErrorSummary
        with tempfile.TemporaryDirectory() as tmp:
            m = metrics.load(self._folder(tmp, 'falhou', "AttributeError: 'NoneType' object has no attribute 'write'"))
            self.assertTrue(m.failed)
            self.assertIn('NoneType', m.error)
            card = ErrorSummary(m)
            self.assertEqual(card.dorinha.pose(0)['expression'], 'triste')

    def test_interruption_is_not_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(metrics.load(self._folder(tmp, 'interrompido', None)).failed)
        with tempfile.TemporaryDirectory() as tmp:   # demandas antigas gravavam a interrupção em erro.txt
            m = metrics.load(self._folder(tmp, 'falhou', 'ui_main.JobCancelled'))
            self.assertFalse(m.failed)
            self.assertEqual(m.status, 'interrompido')


if __name__ == '__main__':
    unittest.main()
