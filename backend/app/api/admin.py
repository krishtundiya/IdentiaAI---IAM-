from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.core.permissions import Permission
from app.models import AppUser
from app.schemas.auth import AccountUpdateIn, PasswordResetIn, PasswordResetOut, UserOut
from app.schemas.common import Page
from app.services import account_service, audit_query

router = APIRouter(tags=["Administration"])


class AuditLogOut(BaseModel):
    id: int
    created_at: datetime
    actor_user_id: int | None
    actor_name: str | None
    actor_email: str | None
    actor_role: str | None
    action: str
    result: str
    target_type: str
    target_id: str
    employee_id: int | None
    employee_name: str | None
    employee_number: str | None
    related_type: str | None
    related_id: str | None
    before: Any = None
    after: Any = None
    details: dict | None = None


class AuditLogDetail(AuditLogOut):
    entity_history: list[AuditLogOut]
    related_history: list[AuditLogOut]


class AuditFacets(BaseModel):
    actions: list[str]
    target_types: list[str]
    results: list[str]
    related_types: list[str]
    actors: list[dict]


def audit_filters(
    q: str | None = Query(None, max_length=200, description="Free text: action, target id, details"),
    action: str | None = Query(None, max_length=100, description="Exact action, or prefix ending in *"),
    actor_user_id: int | None = None,
    target_type: str | None = Query(None, max_length=80),
    target_id: str | None = Query(None, max_length=80),
    employee_id: int | None = None,
    result: str | None = Query(None, pattern="^(success|failure|denied)$"),
    related_type: str | None = Query(None, pattern="^(access_request|ticket|workflow)$"),
    related_id: str | None = Query(None, max_length=80),
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "date_from must be on or before date_to.")
    return {"q": q, "action": action, "actor_user_id": actor_user_id,
            "target_type": target_type, "target_id": target_id, "employee_id": employee_id,
            "result": result, "related_type": related_type, "related_id": related_id,
            "date_from": date_from, "date_to": date_to}


auditor = require_permission(Permission.AUDIT_VIEW)


@router.get("/audit-logs", response_model=Page[AuditLogOut])
def list_audit_logs(
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    filters: dict = Depends(audit_filters),
    _: AppUser = Depends(auditor),
    db: Session = Depends(get_db),
):
    """Audit search (System Administrator). Entries are append-only: there is no
    update or delete endpoint, and the database rejects such changes."""
    items, total = audit_query.search(db, limit, offset, **filters)
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/audit-logs/facets", response_model=AuditFacets)
def audit_facets(_: AppUser = Depends(auditor), db: Session = Depends(get_db)):
    return audit_query.facets(db)


@router.get("/audit-logs/export")
def export_audit_logs(filters: dict = Depends(audit_filters), user: AppUser = Depends(auditor),
                      db: Session = Depends(get_db)):
    body, _rows = audit_query.export(db, user, **filters)
    return Response(content=body, media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": 'attachment; filename="audit-log.csv"'})


@router.get("/audit-logs/{entry_id}", response_model=AuditLogDetail)
def audit_log_detail(entry_id: int, _: AppUser = Depends(auditor),
                     db: Session = Depends(get_db)):
    return audit_query.detail(db, entry_id)


@router.get("/admin/users", response_model=Page[UserOut])
def list_app_users(
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    _: AppUser = Depends(require_permission(Permission.USER_ADMIN)),
    db: Session = Depends(get_db),
):
    total = db.scalar(select(func.count()).select_from(AppUser)) or 0
    rows = db.scalars(select(AppUser).order_by(AppUser.id).limit(limit).offset(offset)).all()
    return Page(items=list(rows), total=total, limit=limit, offset=offset)


@router.patch("/admin/users/{user_id}", response_model=UserOut)
def update_app_user(user_id: int, body: AccountUpdateIn,
                    actor: AppUser = Depends(require_permission(Permission.USER_ADMIN)),
                    db: Session = Depends(get_db)):
    """Enable or disable a login account, or change its role. Audited with a reason."""
    return account_service.update_account(db, actor, user_id, is_active=body.is_active,
                                          role=body.role, reason=body.reason.strip())


@router.post("/admin/users/{user_id}/reset-password", response_model=PasswordResetOut)
def reset_app_user_password(user_id: int, body: PasswordResetIn,
                            actor: AppUser = Depends(require_permission(Permission.USER_ADMIN)),
                            db: Session = Depends(get_db)):
    """Set a random temporary password, shown once, and end the account's sessions."""
    temporary = account_service.reset_password(db, actor, user_id, body.reason.strip())
    return PasswordResetOut(temporary_password=temporary)

