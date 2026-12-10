"""Local keyword retrieval (BM25) over knowledge chunks.

No embeddings or external services: the corpus is small and BM25 runs in-process.
Results are filtered by audience *before* scoring, so a user can never retrieve text
from a document they are not allowed to read.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import KnowledgeChunk, KnowledgeDocument

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for", "from", "has",
    "have", "how", "i", "if", "in", "is", "it", "its", "me", "my", "of", "on", "or", "our",
    "should", "that", "the", "their", "then", "there", "this", "to", "was", "we", "what",
    "when", "where", "which", "who", "why", "will", "with", "you", "your", "been",
    "between", "about", "into", "than", "they", "them", "any", "all", "must", "please",
    "difference", "happen", "happens", "checked", "check", "required", "need", "needed",
}
SYNONYMS = {
    "lockout": "lock", "lockouts": "lock", "locked": "lock", "onboarding": "joiner",
    "starter": "joiner", "starters": "joiner", "offboarding": "leaver", "termination": "leaver",
    "terminated": "leaver", "transfer": "mover", "mfa": "multifactor", "2fa": "multifactor",
    "pwd": "password", "privileged": "privilege", "privileges": "privilege",
}
K1, B = 1.5, 0.75
MIN_COVERAGE = 0.5  # share of distinct query terms a chunk must contain
MIN_SCORE = 1.0


def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def tokenize(text: str) -> list[str]:
    out = []
    for raw in re.findall(r"[a-z0-9]+", text.lower()):
        if raw in STOPWORDS or len(raw) < 2:
            continue
        word = SYNONYMS.get(raw, raw)
        out.append(_stem(word))
    return out


@dataclass
class Hit:
    chunk_id: int
    document_id: int
    title: str
    category: str
    page_number: int | None
    section: str | None
    content: str
    score: float
    matched_terms: list[str]


def audiences_for(can_read_internal: bool) -> tuple[str, ...]:
    return ("all", "staff") if can_read_internal else ("all",)


def search(db: Session, query: str, *, audiences: tuple[str, ...], limit: int = 5,
           strict: bool = True) -> list[Hit]:
    terms = list(dict.fromkeys(tokenize(query)))
    if not terms:
        return []
    rows = db.execute(
        select(KnowledgeChunk, KnowledgeDocument)
        .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
        .where(KnowledgeDocument.audience.in_(audiences))
    ).all()
    if not rows:
        return []
    docs = []
    for chunk, doc in rows:
        # Title and heading count twice: they describe what the chunk is about.
        heading = f"{doc.title} {chunk.section or ''}"
        tokens = tokenize(f"{heading} {heading} {chunk.content}")
        docs.append((chunk, doc, Counter(tokens), len(tokens)))
    n = len(docs)
    avg_len = sum(d[3] for d in docs) / n
    df = {t: sum(1 for d in docs if t in d[2]) for t in terms}

    hits = []
    for chunk, doc, tf, length in docs:
        matched = [t for t in terms if tf[t]]
        if not matched:
            continue
        score = 0.0
        for t in matched:
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            score += idf * tf[t] * (K1 + 1) / (tf[t] + K1 * (1 - B + B * length / avg_len))
        # Short questions must match every term; longer ones at least half of them.
        needed = len(terms) if len(terms) <= 2 else math.ceil(len(terms) * MIN_COVERAGE)
        if strict and (len(matched) < needed or score < MIN_SCORE):
            continue
        hits.append(Hit(chunk.id, doc.id, doc.title, doc.category, chunk.page_number,
                        chunk.section, chunk.content, round(score, 3), matched))
    hits.sort(key=lambda h: (-h.score, h.chunk_id))
    return hits[:limit]
