"""What a demand folder contains, for display. Pure Python: no Qt, no pipeline imports.

Mirrors the files written by pipeline.run_job. If the pipeline adds a file, add it here.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

# (file name, label, group). Groups: "main" = shown as big tiles, "tech" = technical list.
FILES = [
    ("transcricao.docx", "Documento da transcrição", "main"),
    ("texto_normalizado.txt", "Texto revisado", "main"),
    ("transcricao.txt", "Texto corrido", "main"),
    ("transcricao_com_tempos.txt", "Texto com marcações de tempo", "main"),
    ("audio_melhorado.wav", "Áudio tratado", "main"),
    ("transcricao_original.txt", "Transcrição original", "tech"),
    ("audio_original.wav", "Áudio extraído", "tech"),
    ("amostras", "Amostras do áudio", "tech"),
    ("diagnostico_audio.json", "Diagnóstico do áudio", "tech"),
    ("segmentos.jsonl", "Confiança por segmento", "tech"),
    ("confianca_transcricao.json", "Indicadores da transcrição", "tech"),
    ("avaliacao_qualidade.json", "Avaliação da IA", "tech"),
    ("tempos_processamento.json", "Tempos de processamento", "tech"),
    ("erro.txt", "Detalhes do erro", "tech"),
    # Documentos de versões anteriores: aparecem só nas demandas antigas que os têm.
    ("transcricao_e_avaliacao.docx", "Documento revisado (versão anterior)", "tech"),
    ("transcricao_com_tempos.docx", "Documento com marcações de tempo (versão anterior)", "tech"),
    ("transcricao_e_texto_normalizado.docx", "Documento de versão anterior", "tech"),
]
REVIEW_ONLY = {"texto_normalizado.txt", "avaliacao_qualidade.json"}
# Só listados quando existem: documentos antigos e o áudio tratado (sem tratamento, não há cópia).
LEGACY = {"transcricao_e_avaliacao.docx", "transcricao_com_tempos.docx", "transcricao_e_texto_normalizado.docx",
          "audio_melhorado.wav", "erro.txt"}
KNOWN = {name for name, _, _ in FILES}

QUALITY = {  # status from avaliacao_qualidade.json → (chip kind, chip text, message)
    "APROVADA": ("success", "Aprovada", "A revisão não encontrou problemas de coesão."),
    "APROVADA_COM_RESSALVAS": ("info", "Com ressalvas", "Há trechos para conferir com o áudio."),
    "REPROVADA": ("danger", "Confira o áudio", "A transcrição pode estar comprometida. Confira o texto revisado com o áudio."),
    "REVISAO_INDISPONIVEL": ("info", "Revisão indisponível", "A transcrição foi salva sem revisão com IA."),
}


@dataclass
class DemandFile:
    name: str
    label: str
    group: str
    path: Path
    exists: bool
    size: int | None


@dataclass
class Demand:
    folder: Path
    video_name: str
    review: bool
    files: list[DemandFile]
    quality: str | None          # APROVADA | APROVADA_COM_RESSALVAS | REPROVADA | None
    quality_note: str | None     # alerta_documento from the AI, if any
    modified: datetime

    @property
    def main_document(self) -> DemandFile | None:
        for name in ("transcricao_e_avaliacao.docx", "transcricao.docx", "transcricao_e_texto_normalizado.docx"):
            f = next((f for f in self.files if f.name == name and f.exists), None)
            if f:
                return f
        return None


def is_demand(folder: str | Path) -> bool:
    p = Path(folder)
    return (p / "demanda.json").is_file() or any((p / n).exists() for n in KNOWN)


def _size(p: Path) -> int | None:
    try:
        if p.is_dir():
            return sum(f.stat().st_size for f in p.iterdir() if f.is_file())
        return p.stat().st_size
    except OSError:
        return None


def load(folder: str | Path) -> Demand:
    folder = Path(folder)
    video, review = folder.name, True
    try:
        meta = json.loads((folder / "demanda.json").read_text(encoding="utf-8"))
        video = Path(meta["video_original"]).name
        review = bool(meta.get("revisao_ia", True))
    except (OSError, ValueError, KeyError, TypeError):
        pass
    quality = note = None
    incomplete = False
    try:
        a = json.loads((folder / "avaliacao_qualidade.json").read_text(encoding="utf-8"))
        quality = a.get("status") if a.get("status") in QUALITY else None
        note = a.get("alerta_documento") or None
        incomplete = bool(a.get("blocos_incompletos"))
    except (OSError, ValueError, AttributeError):
        pass
    files = []
    for name, label, group in FILES:
        if incomplete and name == "texto_normalizado.txt":
            label = "Texto com revisão parcial"
        elif quality == "REVISAO_INDISPONIVEL" and name == "texto_normalizado.txt":
            label = "Texto de revisão anterior"
        path = folder / name
        exists = path.exists()
        if name in LEGACY and not exists:
            continue
        if name in REVIEW_ONLY and not review:
            continue
        files.append(DemandFile(name, label, group, path, exists, _size(path) if exists else None))
    try:
        modified = created(folder, manifest(folder) or {})
    except (OSError, ValueError, OverflowError):
        modified = datetime.now()
    return Demand(folder, video, review, files, quality, note, modified)


def manifest(folder):
    try:
        meta = json.loads((Path(folder) / "demanda.json").read_text(encoding="utf-8"))
        if (isinstance(meta, dict) and isinstance(meta.get("video_original"), str)
                and meta["video_original"].strip() and isinstance(meta.get("revisao_ia"), bool)):
            return meta
    except (OSError, ValueError):
        pass
    return None


def created(folder, meta):
    try:
        return datetime.fromisoformat(meta["criado_em"]).astimezone().replace(tzinfo=None)
    except (TypeError, KeyError, ValueError, OverflowError):
        return datetime.fromtimestamp(folder.stat().st_mtime)


def path_key(folder):
    from hashlib import sha256
    return sha256(str(Path(folder).absolute()).casefold().encode()).hexdigest()


def recent(root: str | Path, limit: int = 8, hidden=()) -> list[Demand]:
    """Validate before listing. Read details only for visible demands."""
    candidates = []
    if not root:
        return []
    try:
        for folder in Path(root).iterdir():
            try:
                if (hidden and path_key(folder) in hidden) or not folder.is_dir() or folder.is_symlink():
                    continue
                meta = manifest(folder)
                if meta:
                    candidates.append((created(folder, meta), folder))
            except (OSError, ValueError, OverflowError):
                continue
    except OSError:
        return []
    candidates.sort(reverse=True)
    return [load(folder) for _, folder in candidates[:limit]]


def human_size(n: int | None) -> str:
    if n is None:
        return ""
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.0f} {unit}" if unit in ("B", "KB") else f"{size:.1f} {unit}".replace(".", ",")
        size /= 1024
    return f"{size:.1f} TB".replace(".", ",")


def friendly_duration(seconds: float) -> str:
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h} h {m} min"
    if m:
        return f"{m} min {s:02d} s"
    return f"{s} s"
