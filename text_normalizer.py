"""Normalização local, determinística e conservadora do texto do Whisper em português.

Não troca palavras nem reescreve frases: junta os segmentos em texto corrido, abre
parágrafos em pausas longas, corrige espaços e maiúsculas, remove gaguejos de uma
palavra repetida e sinaliza frases que o Whisper costuma inventar em silêncio.
"""
import re

# Frases que o Whisper produz em trechos sem fala (vêm de legendas do treino).
HALLUCINATIONS = re.compile(
    r'(amara\.org|legendas? pela comunidade(?: amara\.org)?|legendado por|inscreva-se no canal|'
    r'obrigad[oa] por assistir|deixe seu like|ative o sininho|transcrição de uma palestra em português)',
    re.IGNORECASE)

SENTENCE_END = ('.', '!', '?', '…')
PAUSE_PARAGRAPH = 1.8      # pausa (s) que abre parágrafo se a frase anterior terminou
PAUSE_FORCE = 4.0          # pausa (s) que abre parágrafo mesmo sem ponto final
MAX_PARAGRAPH = 1200       # caracteres: depois disso, quebra no próximo fim de frase


def is_hallucination(segment):
    """Flag an isolated stock phrase for review. It may be genuine speech."""
    text = segment.get('texto', '').strip().rstrip('.!?,… ').strip()
    return bool(HALLUCINATIONS.fullmatch(text))


def join_segments(segments, max_chars=MAX_PARAGRAPH, with_times=False):
    """Monta parágrafos a partir dos segmentos com tempos (inicio/fim).

    with_times=True devolve pares (segundo de início, texto) para a versão com marcações.
    """
    paragraphs, current, previous_end, first = [], [], None, None
    size = 0
    for segment in segments:
        if not segment.get('texto', '').strip():
            continue
        text = segment['texto'].strip()
        start = segment.get('inicio')
        if current:
            gap = (start - previous_end) if start is not None and previous_end is not None else 0
            ended = current[-1].endswith(SENTENCE_END)
            if gap >= PAUSE_FORCE or (ended and (gap >= PAUSE_PARAGRAPH or size >= max_chars)):
                paragraphs.append((first, ' '.join(current)))
                current = []
        if not current:
            first, size = start, 0
        current.append(text)
        size += len(text) + 1
        previous_end = segment.get('fim', previous_end)
    if current:
        paragraphs.append((first, ' '.join(current)))
    return paragraphs if with_times else [p for _, p in paragraphs]


_REPEAT = re.compile(r'\b([\wÀ-ÿ]+)(?:[\s,]+\1\b){1,2}(?![\s,]+\1\b)', re.IGNORECASE)
# Repetições que costumam ser ênfase, não hesitação ("não, não", "muito muito").
_ALLOWED_REPEATS = {'não', 'nao', 'muito', 'bem', 'pouco', 'sim', 'já', 'logo', 'tá'}


def _dedupe(match):
    word = match.group(1)
    if word.lower() in _ALLOWED_REPEATS or word.isdigit():
        return match.group(0)
    return word


def polish(paragraph):
    text = re.sub(r'\s+', ' ', paragraph).strip()
    text = re.sub(r'(?:\s*\.\.\.\s*|\s*…\s*)+', '… ', text)           # reticências uniformes
    text = re.sub(r'\s+([,.;:!?…)])', r'\1', text)                   # sem espaço antes da pontuação
    text = re.sub(r'([,;:!?])(?=[^\s\d,.;:!?…)"”])', r'\1 ', text)    # espaço depois da pontuação
    text = re.sub(r'(?<=[a-zà-ÿ])\.(?=[A-ZÀ-Ý])', '. ', text)        # "fim.Começo"
    text = re.sub(r'([,;:])\1+', r'\1', text)
    text = re.sub(r',\s*([.!?])', r'\1', text)
    text = _REPEAT.sub(_dedupe, text)
    text = re.sub(r'\s+', ' ', text).strip(' ,;')
    # Maiúscula no início e depois de fim de frase.
    text = re.sub(r'(^|[.!?…]\s+)([a-zà-ÿ])', lambda m: m.group(1) + m.group(2).upper(), text)
    if text and not text.endswith(SENTENCE_END + (':', '"', '”', ')')):
        text += '.'
    return text


def normalize_segments(segments):
    """Texto corrido com parágrafos separados por linha em branco."""
    return '\n\n'.join(p for p in (polish(x) for x in join_segments(segments)) if p)


def format_timestamp(seconds):
    seconds = max(0, int(seconds or 0))
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m:02d}:{s:02d}'


def timestamped_paragraphs(segments, max_chars=450):
    """Blocos mais curtos que o texto corrido, cada um com o instante em que começa no áudio."""
    out = []
    for start, paragraph in join_segments(segments, max_chars=max_chars, with_times=True):
        text = polish(paragraph)
        if text:
            out.append((start, text))
    return out


def timestamped_text(segments):
    return format_blocks(timestamped_paragraphs(segments))


def format_blocks(blocks):
    return '\n\n'.join(f'[{format_timestamp(start)}] {text}' for start, text in blocks)
