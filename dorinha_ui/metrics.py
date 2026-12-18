"""Métricas de uma demanda para o painel, lidas dos arquivos que o pipeline já grava.

Python puro (sem Qt): tudo é opcional. Demandas antigas ou incompletas simplesmente
mostram menos cartões.
"""
from __future__ import annotations

import json
import math
import re
import wave
from dataclasses import dataclass, field
from pathlib import Path

STAGE_LABELS = {
    "extract": "Extração do áudio",
    "analyze": "Análise da qualidade",
    "cleanup": "Limpeza do áudio",
    "volume": "Ajuste de volume",
    "model": "Preparação do modelo",
    "transcribe": "Transcrição",
    "review": "Revisão com IA",
    "document": "Documento final",
}
PROBLEM_LABELS = {
    "clipping": "Distorção",
    "volume_baixo": "Volume baixo",
    "volume_alto": "Volume alto",
    "ruido": "Ruído de fundo",
    "zumbido": "Zumbido",
    "grave": "Ruído grave",
    "abafada": "Voz abafada",
    "banda": "Banda estreita",
    "nivel_variavel": "Volume variável",
    "pouca_definicao": "Sílabas pouco nítidas",
    "dc": "Deslocamento DC",
}
AUDIO_MODES = {"auto": "Automático", "testar": "Testar e escolher", "off": "Desligado"}
DEVICES = {"cpu": "CPU", "cuda": "GPU NVIDIA"}
# Mesmo limite do aviso de confiança do pipeline (avg_logprob -0,8 ≈ 45%).
LOW_CONFIDENCE = math.exp(-0.8)
BUCKET_SECONDS = 60


@dataclass
class Metrics:
    status: str | None = None                # "concluido", "falhou", "interrompido", "em_andamento"
    error: str | None = None                 # última linha do erro.txt (o que deu errado)
    audio_seconds: float | None = None
    words: int | None = None
    words_per_minute: float | None = None
    total_seconds: float | None = None
    stages: list[tuple[str, str, float]] = field(default_factory=list)   # (chave, rótulo, segundos)
    transcribe_speed: float | None = None    # minutos de áudio por minuto de transcrição
    coverage: float | None = None            # fração da fala detectada que virou texto
    confidence: float | None = None          # média ponderada de exp(avg_logprob)
    timeline: list[tuple[float, float]] = field(default_factory=list)   # (início do minuto em s, confiança)
    low_minutes: list[float] = field(default_factory=list)
    model: str | None = None
    device: str | None = None
    audio_mode: str | None = None
    lufs: float | None = None
    problems: list[str] = field(default_factory=list)
    treatments: list[str] = field(default_factory=list)
    chosen_treatment: str | None = None
    review_status: str | None = None
    local_warning: bool = False
    warnings: list[str] = field(default_factory=list)
    filtered: bool = False
    incomplete_review: bool = False
    review_score: float | None = None
    review_provider: str | None = None
    review_model: str | None = None
    attention: list[dict] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return self.audio_seconds is None and self.words is None and self.total_seconds is None

    @property
    def finished(self) -> bool:
        """Painel só para demandas concluídas, com texto."""
        return self.status == "concluido" and bool(self.words)

    @property
    def failed(self) -> bool:
        """Terminou com erro (não conta quando a pessoa interrompeu)."""
        return self.status == "falhou" or (self.error is not None and self.status != "concluido")


def _json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _number(value):
    try:
        value = float(str(value).replace(",", ".")) if isinstance(value, str) else value
    except ValueError:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def _segments(path: Path, warnings: list[str]) -> list[dict]:
    items = []
    try:
        with path.open("rb") as fh:
            for line in fh:
                try:
                    item = json.loads(line)
                except ValueError:
                    warning = "Há segmentos incompletos. Confira a transcrição original."
                    if warning not in warnings:
                        warnings.append(warning)
                    continue
                if isinstance(item, dict) and _number(item.get("inicio")) is not None and _number(item.get("fim")) is not None:
                    items.append(item)
    except OSError:
        pass
    return items


def _wav_seconds(path: Path) -> float | None:
    try:
        with wave.open(str(path), "rb") as w:
            return w.getnframes() / w.getframerate() if w.getframerate() else None
    except (OSError, EOFError, wave.Error):
        return None


def confidence_timeline(segments: list[dict], bucket: float = BUCKET_SECONDS):
    """Confiança por minuto: média de exp(avg_logprob) ponderada pela duração de cada trecho."""
    sums: dict[int, list[float]] = {}
    total = weight = 0.0
    for s in segments:
        lp = _number(s.get("avg_logprob"))
        start, end = _number(s.get("inicio")), _number(s.get("fim"))
        if lp is None or start is None or end is None or start < 0 or end <= start or end - start > 86400:
            continue
        value = math.exp(min(lp, 0.0))
        # A segment crossing a minute boundary contributes to both minutes.
        for minute in range(int(start // bucket), math.ceil(end / bucket)):
            dur = min(end, (minute + 1) * bucket) - max(start, minute * bucket)
            acc = sums.setdefault(minute, [0.0, 0.0])
            acc[0] += value * dur
            acc[1] += dur
            total += value * dur
            weight += dur
    timeline = [(k * bucket, v[0] / v[1]) for k, v in sorted(sums.items()) if v[1] > 0]
    return timeline, (total / weight if weight else None)


def load(folder: str | Path) -> Metrics:
    folder = Path(folder)
    m = Metrics()
    timing = _json(folder / "tempos_processamento.json") or {}
    meta = _json(folder / "demanda.json") or {}
    confidence = _json(folder / "confianca_transcricao.json") or {}
    diagnostic = _json(folder / "diagnostico_audio.json") or {}
    review = _json(folder / "avaliacao_qualidade.json") or {}
    segments = _segments(folder / "segmentos.jsonl", m.warnings)

    m.audio_seconds = _wav_seconds(folder / "audio_original.wav")
    if m.audio_seconds is None and segments:
        m.audio_seconds = max(_number(s["fim"]) for s in segments)

    try:
        text = (folder / "transcricao.txt").read_text(encoding="utf-8")
        m.words = len(re.findall(r"\w+(?:[-']\w+)*", text))
    except UnicodeError:
        m.warnings.append("O texto está incompleto. Consulte a transcrição original.")
    except OSError:
        pass
    speech = _number(confidence.get("fala_detectada_segundos")) or m.audio_seconds
    if m.words and speech:
        m.words_per_minute = m.words / (speech / 60)

    try:
        lines = [l.strip() for l in (folder / "erro.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
        if lines and "JobCancelled" not in lines[-1]:   # demandas antigas gravavam a interrupção como erro
            m.error = lines[-1]
    except (OSError, UnicodeError):
        pass

    if isinstance(timing, dict):
        m.status = timing.get("status")
        if m.status == "falhou" and m.error is None and (folder / "erro.txt").is_file():
            m.status = "interrompido"
        m.total_seconds = _number(timing.get("duracao_total_segundos"))
        stages = timing.get("etapas_segundos") or {}
        if isinstance(stages, dict):
            states = timing.get("estados") or {}
            m.stages = [(k, STAGE_LABELS[k], _number(stages[k])) for k in STAGE_LABELS
                        if k in stages and _number(stages[k]) is not None and states.get(k) != "pulado"]
            transcribe = _number(stages.get("transcribe"))
            if transcribe and m.audio_seconds:
                m.transcribe_speed = m.audio_seconds / transcribe
        details = timing.get("detalhes") or {}
        if isinstance(details, dict):
            m.model = details.get("modelo")
            m.device = DEVICES.get(details.get("dispositivo"), details.get("dispositivo"))
            m.audio_mode = AUDIO_MODES.get(details.get("tratamento_audio"))
    if isinstance(meta, dict):
        m.model = m.model or meta.get("modelo_whisper")
        m.audio_mode = m.audio_mode or AUDIO_MODES.get(meta.get("tratamento_audio"))

    if isinstance(confidence, dict):
        estimate = _number(confidence.get("cobertura_fala"))
        if estimate is not None and 0 <= estimate <= 1:
            m.coverage = estimate
        m.warnings.extend(x for x in confidence.get("avisos") or [] if isinstance(x, str))
        if m.coverage is not None and m.coverage < .8 and not m.warnings:
            m.warnings.append("Parte da fala pode ter ficado de fora. Confira a gravação.")
    m.timeline, m.confidence = confidence_timeline(segments)
    m.low_minutes = [start for start, value in m.timeline if value < LOW_CONFIDENCE]

    if isinstance(diagnostic, dict):
        m.lufs = _number(diagnostic.get("lufs_integrado"))
        m.problems = [PROBLEM_LABELS.get(p, str(p)) for p in diagnostic.get("problemas") or []]
        m.treatments = [str(t).split(":")[0].strip() for t in diagnostic.get("tratamentos") or [] if str(t).strip()]
        m.filtered = bool(diagnostic.get("filtros_aplicados", (folder / "audio_melhorado.wav").is_file()))
        if not m.filtered:
            m.treatments = [t for t in m.treatments if not t.startswith("Nenhum filtro")]
        if diagnostic.get("modo_executado") in AUDIO_MODES:
            m.audio_mode = AUDIO_MODES[diagnostic["modo_executado"]]
        if any("teste de tratamentos falhou" in str(msg).lower() for msg in diagnostic.get("limitacoes") or []):
            m.audio_mode = AUDIO_MODES["auto"]
            m.warnings.append("A comparação falhou. Foi usado o modo automático.")
        probe = diagnostic.get("teste_tratamentos") or {}
        if isinstance(probe, dict) and probe.get("candidatos"):
            names = {c.get("chave"): c.get("nome") for c in probe["candidatos"] if isinstance(c, dict)}
            m.chosen_treatment = names.get(probe.get("escolhido"))

    if isinstance(review, dict) and review.get("status"):
        m.incomplete_review = bool(review.get("blocos_incompletos"))
        m.review_status = review.get("status")
        m.local_warning = review.get("origem") == "local"
        m.review_score = _number(review.get("score_coesao"))
        if m.review_score is not None:
            m.review_score = min(10.0, max(0.0, m.review_score))
        m.review_provider = {"gemini": "Gemini", "deepseek": "DeepSeek"}.get(review.get("provedor"), review.get("provedor"))
        m.review_model = review.get("modelo")
        m.attention = [a for a in review.get("trechos_atencao") or [] if isinstance(a, dict) and a.get("trecho")]
    if (m.status == 'falhou' and m.words and isinstance(meta, dict) and meta.get('revisao_ia')
            and m.error and '503' in m.error and 'generativelanguage.googleapis.com' in m.error):
        m.review_status = 'REVISAO_INDISPONIVEL'
        m.error = 'O Gemini está temporariamente indisponível. Tente revisar novamente mais tarde. A transcrição salva está disponível.'
    return m


def clock(seconds: float | None) -> str:
    """36:45 ou 1:02:15."""
    if seconds is None:
        return "—"
    seconds = int(round(seconds))
    h, rest = divmod(seconds, 3600)
    mnt, s = divmod(rest, 60)
    return f"{h}:{mnt:02d}:{s:02d}" if h else f"{mnt}:{s:02d}"


def friendly(seconds: float | None) -> str:
    """'35 min 12 s', '48 s', '1 h 02 min'."""
    if seconds is None:
        return "—"
    seconds = int(round(seconds))
    if seconds < 60:
        return f"{seconds} s"
    h, rest = divmod(seconds, 3600)
    mnt, s = divmod(rest, 60)
    return f"{h} h {mnt:02d} min" if h else f"{mnt} min {s:02d} s"


def thousands(n: int | float | None) -> str:
    return "—" if n is None else f"{int(round(n)):,}".replace(",", ".")


def decimal(x: float | None, places: int = 1) -> str:
    return "—" if x is None else f"{x:.{places}f}".replace(".", ",")
