"""SOP knowledge base: document management, retrieval and grounded answers.

Rules enforced here:
- Uploaded files are untrusted: validated, text-only extraction, stored under a
  generated name outside any served directory.
- Users only retrieve chunks from documents their role may read (audience filter).
- An answer is only produced from retrieved chunks. Citations are built by this
  service from database rows; a provider can only point at sources it was given.
- If retrieval finds nothing relevant, no model is called and the answer says so.
"""

import hashlib
import logging
import re
import uuid
from pathlib import Path

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.ai.providers import (
    AIProvider,
    AIProviderError,
    MockProvider,
    QuestionContext,
    get_provider,
)
from app.ai.schemas import INSUFFICIENT_EVIDENCE_MESSAGE, KnowledgeAnswer
from app.core.config import get_settings
from app.core.permissions import Permission, role_has_permission
from app.knowledge import retrieval
from app.knowledge.chunking import chunk_sections
from app.knowledge.extract import ExtractionError, Section, extract
from app.models import AppUser, KnowledgeChunk, KnowledgeDocument
from app.services.audit_service import record_audit

logger = logging.getLogger(__name__)
MAX_SOURCES = 4

EXAMPLE_QUESTIONS = [
    "What is the Joiner process?",
    "What should be checked for an account lockout?",
    "What information is required for an application access request?",
    "What should happen when provisioning fails?",
    "What is the difference between RBAC and least privilege?",
]


def can_read_internal(user: AppUser) -> bool:
    return role_has_permission(user.role, Permission.KNOWLEDGE_READ_INTERNAL)


def _audiences(user: AppUser) -> tuple[str, ...]:
    return retrieval.audiences_for(can_read_internal(user))


# --- documents -------------------------------------------------------------------------

def to_out(db: Session, doc: KnowledgeDocument) -> dict:
    uploader = db.get(AppUser, doc.uploaded_by_user_id) if doc.uploaded_by_user_id else None
    count = db.scalar(select(func.count()).select_from(KnowledgeChunk)
                      .where(KnowledgeChunk.document_id == doc.id))
    return {
        "id": doc.id, "title": doc.title, "category": doc.category,
        "description": doc.description, "audience": doc.audience,
        "source_type": doc.source_type, "file_type": doc.file_type,
        "original_filename": doc.original_filename, "file_size": doc.file_size,
        "page_count": doc.page_count, "chunk_count": count or 0,
        "uploaded_by_name": uploader.full_name if uploader else None,
        "created_at": doc.created_at,
    }


def list_documents(db: Session, user: AppUser, search: str | None = None,
                   category: str | None = None) -> list[dict]:
    q = select(KnowledgeDocument).where(KnowledgeDocument.audience.in_(_audiences(user)))
    if search:
        like = f"%{search.strip()}%"
        q = q.where(or_(KnowledgeDocument.title.ilike(like),
                        KnowledgeDocument.description.ilike(like)))
    if category:
        q = q.where(KnowledgeDocument.category == category)
    docs = db.scalars(q.order_by(KnowledgeDocument.title)).all()
    return [to_out(db, d) for d in docs]


def categories(db: Session, user: AppUser) -> list[str]:
    return list(db.scalars(
        select(KnowledgeDocument.category).distinct()
        .where(KnowledgeDocument.audience.in_(_audiences(user)))
        .order_by(KnowledgeDocument.category)
    ))


def get_document(db: Session, user: AppUser, doc_id: int) -> KnowledgeDocument:
    doc = db.get(KnowledgeDocument, doc_id)
    if doc is None or doc.audience not in _audiences(user):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found.")
    return doc


def detail(db: Session, doc: KnowledgeDocument) -> dict:
    chunks = db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.document_id == doc.id)
                        .order_by(KnowledgeChunk.chunk_index)).all()
    return {**to_out(db, doc), "chunks": [
        {"id": c.id, "chunk_index": c.chunk_index, "page_number": c.page_number,
         "section": c.section, "content": c.content} for c in chunks]}


def create_document(db: Session, *, title: str, category: str, audience: str,
                    sections: list[Section], description: str | None = None,
                    source_type: str = "synthetic_sop", file_type: str = "text",
                    **file_meta) -> KnowledgeDocument:
    """Chunk the sections and store document + chunks (no commit)."""
    doc = KnowledgeDocument(title=title, category=category, audience=audience,
                            description=description, source_type=source_type,
                            file_type=file_type, **file_meta)
    db.add(doc)
    db.flush()
    for i, chunk in enumerate(chunk_sections(sections)):
        db.add(KnowledgeChunk(document_id=doc.id, chunk_index=i, content=chunk.content,
                              page_number=chunk.page_number, section=chunk.section))
    return doc


def _storage_dir() -> Path:
    path = Path(get_settings().knowledge_storage_dir).resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def _display_filename(name: str) -> str:
    base = re.split(r"[\\/]", name or "")[-1]
    return re.sub(r"[^\w.\- ()]", "_", base)[:255] or "upload"


def upload(db: Session, actor: AppUser, *, filename: str, data: bytes, title: str,
           category: str, audience: str, description: str | None) -> KnowledgeDocument:
    settings = get_settings()
    safe_name = _display_filename(filename)

    def reject(code: int, message: str):
        record_audit(db, actor_user_id=actor.id, action="knowledge_upload_rejected",
                     target_type="knowledge_document", target_id="-",
                     details={"filename": safe_name, "reason": message})
        db.commit()
        raise HTTPException(code, message)

    try:
        file_type, sections, pages = extract(
            safe_name, data, settings.knowledge_max_upload_mb * 1024 * 1024,
            settings.knowledge_max_pages)
    except ExtractionError as exc:
        reject(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))
    digest = hashlib.sha256(data).hexdigest()
    if db.scalar(select(KnowledgeDocument.id).where(KnowledgeDocument.sha256 == digest)):
        reject(status.HTTP_409_CONFLICT, "This file has already been uploaded.")
    if db.scalar(select(KnowledgeDocument.id).where(KnowledgeDocument.title == title)):
        reject(status.HTTP_409_CONFLICT, "A document with this title already exists.")

    storage_name = f"{uuid.uuid4().hex}.{file_type}"
    path = _storage_dir() / storage_name
    path.write_bytes(data)
    try:
        doc = create_document(
            db, title=title, category=category, audience=audience, sections=sections,
            description=description, source_type="uploaded", file_type=file_type,
            original_filename=safe_name, storage_name=storage_name, file_size=len(data),
            sha256=digest, page_count=pages, uploaded_by_user_id=actor.id)
        record_audit(db, actor_user_id=actor.id, action="knowledge_document_uploaded",
                     target_type="knowledge_document", target_id=doc.id,
                     details={"title": title, "file_type": file_type, "audience": audience,
                              "size": len(data), "sha256": digest})
        db.commit()
    except Exception:
        db.rollback()
        path.unlink(missing_ok=True)
        raise
    db.refresh(doc)
    return doc


def delete(db: Session, actor: AppUser, doc: KnowledgeDocument) -> None:
    storage_name, title = doc.storage_name, doc.title
    db.delete(doc)
    record_audit(db, actor_user_id=actor.id, action="knowledge_document_deleted",
                 target_type="knowledge_document", target_id=doc.id, details={"title": title})
    db.commit()
    if storage_name:
        (_storage_dir() / storage_name).unlink(missing_ok=True)


# --- retrieval and answers ----------------------------------------------------------------

def _source(n: int, hit: retrieval.Hit, cited: bool) -> dict:
    excerpt = " ".join(hit.content.split())
    return {"n": n, "chunk_id": hit.chunk_id, "document_id": hit.document_id,
            "title": hit.title, "category": hit.category, "page_number": hit.page_number,
            "section": hit.section, "excerpt": excerpt[:400], "score": hit.score,
            "cited": cited}


def search(db: Session, user: AppUser, query: str) -> list[dict]:
    hits = retrieval.search(db, query, audiences=_audiences(user), limit=8)
    return [_source(i, h, False) for i, h in enumerate(hits, start=1)]


def validate_answer(raw: str, source_count: int) -> KnowledgeAnswer:
    """Reject answers that cite sources we did not supply or that cite nothing."""
    try:
        answer = KnowledgeAnswer.model_validate_json(raw)
    except ValidationError:
        raise AIProviderError("The AI response did not match the required schema.") from None
    if answer.insufficient_evidence:
        return KnowledgeAnswer(answer=INSUFFICIENT_EVIDENCE_MESSAGE, insufficient_evidence=True)
    markers = {int(m) for m in re.findall(r"\[(\d+)\]", answer.answer)}
    cited = set(answer.cited_sources) | markers
    if not cited:
        raise AIProviderError("The AI answer did not cite any source.")
    if not cited <= set(range(1, source_count + 1)):
        raise AIProviderError("The AI answer cited a source that was not retrieved.")
    answer.cited_sources = sorted(cited)
    return answer


def ask(db: Session, user: AppUser, question: str, provider: AIProvider | None = None) -> dict:
    settings = get_settings()
    hits = retrieval.search(db, question, audiences=_audiences(user), limit=MAX_SOURCES)
    fallback_reason = None
    if not hits:
        # Nothing relevant: answer honestly without calling any model.
        provider_name, model_name = "none", None
        answer = KnowledgeAnswer(answer=INSUFFICIENT_EVIDENCE_MESSAGE, insufficient_evidence=True)
    else:
        ctx = QuestionContext(question=question, sources=[
            {"n": i, "title": h.title, "page_number": h.page_number, "section": h.section,
             "content": h.content} for i, h in enumerate(hits, start=1)])
        try:
            provider = provider or get_provider()
            answer = validate_answer(provider.answer_question(ctx), len(hits))
        except AIProviderError as exc:
            logger.warning("Knowledge answer provider failed: %s", exc.reason)
            if settings.ai_fallback_to_mock and not isinstance(provider, MockProvider):
                fallback_reason = exc.reason
                provider = MockProvider()
                answer = validate_answer(provider.answer_question(ctx), len(hits))
            else:
                record_audit(db, actor_user_id=user.id, action="knowledge_answer_failed",
                             target_type="knowledge_base", target_id="-",
                             details={"reason": exc.reason})
                db.commit()
                raise HTTPException(status.HTTP_502_BAD_GATEWAY,
                                    f"Knowledge assistant unavailable: {exc.reason}") from None
        provider_name, model_name = provider.name, provider.model_name

    cited = set(answer.cited_sources)
    sources = [_source(i, h, i in cited) for i, h in enumerate(hits, start=1)]
    record_audit(db, actor_user_id=user.id, action="knowledge_question",
                 target_type="knowledge_base", target_id="-",
                 details={"question": question[:200], "provider": provider_name,
                          "insufficient_evidence": answer.insufficient_evidence,
                          "cited_chunk_ids": [s["chunk_id"] for s in sources if s["cited"]],
                          "fallback_reason": fallback_reason})
    db.commit()
    return {"question": question, "answer": answer.answer,
            "insufficient_evidence": answer.insufficient_evidence, "provider": provider_name,
            "model_name": model_name, "fallback_reason": fallback_reason, "sources": sources}
