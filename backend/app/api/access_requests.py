from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.database import get_db
from app.core.permissions import Permission
from app.models import AppUser
from app.schemas.access_request import (
    AccessRequestCreate,
    AccessRequestDetail,
    AccessRequestSummary,
    CancelRequestIn,
    DecisionIn,
    RequestScope,
    RequestStatus,
    RequestType,
)
from app.schemas.common import Page
from app.services import access_request_service as svc
from app.services import approval_service

router = APIRouter(prefix="/access-requests", tags=["Access Requests"])


@router.get("", response_model=Page[AccessRequestSummary])
def list_requests(
    scope: RequestScope = "mine",
    status_: RequestStatus | None = Query(default=None, alias="status"),
    request_type: RequestType | None = None,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """mine: raised by or for me. approvals: awaiting my decision. all: everything in scope."""
    items, total = svc.list_requests(db, user, scope=scope, status_=status_,
                                     request_type=request_type, limit=limit, offset=offset)
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.post("", response_model=AccessRequestDetail, status_code=status.HTTP_201_CREATED)
def create_request(body: AccessRequestCreate,
                   user: AppUser = Depends(require_permission(Permission.REQUEST_SUBMIT)),
                   db: Session = Depends(get_db)):
    return svc.to_detail(db, user, svc.create(db, user, body))


@router.get("/{request_id}", response_model=AccessRequestDetail)
def get_request(request_id: int, user: AppUser = Depends(get_current_user),
                db: Session = Depends(get_db)):
    return svc.to_detail(db, user, svc.get_request(db, user, request_id))


@router.post("/{request_id}/decision", response_model=AccessRequestDetail)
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
    """Record an approve/reject decision for the current stage. Does NOT provision access."""
    req = approval_service.decide_request(db, user, request_id, body.decision, body.comments)
    return svc.to_detail(db, user, req)


@router.post("/{request_id}/cancel", response_model=AccessRequestDetail)
def cancel(request_id: int, body: CancelRequestIn, user: AppUser = Depends(get_current_user),
           db: Session = Depends(get_db)):
    req = svc.cancel(db, user, svc.get_request(db, user, request_id), body.reason)
    return svc.to_detail(db, user, req)


@router.post("/{request_id}/provision", response_model=AccessRequestDetail)
def provision(request_id: int,
              user: AppUser = Depends(require_permission(Permission.REQUEST_FULFIL)),
              db: Session = Depends(get_db)):
    """Validate policy, then apply an approved request to the target system."""
    req = svc.provision(db, user, svc.get_request(db, user, request_id))
    return svc.to_detail(db, user, req)
