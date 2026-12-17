"""Atualização da Dorinha pela última release do GitHub.

Fluxo: latest() consulta a release mais recente, newer() compara com a versão instalada,
download() baixa o instalador e confere tamanho e SHA-256, install() abre o instalador em modo
silencioso (ele fecha a Dorinha, atualiza e abre de novo). Nada aqui envia dados da pessoa:
só uma consulta pública ao GitHub, identificada como "Dorinha/<versão>".
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import requests
import sys
from job_control import save_text

REPO = 'nataliatobiasdev/dorinha.mp3'
ASSET = 'Dorinha-Instalador.exe'
CHECK_EVERY = 24 * 3600
# Só para testes de desenvolvimento: aponta a consulta para outro endereço (ex.: servidor local).
API_OVERRIDE = 'DORINHA_UPDATE_API'
SILENT_ARGS = ['/SILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/CLOSEAPPLICATIONS']


class UpdateError(Exception):
    """Mensagem pronta para mostrar à pessoa."""


@dataclass
class Release:
    version: tuple[int, ...]
    tag: str
    notes: str
    url: str
    size: int
    sha256: str
    page: str

    @property
    def label(self) -> str:
        return '.'.join(map(str, self.version))


def parse_version(text: str | None) -> tuple[int, ...] | None:
    """'v0.3.4' ou '0.3.4' → (0, 3, 4). Outros formatos → None."""
    match = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)', (text or '').strip())
    return tuple(int(x) for x in match.groups()) if match else None


def newer(release: Release | None, current: str) -> bool:
    mine = parse_version(current)
    return bool(release and mine and release.version > mine)


def _development_api():
    return None if getattr(sys, 'frozen', False) else os.environ.get(API_OVERRIDE)


def api_url() -> str:
    return _development_api() or f'https://api.github.com/repos/{REPO}/releases/latest'


def _allowed_download(url: str) -> bool:
    if _development_api():
        return url.startswith(('http://127.0.0.1', 'http://localhost', 'https://'))
    return url.startswith(f'https://github.com/{REPO}/releases/download/')


def parse_release(data: dict) -> Release:
    version = parse_version(data.get('tag_name'))
    if not version:
        raise UpdateError('A versão mais recente no GitHub tem um nome inesperado.')
    asset = next((a for a in data.get('assets') or [] if isinstance(a, dict) and a.get('name') == ASSET), None)
    if not asset:
        raise UpdateError('A versão mais recente ainda não tem o instalador disponível. Tente mais tarde.')
    url = asset.get('browser_download_url') or ''
    if not _allowed_download(url):
        raise UpdateError('O endereço do instalador não é o esperado. A atualização foi cancelada.')
    notes = data.get('body') or ''
    digest = str(asset.get('digest') or '')
    sha = digest.split(':', 1)[1] if digest.startswith('sha256:') else ''
    if not re.fullmatch(r'[0-9a-fA-F]{64}', sha):
        # Releases antigas: o SHA-256 vem nas notas ("SHA-256 do instalador: …").
        found = re.search(r'SHA-256.{0,40}?\b([0-9A-Fa-f]{64})\b', notes)
        sha = found.group(1) if found else ''
    if not sha:
        raise UpdateError('A versão mais recente não informa o SHA-256 do instalador. A atualização foi cancelada.')
    size = asset.get('size')
    if not isinstance(size, int) or size <= 0:
        raise UpdateError('O GitHub não informou o tamanho do instalador. Tente mais tarde.')
    return Release(version, data['tag_name'], notes, url, size, sha.lower(), data.get('html_url') or '')


def latest(current: str, session=None, timeout: float = 15) -> Release:
    http = session or requests
    try:
        response = http.get(api_url(), timeout=timeout,
                            headers={'Accept': 'application/vnd.github+json', 'User-Agent': f'Dorinha/{current}'})
    except requests.RequestException as exc:
        raise UpdateError('Sem conexão com o GitHub agora. Confira a internet e tente de novo.') from exc
    if response.status_code == 404:
        raise UpdateError('Nenhuma versão publicada foi encontrada no GitHub.')
    if response.status_code in (403, 429):
        raise UpdateError('O GitHub limitou as consultas por agora. Tente de novo daqui a uma hora.')
    if response.status_code != 200:
        raise UpdateError(f'O GitHub respondeu com erro {response.status_code}. Tente mais tarde.')
    try:
        return parse_release(response.json())
    except ValueError as exc:
        raise UpdateError('A resposta do GitHub veio num formato inesperado.') from exc


def download_dir() -> Path:
    return Path(tempfile.gettempdir()) / 'Dorinha-atualizacao'


def clean_downloads():
    """Apaga instaladores baixados antes (o instalador não pode ser apagado enquanto roda)."""
    folder = download_dir()
    if folder.is_dir():
        for item in folder.iterdir():
            try:
                item.unlink()
            except OSError:
                pass


def download(release: Release, progress=None, session=None, folder: Path | None = None) -> Path:
    """Baixa o instalador e confere tamanho e SHA-256. progress(fração) é chamado durante o download."""
    http = session or requests
    folder = folder or download_dir()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f'Dorinha-Instalador-{release.label}.exe'
    partial = target.with_suffix('.part')
    digest, received = hashlib.sha256(), 0
    try:
        with http.get(release.url, stream=True, timeout=(15, 60), headers={'User-Agent': 'Dorinha'}) as response:
            if response.status_code != 200:
                raise UpdateError(f'O download falhou (erro {response.status_code}). Tente de novo.')
            with partial.open('wb') as out:
                for chunk in response.iter_content(1024 * 256):
                    if not chunk:
                        continue
                    out.write(chunk)
                    digest.update(chunk)
                    received += len(chunk)
                    if progress:
                        progress(min(1.0, received / release.size))
    except requests.RequestException as exc:
        partial.unlink(missing_ok=True)
        raise UpdateError('A conexão caiu durante o download. Tente de novo.') from exc
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    if received != release.size or digest.hexdigest() != release.sha256:
        partial.unlink(missing_ok=True)
        raise UpdateError('O instalador baixado não confere com o publicado (tamanho ou SHA-256). '
                          'Nada foi alterado. Tente de novo mais tarde.')
    target.unlink(missing_ok=True)
    partial.replace(target)
    return target


def install(installer: Path):
    """Abre o instalador em modo silencioso, separado da Dorinha, que deve fechar em seguida."""
    flags = 0
    if os.name == 'nt':
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([str(installer), *SILENT_ARGS], creationflags=flags, close_fds=True)


# ── Preferência e última verificação ───────────────────────────────────────
def state_path() -> Path:
    base = os.environ.get('LOCALAPPDATA') or str(Path.home() / 'AppData' / 'Local')
    return Path(base) / 'Dorinha' / 'atualizacao.json'


def load_state() -> dict:
    try:
        data = json.loads(state_path().read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(**changes):
    state = {**load_state(), **changes}
    path = state_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        save_text(path, json.dumps(state, ensure_ascii=False, indent=2))
    except OSError:
        pass
    return state


def auto_enabled(state: dict | None = None) -> bool:
    return bool((state if state is not None else load_state()).get('verificar_ao_abrir', True))


def check_due(state: dict | None = None, now: float | None = None) -> bool:
    state = state if state is not None else load_state()
    last = state.get('ultima_verificacao')
    now = time.time() if now is None else now
    return auto_enabled(state) and (not isinstance(last, (int, float)) or now - last >= CHECK_EVERY)
