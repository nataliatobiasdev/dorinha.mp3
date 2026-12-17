import unittest
from unittest.mock import patch

import model_runtime


class ModelCacheTest(unittest.TestCase):
    def setUp(self):
        model_runtime._cached = None
        model_runtime._cuda_disabled = False

    def tearDown(self):
        model_runtime._cached = None
        model_runtime._cuda_disabled = False

    def test_retries_when_new_model_file_is_locked(self):
        calls = []
        def factory(name, **kwargs):
            calls.append(name)
            if len(calls) < 3:
                raise RuntimeError("Unable to open file 'model.bin' in model 'x'")
            return object()
        with patch.object(model_runtime, 'cuda_available', return_value=False), \
             patch.object(model_runtime.time, 'sleep') as sleep:
            model, device, _ = model_runtime.get_model('tiny', factory)
        self.assertIsNotNone(model)
        self.assertEqual((device, len(calls), sleep.call_count), ('cpu', 3, 2))

    def test_gives_up_after_repeated_open_failures(self):
        def factory(name, **kwargs):
            raise RuntimeError("Unable to open file 'model.bin'")
        with patch.object(model_runtime, 'cuda_available', return_value=False), \
             patch.object(model_runtime.time, 'sleep'):
            with self.assertRaises(RuntimeError):
                model_runtime.get_model('tiny', factory)

    def test_reuses_only_the_selected_model(self):
        calls = []
        def factory(name, **kwargs):
            calls.append((name, kwargs))
            return object()
        with patch.object(model_runtime, 'cuda_available', return_value=False):
            first, _, reused = model_runtime.get_model('small', factory)
            second, _, reused_again = model_runtime.get_model('small', factory)
            third, _, _ = model_runtime.get_model('medium', factory)
        self.assertIs(first, second)
        self.assertIsNot(first, third)
        self.assertFalse(reused)
        self.assertTrue(reused_again)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][1]['compute_type'], 'int8')

    def test_failed_gpu_falls_back_and_reuses_cpu(self):
        calls = []
        def factory(name, **kwargs):
            calls.append(kwargs['device'])
            if kwargs['device'] == 'cuda':
                raise RuntimeError('CUDA out of memory')
            return object()
        with patch.object(model_runtime, 'cuda_available', return_value=True):
            first, device, _ = model_runtime.get_model('small', factory)
            second, _, reused = model_runtime.get_model('small', factory)
        self.assertEqual(calls, ['cuda', 'cpu'])
        self.assertEqual(device, 'cpu')
        self.assertIs(first, second)
        self.assertTrue(reused)

    def test_unrelated_error_is_not_retried(self):
        def factory(name, **kwargs):
            raise RuntimeError('Falha ao baixar o modelo')
        with patch.object(model_runtime, 'cuda_available', return_value=True):
            with self.assertRaisesRegex(RuntimeError, 'baixar'):
                model_runtime.get_model('small', factory)


if __name__ == '__main__':
    unittest.main()

