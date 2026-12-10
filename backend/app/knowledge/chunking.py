"""Split extracted sections into retrieval-sized chunks, keeping page/section metadata."""

import re
from dataclasses import dataclass

from app.knowledge.extract import Section

TARGET_CHARS = 700
OVERLAP_SENTENCES = 1


@dataclass
class Chunk:
    content: str
    page_number: int | None
    section: str | None


_SENTENCE = re.compile(r"(?<=[.!?])\s+")


def _is_heading(line: str) -> bool:
    """Short line without closing punctuation, e.g. a PDF title or section heading."""
    return len(line) <= 60 and len(line.split()) <= 8 and not line.endswith((".", "!", "?", ",", ";", ":"))


def split_sentences(text: str) -> list[str]:
    """Sentences, with heading-like lines kept as their own units (PDF text has no markup)."""
    units: list[str] = []
    paragraph: list[str] = []
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    for i, line in enumerate(lines):
        if _is_heading(line) and i + 1 < len(lines):
            if paragraph:
                units.extend(_SENTENCE.split(" ".join(paragraph)))
                paragraph = []
            units.append(line)
        else:
            paragraph.append(line)
    if paragraph:
        units.extend(_SENTENCE.split(" ".join(paragraph)))
    return [u.strip() for u in units if u.strip()]


def is_statement(sentence: str) -> bool:
    return sentence.endswith((".", "!", "?"))


def _normalise(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def chunk_sections(sections: list[Section], target: int = TARGET_CHARS) -> list[Chunk]:
    chunks: list[Chunk] = []
    for sec in sections:
        text = _normalise(sec.text)
        if not text:
            continue
        sentences = split_sentences(text)
        current: list[str] = []
        size = 0
        for sentence in sentences:
            if current and size + len(sentence) > target:
                chunks.append(Chunk("\n".join(current), sec.page_number, sec.section))
                current = current[-OVERLAP_SENTENCES:] if OVERLAP_SENTENCES else []
                size = sum(len(s) for s in current)
            current.append(sentence[: target * 2])
            size += len(sentence)
        if current:
            chunks.append(Chunk("\n".join(current), sec.page_number, sec.section))
    return chunks
