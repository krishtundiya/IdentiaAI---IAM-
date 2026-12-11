"""Find knowledge-base chunks relevant to a ticket, using the Phase 7 retriever.

Ticket analysis is staff-only, so internal (staff) SOPs are included.
"""

from sqlalchemy.orm import Session

from app.knowledge.retrieval import search


def find_sop_candidates(db: Session, text: str, limit: int = 3) -> list[dict]:
    """Best-matching chunk of up to `limit` different documents (hits arrive best first)."""
    hits = search(db, text, audiences=("all", "staff"), limit=limit * 5, strict=False)
    out: list[dict] = []
    seen: set[int] = set()
    for h in hits:
        if len(h.matched_terms) < 2 or h.document_id in seen:
            continue
        seen.add(h.document_id)
        out.append({"chunk_id": h.chunk_id, "document_id": h.document_id, "title": h.title,
                    "content": h.content})
        if len(out) == limit:
            break
    return out
