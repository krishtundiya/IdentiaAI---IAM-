from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.ai.schemas import ESCALATION_TEAMS, PRIORITIES, TICKET_CATEGORIES
from app.api.deps import get_current_user, require_permission
from app.core.config import get_settings
from app.core.database import get_db
from app.core.permissions import Permission
from app.core.rate_limit import check_rate_limit
from app.models import AppUser
from app.schemas.common import Page
from app.schemas.ticket import (
    STATUS_TRANSITIONS,
    AIResultOut,
    AssignIn,
    CommentIn,
    EscalateIn,
    FeedbackIn,
    StatusChangeIn,
    TicketCreate,
    TicketDetail,
    TicketOut,
    TicketStatus,
    TicketUpdate,
)
from app.services import ticket_ai_service as ai
from app.services import ticket_service as svc

router = APIRouter(prefix="/tickets", tags=["IAM Tickets"])
staff = require_permission(Permission.TICKET_PROCESS)


@router.get("/meta")
def meta(user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    """Reference values for forms and filters."""
    return {
        "categories": TICKET_CATEGORIES,
        "priorities": PRIORITIES,
        "statuses": list(STATUS_TRANSITIONS),
        "escalation_teams": [t for t in ESCALATION_TEAMS if t != "None"],
        "assignees": svc.assignable_users(db) if svc.is_staff(user) else [],
        "ai_provider": get_settings().ai_provider,
    }


@router.get("", response_model=Page[TicketOut])
def list_tickets(
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    search: str | None = Query(None, max_length=100),
    status_filter: TicketStatus | None = Query(None, alias="status"),
    category: str | None = Query(None, max_length=80),
    priority: str | None = Query(None, max_length=20),
    assigned_to_me: bool = False,
    open_only: bool = False,
    user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows, total = svc.list_tickets(db, user, limit=limit, offset=offset, search=search,
                                   status_filter=status_filter, category=category,
                                   priority=priority, assigned_to_me=assigned_to_me,
                                   open_only=open_only)
    return Page(items=rows, total=total, limit=limit, offset=offset)


@router.post("", response_model=TicketDetail, status_code=status.HTTP_201_CREATED)
def create(body: TicketCreate, user: AppUser = Depends(get_current_user),
           db: Session = Depends(get_db)):
    ticket = svc.create_ticket(db, user, body)
    return svc.detail(db, user, ticket)


@router.get("/{ticket_id}", response_model=TicketDetail)
def get(ticket_id: int, user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.detail(db, user, svc.get_ticket(db, user, ticket_id))


@router.patch("/{ticket_id}", response_model=TicketDetail)
def update(ticket_id: int, body: TicketUpdate, user: AppUser = Depends(staff),
           db: Session = Depends(get_db)):
    ticket = svc.update_ticket(db, user, svc.get_ticket(db, user, ticket_id), body)
    return svc.detail(db, user, ticket)


@router.post("/{ticket_id}/status", response_model=TicketDetail)
def change_status(ticket_id: int, body: StatusChangeIn, user: AppUser = Depends(staff),
                  db: Session = Depends(get_db)):
    ticket = svc.change_status(db, user, svc.get_ticket(db, user, ticket_id), body)
    return svc.detail(db, user, ticket)


@router.post("/{ticket_id}/assign", response_model=TicketDetail)
def assign(ticket_id: int, body: AssignIn, user: AppUser = Depends(staff),
           db: Session = Depends(get_db)):
    ticket = svc.assign(db, user, svc.get_ticket(db, user, ticket_id), body.user_id)
    return svc.detail(db, user, ticket)


@router.post("/{ticket_id}/escalate", response_model=TicketDetail)
def escalate(ticket_id: int, body: EscalateIn, user: AppUser = Depends(staff),
             db: Session = Depends(get_db)):
    ticket = svc.escalate(db, user, svc.get_ticket(db, user, ticket_id), body.team, body.reason)
    return svc.detail(db, user, ticket)


@router.post("/{ticket_id}/comments", response_model=TicketDetail,
             status_code=status.HTTP_201_CREATED)
def comment(ticket_id: int, body: CommentIn, user: AppUser = Depends(get_current_user),
            db: Session = Depends(get_db)):
    ticket = svc.get_ticket(db, user, ticket_id)
    svc.add_comment(db, user, ticket, body.body, body.internal)
    db.refresh(ticket)
    return svc.detail(db, user, ticket)


@router.post("/{ticket_id}/analyze", response_model=AIResultOut,
             status_code=status.HTTP_201_CREATED)
def analyze(ticket_id: int, user: AppUser = Depends(staff), db: Session = Depends(get_db)):
    """Run AI analysis. Produces a suggestion only; the ticket itself is not changed."""
    check_rate_limit(f"ai:{user.id}", get_settings().ai_requests_per_minute)
    result = ai.analyze(db, user, svc.get_ticket(db, user, ticket_id))
    return ai.to_out(result)


@router.get("/{ticket_id}/ai-results", response_model=list[AIResultOut])
def ai_results(ticket_id: int, user: AppUser = Depends(staff), db: Session = Depends(get_db)):
    return ai.list_results(db, svc.get_ticket(db, user, ticket_id))


@router.post("/{ticket_id}/ai-results/{result_id}/feedback", response_model=AIResultOut)
def feedback(ticket_id: int, result_id: int, body: FeedbackIn, user: AppUser = Depends(staff),
             db: Session = Depends(get_db)):
    ticket = svc.get_ticket(db, user, ticket_id)
    return ai.to_out(ai.record_feedback(db, user, ticket, result_id, body))
