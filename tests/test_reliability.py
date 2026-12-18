"""End-to-end regression cases with local WAV files. No network, secrets or user data."""
import json
import os
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock
import wave

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from docx import Document
from PySide6.QtWidgets import QApplication
import adaptive_audio
import audio_probe
from dorinha_ui import demand, metrics
from dorinha_ui.widgets.dashboard import Dashboard
from dorinha_ui.widgets.demand_view import DemandView
from job_control import JobCancelled, cancellation_scope
import model_runtime
import pipeline
import quality_gate
import recycle
import ui_main
import updater

APP = QApplication.instance() or QApplication([])
SENTENCE = 'Obrigado por assistir. A prova será amanhã.'


class SyntheticModel:
    def transcribe(self, path, **options):
        with wave.open(str(path)) as f:
            assert f.getnframes()
        items = [SimpleNamespace(text=text, start=i*2, end=i*2+1, avg_logprob=-.18, no_speech_prob=.05)
                 for i, text in enumerate(('Começamos a aula.', SENTENCE, 'Até logo.'))]
        return iter(items), SimpleNamespace(duration_after_vad=4)


class Reliability(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / 'aula.wav'
        with wave.open(str(self.source), 'wb') as f:
            f.setparams((1, 2, 16000, 0, 'NONE', ''))
            f.writeframes(b'\0\0' * 16000 * 8)
        model = patch.object(model_runtime, 'get_model', return_value=(SyntheticModel(), 'cpu', True))
        model.start()
        self.addCleanup(model.stop)
        ask = patch.object(quality_gate, '_ask', side_effect=AssertionError('Unexpected network request'))
        self.ask = ask.start()
        self.addCleanup(ask.stop)

    def job(self, mode='off', review=False):
        return pipeline.run_job(self.source, self.root, '', 'medium', lambda _: None, review=review, audio_mode=mode)

    def test_local_word_and_timestamps_keep_real_speech(self):
        job = self.job()
        for name in ('transcricao.txt', 'transcricao_com_tempos.txt', 'transcricao_original.txt'):
            self.assertIn(SENTENCE, (job / name).read_text(encoding='utf8'))
        text = '\n'.join(p.text for p in Document(job / 'transcricao.docx').paragraphs)
        self.assertEqual(text.count(SENTENCE), 2)
        self.assertIn('Áudio original', Dashboard._achievements(metrics.load(job)))
        self.assertEqual(len(list((job / 'amostras').glob('*.wav'))), 1)
        self.assertEqual(demand.recent(self.root)[0].folder, job)
        self.assertFalse(demand.recent(self.root, hidden={demand.path_key(job)}))

    def test_local_warning_retains_stock_phrase(self):
        import text_normalizer
        sample = [{'texto': 'Obrigado por assistir.'}]
        self.assertTrue(quality_gate.local_flags('x', sample)['avisos'])
        self.assertEqual(text_normalizer.normalize_segments(sample), sample[0]['texto'])

    def test_cancel_during_comparison_is_terminal_and_persistent(self):
        worker = ui_main.JobWorker(dict(file=str(self.source), out_dir=str(self.root), api_key='',
                                       model='medium', review=True, audio_mode='testar'))
        signals = []
        def stop(event):
            if 'Testando' in event['detail_message']:
                worker.request_cancel()
        worker.progress.connect(stop)
        worker.done.connect(lambda _: signals.append('done'))
        worker.cancelled.connect(lambda: signals.append('cancelled'))
        worker.run()
        self.assertEqual(signals, ['cancelled'])
        self.ask.assert_not_called()
        job = demand.recent(self.root)[0]
        self.assertEqual(metrics.load(job.folder).status, 'interrompido')
        view = DemandView()
        view.show_demand(job)
        self.assertEqual(view.kicker.text(), 'INTERROMPIDA')

    def test_probe_failure_explains_automatic_fallback(self):
        with patch.object(audio_probe, 'choose', side_effect=RuntimeError('private path')):
            job = self.job('testar')
        m = metrics.load(job)
        self.assertEqual(m.audio_mode, 'Automático')
        self.assertTrue(any('comparar' in x for x in m.warnings))
        self.assertNotIn('private path', (job/'diagnostico_audio.json').read_text(encoding='utf8'))

    def test_no_new_request_after_stop(self):
        session = Mock()
        event = threading.Event()
        event.set()
        with cancellation_scope(event), self.assertRaises(JobCancelled):
            quality_gate._post(session, 'gemini', '', lambda *_: None)
        session.post.assert_not_called()

    def test_cancel_during_backoff(self):
        event = threading.Event()
        def progress(e):
            if 'pausa' in e['action']:
                event.set()
        self.ask.side_effect = lambda *args: args[-1](65, 1)
        with cancellation_scope(event), self.assertRaises(JobCancelled):
            quality_gate.normalize('teste', '', progress, {})
        self.ask.assert_called_once()

    def test_incomplete_review_preserves_context_numbers_and_negations(self):
        for original, reply in [('Este é o início de uma fala sobre fotografia. ' * 160, 'Ok.'),
                                ('A prova não foi cancelada.', 'A prova foi cancelada.'),
                                ('São 10 exercícios.', 'São 15 exercícios.')]:
            self.ask.side_effect = None
            self.ask.return_value = (json.dumps({'status':'APROVADA','score_coesao':10,
                                                 'texto_normalizado':reply}), True)
            result = quality_gate.normalize(original, '', lambda _: None, {})
            self.assertEqual(result['blocos_incompletos'], [1])
            self.assertEqual(result['status'], 'REPROVADA')
            self.assertEqual(result['texto_normalizado'], original.strip())
            self.assertIsNone(result['score_coesao'])

    def test_incomplete_review_is_never_presented_as_a_completed_review(self):
        self.ask.side_effect = None
        self.ask.return_value = (json.dumps({'status':'APROVADA', 'score_coesao':10,
                                             'texto_normalizado':'Ok.'}), True)
        job = self.job(review=True)
        stats = metrics.load(job)
        self.assertTrue(stats.incomplete_review)
        self.assertNotIn('Texto revisado', Dashboard._achievements(stats))
        self.assertNotIn('Revisão incompleta', Dashboard._achievements(stats))
        self.assertIn('Texto com revisão parcial', [f.label for f in demand.load(job).files])
        doc = Document(job / 'transcricao.docx')
        self.assertIn('Texto com revisão parcial', [p.text for p in doc.paragraphs])
        self.assertIn(SENTENCE, (job / 'texto_normalizado.txt').read_text(encoding='utf8'))

    def test_invalid_response_does_not_leak_and_local_document_survives(self):
        self.ask.side_effect = None
        self.ask.return_value = ('private-marker', True)
        job = self.job(review=True)
        self.assertFalse((job/'erro.txt').exists())
        self.assertNotIn('private-marker', (job/'avaliacao_qualidade.json').read_text(encoding='utf8'))
        self.assertTrue(Document(job/'transcricao.docx').paragraphs)

    def test_retry_review_uses_saved_text_without_retranscribing(self):
        self.ask.side_effect = quality_gate.ReviewUnavailable('Gemini indisponível. Tente novamente mais tarde.')
        job = self.job(review=True)
        original = (job / 'transcricao_original.txt').read_bytes()
        self.ask.side_effect = None
        text = (job / 'transcricao.txt').read_text(encoding='utf8')
        self.ask.return_value = (json.dumps({'status': 'APROVADA', 'score_coesao': 9,
                                             'texto_normalizado': text}), True)
        with patch.object(model_runtime, 'get_model', side_effect=AssertionError('Não deve transcrever')), \
             patch.object(adaptive_audio, 'extract', side_effect=AssertionError('Não deve extrair áudio')):
            result = pipeline.retry_review(job, 'key', 'gemini', None, lambda _: None)
        self.assertEqual(result, job)
        self.assertEqual((job / 'transcricao_original.txt').read_bytes(), original)
        self.assertIn(metrics.load(job).review_status, ('APROVADA', 'APROVADA_COM_RESSALVAS'))
        self.assertIn(SENTENCE, (job / 'texto_normalizado.txt').read_text(encoding='utf8'))

    def test_retry_failure_remains_available(self):
        self.ask.side_effect = quality_gate.ReviewUnavailable('Gemini indisponível. Tente novamente mais tarde.')
        job = self.job(review=True)
        before = (job / 'transcricao.docx').read_bytes()
        pipeline.retry_review(job, 'key', 'gemini', None, lambda _: None)
        self.assertEqual((job / 'transcricao.docx').read_bytes(), before)
        view = DemandView()
        view.show_demand(demand.load(job))
        self.assertFalse(view.retry_review.isHidden())
        self.assertEqual(view.quality.text(), 'Revisão indisponível')

    def test_legacy_503_explains_review_and_offers_retry(self):
        job = self.job()
        manifest = json.loads((job / 'demanda.json').read_text(encoding='utf8'))
        manifest['revisao_ia'] = True
        (job / 'demanda.json').write_text(json.dumps(manifest), encoding='utf8')
        timing = json.loads((job / 'tempos_processamento.json').read_text(encoding='utf8'))
        timing['status'] = 'falhou'
        (job / 'tempos_processamento.json').write_text(json.dumps(timing), encoding='utf8')
        (job / 'erro.txt').write_text('requests.exceptions.HTTPError: 503 Server Error for url: https://generativelanguage.googleapis.com/test', encoding='utf8')
        stats = metrics.load(job)
        self.assertEqual(stats.review_status, 'REVISAO_INDISPONIVEL')
        self.assertIn('Gemini', stats.error)
        self.assertNotIn('HTTPError', stats.error)
        view = DemandView()
        view.show_demand(demand.load(job))
        self.assertFalse(view.retry_review.isHidden())
        self.assertIn('Transcrição salva', [label.text() for label in view.dashboard.findChildren(__import__('PySide6.QtWidgets', fromlist=['QLabel']).QLabel)])

    def test_retry_local_rejection_does_not_call_provider(self):
        self.ask.side_effect = quality_gate.ReviewUnavailable('Gemini indisponível.')
        job = self.job(review=True)
        self.ask.reset_mock()
        with patch.object(quality_gate, 'local_rejection', return_value='Confira a gravação.'):
            pipeline.retry_review(job, 'key', 'gemini', None, lambda _: None)
        self.ask.assert_not_called()
        self.assertEqual(metrics.load(job).review_status, 'REVISAO_INDISPONIVEL')
        self.assertIn('não foi enviada', demand.load(job).quality_note)

    def test_503_preserves_transcript_and_marks_review_unavailable(self):
        self.ask.side_effect = quality_gate.ReviewUnavailable(
            'O Gemini está temporariamente indisponível. A transcrição foi salva sem revisão com IA.')
        job = self.job(review=True)
        stats = metrics.load(job)
        self.assertTrue(stats.finished)
        self.assertEqual(stats.review_status, 'REVISAO_INDISPONIVEL')
        self.assertFalse((job / 'texto_normalizado.txt').exists())
        self.assertIn(SENTENCE, (job / 'transcricao.txt').read_text(encoding='utf8'))
        self.assertIn('sem revisão com IA', '\n'.join(p.text for p in Document(job / 'transcricao.docx').paragraphs))
        self.assertNotIn('Texto revisado', Dashboard._achievements(stats))
        view = DemandView()
        view.show_demand(demand.load(job), finished_now=True)
        self.assertEqual(view.quality.text(), 'Revisão indisponível')
        self.assertIn('temporariamente indisponível', view.banner.text())
        self.assertEqual(view.dashboard.dorinha.mood, 'atenta')
        self.assertFalse((job / 'erro.txt').exists())

    def test_corrupt_second_save_preserves_first_document(self):
        target = self.root/'test.docx'
        Document().save(target)
        before = target.read_bytes()
        with patch('docx.document.Document.save', lambda self, path: path.write_bytes(b'bad')):
            with self.assertRaises(Exception):
                pipeline.save_document(target, self.source, 'Texto.', [], {'avisos': []}, {})
        self.assertEqual(target.read_bytes(), before)
        self.assertFalse(list(self.root.glob('.dorinha-*')))

    def test_bad_encoding_leaves_demand_readable(self):
        (self.root/'transcricao.txt').write_bytes(b'\xc3')
        (self.root/'segmentos.jsonl').write_bytes(b'{"texto":"\xc3')
        self.assertEqual(len(metrics.load(self.root).warnings), 2)
        DemandView().show_demand(demand.load(self.root))

    def test_coverage_and_crossing_minutes(self):
        segs = [dict(inicio=0, fim=8), dict(inicio=6, fim=10)]
        self.assertIsNone(quality_gate.local_flags('x', segs, 6)['cobertura_fala'])
        self.assertEqual(quality_gate.local_flags('x', segs, 20)['cobertura_fala'], .5)
        timeline, _ = metrics.confidence_timeline([dict(inicio=59, fim=70, avg_logprob=-.5)])
        self.assertEqual([t for t, _ in timeline], [0, 60])
        dashboard = Dashboard(metrics.Metrics(words=50, warnings=['Confira a fala.']))
        self.assertEqual(dashboard.dorinha.mood, 'atenta')

    def test_refuse_unsafe_or_replaced_demands(self):
        folder = self.root/'d'
        folder.mkdir()
        (folder/'demanda.json').write_text('{}')
        self.assertFalse(demand.recent(self.root))
        with self.assertRaises(OSError):
            recycle.verify(folder, self.root)
        meta = {'video_original': 'test.wav', 'revisao_ia': False}
        (folder/'demanda.json').write_text(json.dumps(meta))
        (folder/'transcricao.docx').write_bytes(b'x')
        identity = recycle.verify(folder, self.root)
        with self.assertRaises(OSError):
            recycle.verify(folder, self.root.parent)
        with patch.object(recycle, '_redirected', return_value=True), self.assertRaises(OSError):
            recycle.verify(folder, self.root)
        with patch.object(recycle, '_recycle') as move:
            (folder/'demanda.json').write_text(json.dumps(dict(meta, video_original='novo.wav')))
            with self.assertRaises(OSError):
                recycle.to_recycle_bin(folder, self.root, identity)
            (folder/'personal.txt').write_bytes(b'x')
            with self.assertRaises(OSError):
                recycle.verify(folder, self.root)
            move.assert_not_called()

    def test_failed_repair_retains_previous_model(self):
        old = self.root/'medium'
        old.mkdir()
        (old/'model.bin').write_bytes(b'previous')
        with patch.object(model_runtime, 'models_dir', return_value=self.root), \
             patch.object(model_runtime, '_download', side_effect=OSError('offline')), self.assertRaises(OSError):
            model_runtime.model_path('medium', fresh=True)
        self.assertEqual((old/'model.bin').read_bytes(), b'previous')

    def test_frozen_app_ignores_test_api(self):
        import sys
        with patch.object(sys, 'frozen', True, create=True), patch.dict(os.environ, {updater.API_OVERRIDE:'http://localhost'}):
            self.assertTrue(updater.api_url().startswith('https://api.github.com/'))
            self.assertFalse(updater._allowed_download('http://localhost/fake'))
