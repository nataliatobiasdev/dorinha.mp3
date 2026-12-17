"""Seleção de dispositivo, pasta própria de modelos e cache limitado a um único modelo Whisper.

Os modelos ficam em %LOCALAPPDATA%\\Dorinha\\modelos como arquivos comuns. O cache do Hugging Face
guarda o model.bin como link simbólico, e no aplicativo instalado o CTranslate2 às vezes não
consegue abrir esse link ("Unable to open file 'model.bin'").
"""
import ctypes
import os
import shutil
import threading
from job_control import checkpoint, pause
from pathlib import Path

MODEL_FILES = ('config.json', 'preprocessor_config.json', 'model.bin', 'tokenizer.json',
               'vocabulary.txt', 'vocabulary.json')
REQUIRED = ('config.json', 'model.bin', 'tokenizer.json')
MARKER = 'dorinha_modelo_completo.txt'

_lock = threading.Lock()
_cached = None
_cuda_disabled = False


def cuda_available():
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() < 1:
            return False
        if 'float16' not in ctranslate2.get_supported_compute_types('cuda'):
            return False
        # No Windows, falhas de carregamento de cuDNN podem encerrar o processo
        # nativo. Verifica dependências antes de selecionar a GPU.
        if os.name == 'nt':
            for dll in ('cublas64_12.dll', 'cublasLt64_12.dll', 'cudnn64_9.dll', 'cudnn_ops64_9.dll', 'cudnn_cnn64_9.dll'):
                ctypes.WinDLL(dll)
        return True
    except (ImportError, OSError, RuntimeError, ValueError):
        return False


def cuda_error(exc):
    message = str(exc).lower()
    return any(marker in message for marker in ('cuda', 'cudnn', 'cublas', 'out of memory', 'gpu'))


def models_dir():
    base = os.environ.get('LOCALAPPDATA') or str(Path.home() / 'AppData' / 'Local')
    return Path(base) / 'Dorinha' / 'modelos'


# O repositório do turbo mudou de dono no Hugging Face; o endereço antigo só redireciona.
REPOS = {'large-v3-turbo': 'dropbox-dash/faster-whisper-large-v3-turbo'}


def _repo(name):
    from faster_whisper.utils import _MODELS
    return name if '/' in name else REPOS.get(name) or _MODELS[name]


def _complete(folder):
    return (folder / MARKER).is_file() and all((folder / f).is_file() and (folder / f).stat().st_size > 0 for f in REQUIRED)


def _place(source, target):
    """Hardlink (sem ocupar espaço extra) ou cópia de um arquivo real."""
    try:
        os.link(source, target)
    except OSError:
        shutil.copyfile(source, target)


def _from_hf_cache(repo, target):
    """Reaproveita um modelo já baixado no cache do Hugging Face, sem passar pelos links simbólicos."""
    try:
        from huggingface_hub.constants import HF_HUB_CACHE
    except ImportError:
        return False
    snapshots = Path(HF_HUB_CACHE) / ('models--' + repo.replace('/', '--')) / 'snapshots'
    if not snapshots.is_dir():
        return False
    for snap in sorted(snapshots.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        found = {}
        for name in MODEL_FILES:
            entry = snap / name
            if not os.path.lexists(entry):
                continue
            real = entry
            if entry.is_symlink():
                # Resolve o link manualmente: o alvo é sempre um arquivo comum em blobs/.
                real = (entry.parent / os.readlink(entry)).resolve(strict=False)
                if not real.is_file():
                    real = snap.parent.parent / 'blobs' / Path(os.readlink(entry)).name
            if real.is_file() and real.stat().st_size > 0:
                found[name] = real
        if all(n in found for n in REQUIRED):
            target.mkdir(parents=True, exist_ok=True)
            for name, real in found.items():
                if (target / name).exists():
                    (target / name).unlink()
                _place(real, target / name)
            return True
    return False


def _download(repo, target):
    import huggingface_hub
    from huggingface_hub.utils import disable_progress_bars
    disable_progress_bars()   # sem console no app empacotado: a barra de texto não tem onde ser escrita
    target.mkdir(parents=True, exist_ok=True)
    huggingface_hub.snapshot_download(repo, local_dir=str(target),
                                      allow_patterns=['config.json', 'preprocessor_config.json', 'model.bin',
                                                      'tokenizer.json', 'vocabulary.*'])


def model_path(name, fresh=False):
    """Stage repairs separately and restore the previous folder if publication fails."""
    from tempfile import TemporaryDirectory
    from filelock import FileLock
    target = models_dir() / name.replace('/', '--')
    target.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(str(target) + '.lock', timeout=60):
        checkpoint()
        backup = target.with_name(target.name + '.previous')
        if not target.exists() and backup.exists():
            backup.rename(target)
        if not fresh and _complete(target):
            return str(target)
        repo = _repo(name)
        with TemporaryDirectory(dir=target.parent, prefix='.preparando-') as tmp:
            staged = Path(tmp) / 'model'
            if fresh or not _from_hf_cache(repo, staged):
                checkpoint()
                _download(repo, staged)
            checkpoint()
            missing = [f for f in REQUIRED if not (staged / f).is_file() or not (staged / f).stat().st_size]
            if missing:
                raise RuntimeError('O download do modelo ficou incompleto (' + ', '.join(missing) + '). '
                                   'Confira a internet e tente de novo.')
            (staged / MARKER).write_text(repo, encoding='utf-8')
            if backup.exists():
                shutil.rmtree(backup)
            if target.exists():
                target.rename(backup)
            try:
                staged.rename(target)
            except OSError:
                if backup.exists():
                    backup.rename(target)
                raise
        if backup.exists():
            shutil.rmtree(backup, ignore_errors=True)
    return str(target)


def _create(factory, name, device, compute_type, attempts=4, wait=3.0):
    # Logo após o download, o antivírus do Windows pode segurar o model.bin por
    # alguns segundos e o CTranslate2 falha com "Unable to open file". Tenta de novo.
    for attempt in range(attempts):
        try:
            checkpoint()
            return factory(name, device=device, compute_type=compute_type)
        except Exception as exc:
            if 'unable to open file' not in str(exc).lower() or attempt == attempts - 1:
                raise
            pause(wait)


def _load(factory, name, device, compute_type, resolve):
    try:
        return _create(factory, resolve(name), device, compute_type)
    except Exception as exc:
        if 'unable to open file' not in str(exc).lower():
            raise
        # O arquivo existe mas não abre: pode estar corrompido. Baixa o modelo de novo, uma vez.
        try:
            path = resolve(name, fresh=True)
        except TypeError:
            raise exc
        return _create(factory, path, device, compute_type)


def get_model(name, factory, force_cpu=False, resolve=None):
    global _cached, _cuda_disabled
    resolve = resolve or model_path
    with _lock:
        device = 'cpu' if force_cpu or _cuda_disabled or not cuda_available() else 'cuda'
        if _cached and _cached['name'] == name and _cached['device'] == device and _cached['factory'] is factory:
            return _cached['model'], device, True
        # Limita o cache para não manter vários modelos grandes na memória.
        _cached = None
        try:
            instance = _load(factory, name, device, 'float16' if device == 'cuda' else 'int8', resolve)
        except Exception as exc:
            if device != 'cuda' or not cuda_error(exc):
                raise
            _cuda_disabled = True
            device = 'cpu'
            instance = _load(factory, name, 'cpu', 'int8', resolve)
        _cached = {'name': name, 'device': device, 'factory': factory, 'model': instance}
        return instance, device, False


def clear_model():
    global _cached
    with _lock:
        _cached = None


def disable_cuda():
    global _cuda_disabled, _cached
    with _lock:
        _cuda_disabled = True
        _cached = None

