from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.core.permissions import Permission
from app.models import AppUser
from app.services import approval_service

router = APIRouter(prefix="/access-requests", tags=["Access Requests"])


class DecisionIn(BaseModel):
    decision: Literal["approved", "rejected"]
    comments: str | None = Field(default=None, max_length=1000)


class RequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: int
    group_id: int
    status: str


@router.post("/{request_id}/decision", response_model=RequestOut)
def decide(
    request_id: int,
    body: DecisionIn,
    user: AppUser = Depends(
        require_permission(
            Permission.REQUEST_APPROVE_STANDARD, Permission.REQUEST_APPROVE_PRIVILEGED
        )
    ),
    db: Session = Depends(get_db),
):
    """Record an approve/reject decision. Does NOT provision access."""
    return approval_service.decide_request(db, user, request_id, body.decision, body.comments)
