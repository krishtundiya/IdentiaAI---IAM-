from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.config import get_settings
from app.core.database import get_db
from app.core.permissions import Permission
from app.core.rate_limit import check_rate_limit
from app.models import AppUser
from app.schemas.knowledge import (
    AnswerOut,
    Audience,
    DocumentDetail,
    DocumentOut,
    QuestionIn,
    SearchOut,
)
from app.services import knowledge_service as svc

router = APIRouter(prefix="/knowledge", tags=["Knowledge Assistant"])
manage = require_permission(Permission.KNOWLEDGE_MANAGE)


@router.get("/meta")
def meta(user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    return {
        "examples": svc.EXAMPLE_QUESTIONS,
        "categories": svc.categories(db, user),
        "can_manage": svc.role_has_permission(user.role, Permission.KNOWLEDGE_MANAGE),
        "can_read_internal": svc.can_read_internal(user),
        "ai_provider": settings.ai_provider,
        "max_upload_mb": settings.knowledge_max_upload_mb,
        "allowed_types": [".pdf", ".docx"],
    }


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(search: str | None = Query(default=None, max_length=100),
                   category: str | None = Query(default=None, max_length=80),
                   user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.list_documents(db, user, search, category)


@router.get("/documents/{doc_id}", response_model=DocumentDetail)
def get_document(doc_id: int, user: AppUser = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    return svc.detail(db, svc.get_document(db, user, doc_id))


@router.post("/documents", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(min_length=3, max_length=200),
    category: str = Form(min_length=2, max_length=80),
    audience: Audience = Form("all"),
    description: str | None = Form(default=None, max_length=1000),
    user: AppUser = Depends(manage),
    db: Session = Depends(get_db),
):
    """Upload a fictional SOP (PDF or DOCX). System Administrator only."""
    limit = get_settings().knowledge_max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)  # read at most one byte past the limit
    doc = svc.upload(db, user, filename=file.filename or "", data=data, title=title.strip(),
                     category=category.strip(), audience=audience,
                     description=(description or "").strip() or None)
    return svc.to_out(db, doc)


@router.delete("/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(doc_id: int, user: AppUser = Depends(manage), db: Session = Depends(get_db)):
    svc.delete(db, user, svc.get_document(db, user, doc_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/search", response_model=SearchOut)
def search(body: QuestionIn, user: AppUser = Depends(get_current_user),
           db: Session = Depends(get_db)):
    """Keyword (BM25) retrieval only; no AI involved."""
    return {"query": body.question, "results": svc.search(db, user, body.question)}


@router.post("/ask", response_model=AnswerOut)
def ask(body: QuestionIn, user: AppUser = Depends(get_current_user),
        db: Session = Depends(get_db)):
    """Answer from retrieved SOP chunks only, with citations to those chunks."""
    check_rate_limit(f"kb:{user.id}", get_settings().ai_requests_per_minute)
    return svc.ask(db, user, body.question)
