import json

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.core.permissions import Permission
from app.models import AppUser, AuditLog, Ticket
from app.schemas.auth import UserOut
from app.schemas.common import Page

router = APIRouter(tags=["Administration"])


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_user_id: int | None
    action: str
    target_type: str
    target_id: str
    details: dict | None = None


@router.get("/audit-logs", response_model=Page[AuditLogOut])
def list_audit_logs(
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    action: str | None = Query(None, max_length=100),
    _: AppUser = Depends(require_permission(Permission.AUDIT_VIEW)),
    db: Session = Depends(get_db),
):
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(AuditLog.id.desc()).limit(limit).offset(offset)).all()
    items = [
        AuditLogOut(
            id=r.id, actor_user_id=r.actor_user_id, action=r.action, target_type=r.target_type,
            target_id=r.target_id, details=json.loads(r.details_json or "{}"),
        )
        for r in rows
    ]
    return Page(items=items, total=total, limit=limit, offset=offset)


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


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_number: str
    employee_id: int
    category: str
    priority: str
    status: str


@router.get("/tickets", response_model=Page[TicketOut])
def list_tickets(
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    _: AppUser = Depends(require_permission(Permission.TICKET_PROCESS)),
    db: Session = Depends(get_db),
):
    """Ticket queue for staff who process tickets (full ticket module is Phase 6)."""
    total = db.scalar(select(func.count()).select_from(Ticket)) or 0
    rows = db.scalars(select(Ticket).order_by(Ticket.id).limit(limit).offset(offset)).all()
    return Page(items=list(rows), total=total, limit=limit, offset=offset)
