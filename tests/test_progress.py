import unittest

from progress_tracker import ProgressTracker, STEPS


class FakeClock:
    def __init__(self): self.now = 0
    def __call__(self): return self.now


class ProgressTest(unittest.TestCase):
    def test_steps_skips_weights_and_monotonic_progress(self):
        events, clock = [], FakeClock()
        tracker = ProgressTracker(events.append, review=False, clock=clock)
        tracker.emit('extract', 'Extraindo')
        tracker.emit('analyze', 'Analisando')
        tracker.configure(cleanup=False, volume=False)
        tracker.skip('cleanup', 'Limpeza pulada')
        tracker.skip('volume', 'Volume pulado')
        tracker.emit('transcribe', 'Preparando')
        tracker.begin_measurement()
        clock.now = 20
        tracker.emit('transcribe', 'Transcrevendo', fraction=0.5)
        self.assertGreater(events[-1]['eta_seconds'], 0)
        tracker.skip('review', 'Revisão pulada')
        tracker.emit('document', 'Salvando')
        tracker.finish('Concluído')
        self.assertEqual(events[-1]['percent'], 100)
        self.assertEqual(events[-1]['step_statuses']['review'], 'pulado')
        self.assertEqual(events[-1]['step_statuses']['cleanup'], 'pulado')
        self.assertEqual([e['percent'] for e in events], sorted(e['percent'] for e in events))
        self.assertTrue(all(e['total_steps'] == 7 for e in events))

    def test_review_timing_is_unknown_until_observed(self):
        events, clock = [], FakeClock()
        tracker = ProgressTracker(events.append, review=True, clock=clock)
        tracker.emit('transcribe', 'Preparando')
        tracker.begin_measurement()
        clock.now = 20
        tracker.emit('transcribe', 'Transcrevendo', fraction=0.5)
        self.assertIsNone(events[-1]['eta_seconds'])
        tracker.emit('review', 'Revisando', fraction=0)
        clock.now = 40
        tracker.emit('review', 'Revisando', fraction=0.5)
        self.assertGreater(events[-1]['eta_seconds'], 0)

    def test_error_identifies_exact_step(self):
        for index, (stage, label) in enumerate(STEPS, 1):
            with self.subTest(stage=stage):
                events = []
                tracker = ProgressTracker(events.append)
                tracker.emit(stage, 'Em andamento')
                tracker.fail()
                self.assertEqual(events[-1]['status'], 'falhou')
                self.assertEqual(events[-1]['step_index'], index)
                self.assertEqual(events[-1]['stage_label'], label)


if __name__ == '__main__':
    unittest.main()

