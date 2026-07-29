import re
from dataclasses import dataclass

_PARAGRAPH_SPLIT_RE = re.compile(r"\n\s*\n+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Chunk:
    index: int
    content: str
    char_start: int
    char_end: int


def chunk_text(text: str, *, chunk_size_chars: int = 1500, overlap_chars: int = 200) -> list[Chunk]:
    """Paragraph-first packing: split on blank-line boundaries, greedily pack
    paragraphs up to chunk_size_chars, falling back to sentence-boundary
    splitting (then a hard character split, to guarantee termination) for
    any single paragraph that exceeds the budget on its own. A fixed
    character overlap is applied between consecutive chunks afterward to
    preserve context across the boundary.

    Character-based sizing is deliberate — each embedding provider has its
    own tokenizer, so a provider-agnostic proxy avoids committing to one."""
    if not text or not text.strip():
        return []

    segments = _pack_segments(text, chunk_size_chars)
    segments = _apply_overlap(segments, overlap_chars)

    return [
        Chunk(index=i, content=text[start:end], char_start=start, char_end=end)
        for i, (start, end) in enumerate(segments)
    ]


def _split_paragraphs(text: str) -> list[tuple[int, int, str]]:
    paragraphs = []
    pos = 0
    for match in _PARAGRAPH_SPLIT_RE.finditer(text):
        _append_nonblank(paragraphs, text, pos, match.start())
        pos = match.end()
    _append_nonblank(paragraphs, text, pos, len(text))
    return paragraphs


def _append_nonblank(paragraphs: list[tuple[int, int, str]], text: str, start: int, end: int) -> None:
    segment = text[start:end]
    stripped = segment.strip()
    if not stripped:
        return
    # Trim the paragraph's span to the non-whitespace content within it.
    lead = len(segment) - len(segment.lstrip())
    trail = len(segment) - len(segment.rstrip())
    paragraphs.append((start + lead, end - trail, stripped))


def _pack_segments(text: str, chunk_size_chars: int) -> list[tuple[int, int]]:
    segments: list[tuple[int, int]] = []
    current_start: int | None = None
    current_end: int | None = None

    def flush() -> None:
        nonlocal current_start, current_end
        if current_start is not None:
            segments.append((current_start, current_end))
        current_start = None
        current_end = None

    for p_start, p_end, p_content in _split_paragraphs(text):
        if p_end - p_start > chunk_size_chars:
            flush()
            for s_start, s_end in _split_oversized(p_content, chunk_size_chars):
                segments.append((p_start + s_start, p_start + s_end))
            continue

        if current_start is None:
            current_start, current_end = p_start, p_end
        elif p_end - current_start <= chunk_size_chars:
            current_end = p_end
        else:
            flush()
            current_start, current_end = p_start, p_end

    flush()
    return segments


def _split_oversized(paragraph: str, chunk_size_chars: int) -> list[tuple[int, int]]:
    """Sentence-boundary packing within one oversized paragraph, with a hard
    character split as a fallback for any single sentence that's still too
    long — guarantees every returned span is <= chunk_size_chars."""
    spans: list[tuple[int, int]] = []
    current_start = 0
    current_end = 0
    pos = 0

    for match in _SENTENCE_SPLIT_RE.finditer(paragraph):
        sentence_end = match.start()
        _pack_sentence(spans, paragraph, pos, sentence_end, chunk_size_chars)
        pos = match.end()

    if pos < len(paragraph):
        _pack_sentence(spans, paragraph, pos, len(paragraph), chunk_size_chars)

    return spans


def _pack_sentence(
    spans: list[tuple[int, int]], paragraph: str, sentence_start: int, sentence_end: int, chunk_size_chars: int
) -> None:
    if sentence_end - sentence_start > chunk_size_chars:
        # A single sentence longer than the budget — hard character split.
        pos = sentence_start
        while pos < sentence_end:
            spans.append((pos, min(pos + chunk_size_chars, sentence_end)))
            pos += chunk_size_chars
        return

    if spans and sentence_end - spans[-1][0] <= chunk_size_chars:
        spans[-1] = (spans[-1][0], sentence_end)
    else:
        spans.append((sentence_start, sentence_end))


def _apply_overlap(segments: list[tuple[int, int]], overlap_chars: int) -> list[tuple[int, int]]:
    if overlap_chars <= 0 or len(segments) < 2:
        return segments

    result = [segments[0]]
    for i in range(1, len(segments)):
        start, end = segments[i]
        prev_start, _ = segments[i - 1]
        extended_start = max(prev_start, start - overlap_chars)
        result.append((extended_start, end))
    return result
