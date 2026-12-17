import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import model_runtime


class ModelCacheTest(unittest.TestCase):
    def setUp(self):
        model_runtime._cached = None
        model_runtime._cuda_disabled = False
        self.resolved = patch.object(model_runtime, 'model_path', side_effect=lambda name, fresh=False: name)
        self.resolved.start()
        self.addCleanup(self.resolved.stop)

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


    def test_file_that_never_opens_is_downloaded_again_once(self):
        paths, calls = [], []
        def resolve(name, fresh=False):
            paths.append(fresh)
            return 'nova' if fresh else 'antiga'
        def factory(path, **kwargs):
            calls.append(path)
            if path == 'antiga':
                raise RuntimeError("Unable to open file 'model.bin'")
            return object()
        with patch.object(model_runtime, 'cuda_available', return_value=False), \
             patch.object(model_runtime.time, 'sleep'):
            model, _, _ = model_runtime.get_model('medium', factory, resolve=resolve)
        self.assertIsNotNone(model)
        self.assertEqual(paths, [False, True])
        self.assertEqual(calls[-1], 'nova')


class ModelFolderTest(unittest.TestCase):
    def make_cache(self, root, use_links):
        import os
        snap = Path(root) / 'models--Systran--faster-whisper-tiny' / 'snapshots' / 'abc'
        blobs = Path(root) / 'models--Systran--faster-whisper-tiny' / 'blobs'
        snap.mkdir(parents=True)
        blobs.mkdir()
        for name in ('config.json', 'model.bin', 'tokenizer.json', 'vocabulary.txt'):
            blob = blobs / ('hash_' + name)
            blob.write_bytes(b'dados ' + name.encode())
            if use_links:
                os.symlink(os.path.join('..', '..', 'blobs', blob.name), snap / name)
            else:
                (snap / name).write_bytes(blob.read_bytes())

    def check(self, use_links):
        with tempfile.TemporaryDirectory() as cache, tempfile.TemporaryDirectory() as local:
            try:
                self.make_cache(cache, use_links)
            except OSError:
                self.skipTest('Este Windows não permite criar links simbólicos sem privilégio.')
            with patch('huggingface_hub.constants.HF_HUB_CACHE', cache), \
                 patch.dict(model_runtime.os.environ, {'LOCALAPPDATA': local}), \
                 patch.object(model_runtime, '_download') as download:
                path = Path(model_runtime.model_path('tiny'))
                download.assert_not_called()
                self.assertFalse((path / 'model.bin').is_symlink())
                self.assertEqual((path / 'model.bin').read_bytes(), b'dados model.bin')
                self.assertTrue((path / model_runtime.MARKER).is_file())
                self.assertEqual(model_runtime.model_path('tiny'), str(path))

    def test_reuses_cache_with_real_files(self):
        self.check(use_links=False)

    def test_reuses_cache_through_symlinks_as_real_files(self):
        self.check(use_links=True)

    def test_downloads_when_cache_is_empty_and_rejects_incomplete(self):
        with tempfile.TemporaryDirectory() as cache, tempfile.TemporaryDirectory() as local:
            with patch('huggingface_hub.constants.HF_HUB_CACHE', cache), \
                 patch.dict(model_runtime.os.environ, {'LOCALAPPDATA': local}), \
                 patch.object(model_runtime, '_download') as download:
                with self.assertRaisesRegex(RuntimeError, 'incompleto'):
                    model_runtime.model_path('tiny')
                download.assert_called_once()


class ModelChoiceTest(unittest.TestCase):
    def test_only_medium_large_and_turbo_are_offered(self):
        from dorinha_ui.main_window import MODELS, MODEL_HINTS
        self.assertEqual(MODELS, ['medium', 'large-v3', 'large-v3-turbo'])
        self.assertEqual(set(MODEL_HINTS), set(MODELS))

    def test_every_offered_model_has_a_repository(self):
        from dorinha_ui.main_window import MODELS
        self.assertEqual(model_runtime._repo('large-v3-turbo'), 'dropbox-dash/faster-whisper-large-v3-turbo')
        self.assertEqual(model_runtime._repo('large-v3'), 'Systran/faster-whisper-large-v3')
        for name in MODELS:
            self.assertIn('/', model_runtime._repo(name))


if __name__ == '__main__':
    unittest.main()



class NoConsoleDownloadTest(unittest.TestCase):
    """App empacotado sem console: sys.stderr é None e a barra do download não pode quebrar."""

    def test_download_without_console(self):
        import sys
        import huggingface_hub
        from unittest.mock import patch
        from huggingface_hub.utils import enable_progress_bars, tqdm as hf_tqdm
        enable_progress_bars()
        real = sys.stderr
        try:
            sys.stderr = None
            with tempfile.TemporaryDirectory() as tmp, \
                 patch.object(huggingface_hub, 'snapshot_download', side_effect=lambda *a, **k: hf_tqdm(total=3).close()):
                model_runtime._download('repo/modelo', Path(tmp) / 'm')
        finally:
            sys.stderr = real
