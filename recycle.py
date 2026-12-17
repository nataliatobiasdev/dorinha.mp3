"""Envia uma pasta para a Lixeira do Windows (recuperável), nunca apaga de vez."""
import ctypes
import sys
from ctypes import wintypes
from pathlib import Path

_FO_DELETE = 3
_FOF_SILENT, _FOF_NOCONFIRMATION, _FOF_ALLOWUNDO, _FOF_NOERRORUI = 0x4, 0x10, 0x40, 0x400


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [('hwnd', wintypes.HWND), ('wFunc', ctypes.c_uint), ('pFrom', wintypes.LPCWSTR),
                ('pTo', wintypes.LPCWSTR), ('fFlags', ctypes.c_ushort), ('fAnyOperationsAborted', wintypes.BOOL),
                ('hNameMappings', ctypes.c_void_p), ('lpszProgressTitle', wintypes.LPCWSTR)]


def to_recycle_bin(path):
    path = Path(path).resolve()
    if not path.exists():
        raise FileNotFoundError(f'A pasta não existe mais: {path}')
    if sys.platform != 'win32':
        raise OSError('A Lixeira só está disponível no Windows.')
    op = _SHFILEOPSTRUCTW(wFunc=_FO_DELETE, pFrom=str(path) + '\0\0',
                          fFlags=_FOF_ALLOWUNDO | _FOF_NOCONFIRMATION | _FOF_SILENT | _FOF_NOERRORUI)
    result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if result or op.fAnyOperationsAborted or path.exists():
        raise OSError(f'O Windows não conseguiu mover a pasta para a Lixeira (código {result}). '
                      'Feche arquivos dessa demanda que estejam abertos e tente de novo.')
