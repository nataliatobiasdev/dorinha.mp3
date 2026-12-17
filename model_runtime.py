"""Seleção de dispositivo e cache limitado a um único modelo Whisper."""
import ctypes
import os
import threading
import time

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


def _create(factory, name, device, compute_type, attempts=4, wait=3.0):
    # Logo após o download, o antivírus do Windows pode segurar o model.bin por
    # alguns segundos e o CTranslate2 falha com "Unable to open file". Tenta de novo.
    for attempt in range(attempts):
        try:
            return factory(name, device=device, compute_type=compute_type)
        except Exception as exc:
            if 'unable to open file' not in str(exc).lower() or attempt == attempts - 1:
                raise
            time.sleep(wait)


def get_model(name, factory, force_cpu=False):
    global _cached, _cuda_disabled
    with _lock:
        device = 'cpu' if force_cpu or _cuda_disabled or not cuda_available() else 'cuda'
        if _cached and _cached['name'] == name and _cached['device'] == device and _cached['factory'] is factory:
            return _cached['model'], device, True
        # Limita o cache para não manter vários modelos grandes na memória.
        _cached = None
        try:
            instance = _create(factory, name, device, 'float16' if device == 'cuda' else 'int8')
        except Exception as exc:
            if device != 'cuda' or not cuda_error(exc):
                raise
            _cuda_disabled = True
            device = 'cpu'
            instance = _create(factory, name, 'cpu', 'int8')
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

