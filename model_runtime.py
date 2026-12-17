"""Seleção de dispositivo e cache limitado a um único modelo Whisper."""
import ctypes
import os
import threading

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


def get_model(name, factory, force_cpu=False):
    global _cached, _cuda_disabled
    with _lock:
        device = 'cpu' if force_cpu or _cuda_disabled or not cuda_available() else 'cuda'
        if _cached and _cached['name'] == name and _cached['device'] == device and _cached['factory'] is factory:
            return _cached['model'], device, True
        # Limita o cache para não manter vários modelos grandes na memória.
        _cached = None
        try:
            instance = factory(name, device=device, compute_type='float16' if device == 'cuda' else 'int8')
        except Exception as exc:
            if device != 'cuda' or not cuda_error(exc):
                raise
            _cuda_disabled = True
            device = 'cpu'
            instance = factory(name, device='cpu', compute_type='int8')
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

