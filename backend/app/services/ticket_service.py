"""IAM ticket management: creation, scoping, status workflow, assignment, comments."""

from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core.permissions import Permission, role_has_permission
from app.models import AppUser, Employee, Ticket, TicketComment, TicketEvent
from app.schemas.ticket import (
    OPEN_STATUSES,
    STATUS_TRANSITIONS,
    StatusChangeIn,
    TicketCreate,
    TicketUpdate,
)
from app.services.audit_service import record_audit


def is_staff(user: AppUser) -> bool:
    return role_has_permission(user.role, Permission.TICKET_PROCESS)


def _now() -> datetime:
    return datetime.now(UTC)


def scope(user: AppUser, stmt: Select) -> Select:
    """Staff see every ticket; others see tickets they raised, about themselves, or
    (managers) about their direct reports."""
    if is_staff(user):
        return stmt
    clauses = [Ticket.reported_by_user_id == user.id]
    if user.employee_id is not None:
        clauses.append(Ticket.employee_id == user.employee_id)
        if role_has_permission(user.role, Permission.EMPLOYEE_READ_REPORTS):
            reports = select(Employee.id).where(Employee.manager_id == user.employee_id)
            clauses.append(Ticket.employee_id.in_(reports))
    return stmt.where(or_(*clauses))


def get_ticket(db: Session, user: AppUser, ticket_id: int) -> Ticket:
    ticket = db.scalar(scope(user, select(Ticket)).where(Ticket.id == ticket_id))
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found.")
    return ticket


def list_tickets(db: Session, user: AppUser, *, limit: int, offset: int, search: str | None,
                 status_filter: str | None, category: str | None, priority: str | None,
                 assigned_to_me: bool, open_only: bool) -> tuple[list[Ticket], int]:
    stmt = scope(user, select(Ticket))
    if search and search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(Ticket.ticket_number.ilike(like),
                              Ticket.short_description.ilike(like),
                              Ticket.description.ilike(like)))
    if status_filter:
        stmt = stmt.where(Ticket.status == status_filter)
    if open_only:
        stmt = stmt.where(Ticket.status.in_(OPEN_STATUSES))
    if category:
        stmt = stmt.where(Ticket.category == category)
    if priority:
        stmt = stmt.where(Ticket.priority == priority)
    if assigned_to_me:
        stmt = stmt.where(Ticket.assigned_to_user_id == user.id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Ticket.id.desc()).limit(limit).offset(offset)).all()
    return list(rows), total


def _event(db: Session, ticket: Ticket, actor: AppUser | None, event_type: str,
           from_value: object = None, to_value: object = None, note: str | None = None) -> None:
    db.add(TicketEvent(ticket_id=ticket.id, actor_user_id=actor.id if actor else None,
                       event_type=event_type,
                       from_value=None if from_value is None else str(from_value)[:200],
                       to_value=None if to_value is None else str(to_value)[:200], note=note))
    ticket.updated_at = _now()


def _audit(db: Session, actor: AppUser, action: str, ticket: Ticket, **details) -> None:
    record_audit(db, actor_user_id=actor.id, action=action, target_type="ticket",
                 target_id=ticket.id, details={"ticket_number": ticket.ticket_number, **details})


def create_ticket(db: Session, actor: AppUser, data: TicketCreate) -> Ticket:
    employee_id = data.employee_id if data.employee_id is not None else actor.employee_id
    if employee_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Choose the employee this ticket is about.")
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown employee.")
    if not is_staff(actor):
        allowed = employee_id == actor.employee_id or (
            role_has_permission(actor.role, Permission.EMPLOYEE_READ_REPORTS)
            and employee.manager_id == actor.employee_id and actor.employee_id is not None
        )
        if not allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN,
                                "You can raise tickets only for yourself or your direct reports.")
    ticket = Ticket(ticket_number="PENDING", employee_id=employee_id,
                    short_description=data.short_description, description=data.description,
                    category=data.category, priority=data.priority, status="open",
                    reported_by_user_id=actor.id)
    db.add(ticket)
    db.flush()
    ticket.ticket_number = f"IAM-{100000 + ticket.id}"
    _event(db, ticket, actor, "created", to_value="open")
    _audit(db, actor, "ticket_created", ticket, category=ticket.category)
    db.commit()
    return ticket


def update_ticket(db: Session, actor: AppUser, ticket: Ticket, data: TicketUpdate) -> Ticket:
    if ticket.status == "closed":
        raise HTTPException(status.HTTP_409_CONFLICT, "Closed tickets cannot be edited.")
    changes = {k: v for k, v in data.model_dump(exclude_unset=True).items()
               if v is not None and getattr(ticket, k) != v}
    for key, value in changes.items():
        _event(db, ticket, actor, f"{key}_changed", getattr(ticket, key), value)
        setattr(ticket, key, value)
    if changes:
        _audit(db, actor, "ticket_updated", ticket, changes=changes)
        db.commit()
    return ticket


def change_status(db: Session, actor: AppUser, ticket: Ticket, data: StatusChangeIn) -> Ticket:
    target = data.status
    if target not in STATUS_TRANSITIONS[ticket.status]:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Cannot move a ticket from {ticket.status} to {target}.")
    if target == "resolved":
        if not data.resolution_notes or len(data.resolution_notes.strip()) < 10:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "Resolution notes (at least 10 characters) are required.")
        ticket.resolution_notes = data.resolution_notes.strip()
        ticket.resolved_at = _now()
    if target == "closed":
        ticket.closure_notes = (data.closure_notes or "").strip() or None
        ticket.closed_at = _now()
    if target == "in_progress" and ticket.status == "resolved":
        ticket.resolved_at = None  # reopened
    _event(db, ticket, actor, "status_changed", ticket.status, target, data.note)
    _audit(db, actor, "ticket_status_changed", ticket, before=ticket.status, after=target)
    ticket.status = target
    db.commit()
    return ticket


def assign(db: Session, actor: AppUser, ticket: Ticket, user_id: int | None) -> Ticket:
    if ticket.status == "closed":
        raise HTTPException(status.HTTP_409_CONFLICT, "Closed tickets cannot be reassigned.")
    if user_id is not None:
        assignee = db.get(AppUser, user_id)
        if assignee is None or not assignee.is_active or not is_staff(assignee):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "Tickets can only be assigned to active IAM staff.")
    _event(db, ticket, actor, "assigned", ticket.assigned_to_user_id, user_id)
    _audit(db, actor, "ticket_assigned", ticket, before=ticket.assigned_to_user_id, after=user_id)
    ticket.assigned_to_user_id = user_id
    db.commit()
    return ticket


def escalate(db: Session, actor: AppUser, ticket: Ticket, team: str, reason: str) -> Ticket:
    if ticket.status in ("resolved", "closed"):
        raise HTTPException(status.HTTP_409_CONFLICT, "Resolved or closed tickets cannot be "
                                                      "escalated; reopen first.")
    if team == "None":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose a team.")
    _event(db, ticket, actor, "escalated", ticket.escalated_to_team, team, reason)
    _audit(db, actor, "ticket_escalated", ticket, team=team, reason=reason)
    ticket.escalated_to_team = team
    ticket.escalation_count += 1
    ticket.status = "escalated"
    db.commit()
    return ticket


def add_comment(db: Session, actor: AppUser, ticket: Ticket, body: str,
                internal: bool) -> TicketComment:
    if internal and not is_staff(actor):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only IAM staff can add work notes.")
    if ticket.status == "closed":
        raise HTTPException(status.HTTP_409_CONFLICT, "Closed tickets cannot be commented on.")
    comment = TicketComment(ticket_id=ticket.id, author_user_id=actor.id, body=body.strip(),
                            is_internal=internal)
    db.add(comment)
    _event(db, ticket, actor, "work_note_added" if internal else "comment_added")
    db.commit()
    return comment


def detail(db: Session, user: AppUser, ticket: Ticket) -> dict:
    names = {u.id: u.full_name for u in db.scalars(select(AppUser)).all()}
    emp = db.get(Employee, ticket.employee_id)
    staff = is_staff(user)
    data = {c.name: getattr(ticket, c.name) for c in Ticket.__table__.columns}
    data.update(
        employee_name=emp.name, employee_number=emp.employee_number,
        reported_by_name=names.get(ticket.reported_by_user_id),
        assigned_to_name=names.get(ticket.assigned_to_user_id),
        allowed_transitions=list(STATUS_TRANSITIONS[ticket.status]) if staff else [],
        comments=[
            {"id": c.id, "author_user_id": c.author_user_id,
             "author_name": names.get(c.author_user_id), "body": c.body,
             "is_internal": c.is_internal, "created_at": c.created_at}
            for c in ticket.comments if staff or not c.is_internal
        ],
        events=[e for e in ticket.events if staff or e.event_type != "work_note_added"],
    )
    return data


def assignable_users(db: Session) -> list[dict]:
    return [{"id": u.id, "full_name": u.full_name, "role": u.role}
            for u in db.scalars(select(AppUser).where(AppUser.is_active.is_(True))
                                .order_by(AppUser.full_name)).all() if is_staff(u)]
