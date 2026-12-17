"""Chaves de API (Gemini, DeepSeek) no Gerenciador de Credenciais do usuário do Windows."""
import ctypes
from ctypes import wintypes

TARGET = 'Dorinha/DeepSeek/API'
TARGETS = {'deepseek': TARGET, 'gemini': 'Dorinha/Gemini/API'}
_GENERIC = 1
_LOCAL_MACHINE = 2  # Persiste entre sessões, sem compartilhar com outros usuários.
_NOT_FOUND = 1168


class _Credential(ctypes.Structure):
    _fields_ = [('Flags', wintypes.DWORD), ('Type', wintypes.DWORD),
                ('TargetName', wintypes.LPWSTR), ('Comment', wintypes.LPWSTR),
                ('LastWritten', wintypes.FILETIME), ('CredentialBlobSize', wintypes.DWORD),
                ('CredentialBlob', ctypes.POINTER(ctypes.c_ubyte)), ('Persist', wintypes.DWORD),
                ('AttributeCount', wintypes.DWORD), ('Attributes', ctypes.c_void_p),
                ('TargetAlias', wintypes.LPWSTR), ('UserName', wintypes.LPWSTR)]


def _api():
    lib = ctypes.WinDLL('Advapi32.dll', use_last_error=True)
    lib.CredWriteW.argtypes = [ctypes.POINTER(_Credential), wintypes.DWORD]
    lib.CredWriteW.restype = wintypes.BOOL
    lib.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                              ctypes.POINTER(ctypes.POINTER(_Credential))]
    lib.CredReadW.restype = wintypes.BOOL
    lib.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    lib.CredDeleteW.restype = wintypes.BOOL
    lib.CredFree.argtypes = [ctypes.c_void_p]
    return lib


def target_for(provider):
    return TARGETS[provider]


def save_key(key, target=TARGET):
    data = key.encode('utf-16-le')
    if not data or len(data) > 2560:
        raise ValueError('A chave está vazia ou é longa demais.')
    blob = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    cred = _Credential(Type=_GENERIC, TargetName=target, CredentialBlobSize=len(data),
                       CredentialBlob=blob, Persist=_LOCAL_MACHINE, UserName=target.split('/')[1])
    if not _api().CredWriteW(ctypes.byref(cred), 0):
        raise ctypes.WinError(ctypes.get_last_error())


def load_key(target=TARGET):
    lib = _api()
    cred = ctypes.POINTER(_Credential)()
    if not lib.CredReadW(target, _GENERIC, 0, ctypes.byref(cred)):
        error = ctypes.get_last_error()
        if error == _NOT_FOUND:
            return ''
        raise ctypes.WinError(error)
    try:
        return ctypes.string_at(cred.contents.CredentialBlob, cred.contents.CredentialBlobSize).decode('utf-16-le')
    finally:
        lib.CredFree(cred)


def delete_key(target=TARGET):
    if not _api().CredDeleteW(target, _GENERIC, 0):
        error = ctypes.get_last_error()
        if error != _NOT_FOUND:
            raise ctypes.WinError(error)

