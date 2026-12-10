"""Find knowledge-base chunks relevant to a ticket (simple keyword overlap)."""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import KnowledgeChunk, KnowledgeDocument

_STOP = {"the", "a", "an", "and", "or", "to", "of", "for", "in", "on", "is", "it", "my", "i",
         "with", "be", "this", "that", "please", "from", "has", "have", "was", "are", "not"}


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) > 2 and t not in _STOP}


def find_sop_candidates(db: Session, text: str, limit: int = 3) -> list[dict]:
    query = _tokens(text)
    if not query:
        return []
    rows = db.execute(
        select(KnowledgeChunk, KnowledgeDocument)
        .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
    ).all()
    scored = []
    for chunk, doc in rows:
        overlap = len(query & _tokens(f"{doc.title} {chunk.content}"))
        if overlap >= 2:
            scored.append((overlap, chunk.id, {"chunk_id": chunk.id, "document_id": doc.id,
                                               "title": doc.title, "content": chunk.content}))
    scored.sort(key=lambda s: (-s[0], s[1]))
    return [s[2] for s in scored[:limit]]
