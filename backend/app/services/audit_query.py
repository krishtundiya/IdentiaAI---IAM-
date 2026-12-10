"""Audit search, entity history and CSV export (System Administrator only)."""

import json
from datetime import UTC, date, datetime, time, timedelta

from fastapi import HTTPException, status
from sqlalchemy import Select, String, cast, func, or_, select
from sqlalchemy.orm import Session

from app.models import AppUser, AuditLog, Employee
from app.services.audit_service import record_audit
from app.services.export_util import to_csv

EXPORT_LIMIT = 10_000

EXPORT_COLUMNS = [
    ("id", "id"), ("created_at", "timestamp"), ("actor_email", "actor"),
    ("actor_role", "actor_role"), ("action", "action"), ("result", "result"),
    ("target_type", "target_type"), ("target_id", "target_id"),
    ("employee_number", "employee_number"), ("employee_name", "employee"),
    ("related_type", "related_type"), ("related_id", "related_id"),
    ("before", "previous_state"), ("after", "new_state"), ("details", "details"),
]


def _start(d: date) -> datetime:
    return datetime.combine(d, time.min, tzinfo=UTC)


def filtered(*, q: str | None = None, action: str | None = None,
             actor_user_id: int | None = None, target_type: str | None = None,
             target_id: str | None = None, employee_id: int | None = None,
             result: str | None = None, related_type: str | None = None,
             related_id: str | None = None, date_from: date | None = None,
             date_to: date | None = None) -> Select:
    stmt = select(AuditLog)
    if action:
        # "ticket_*" matches every ticket action; otherwise an exact action name.
        stmt = stmt.where(AuditLog.action.startswith(action[:-1], autoescape=True)
                          if action.endswith("*") else AuditLog.action == action)
    if actor_user_id is not None:
        stmt = stmt.where(AuditLog.actor_user_id == actor_user_id)
    if target_type:
        stmt = stmt.where(AuditLog.target_type == target_type)
    if target_id:
        stmt = stmt.where(AuditLog.target_id == target_id)
    if employee_id is not None:
        stmt = stmt.where(AuditLog.employee_id == employee_id)
    if result:
        stmt = stmt.where(AuditLog.result == result)
    if related_type:
        stmt = stmt.where(AuditLog.related_type == related_type)
    if related_id:
        stmt = stmt.where(AuditLog.related_id == related_id)
    if date_from:
        stmt = stmt.where(AuditLog.created_at >= _start(date_from))
    if date_to:  # inclusive: the whole of that day
        stmt = stmt.where(AuditLog.created_at < _start(date_to + timedelta(days=1)))
    if q:
        term = q.strip()
        stmt = stmt.where(or_(
            AuditLog.action.contains(term, autoescape=True),
            AuditLog.target_id == term,
            AuditLog.details_json.contains(term, autoescape=True),
            cast(AuditLog.id, String) == term,
        ))
    return stmt


def _people(db: Session, rows: list[AuditLog]) -> tuple[dict, dict]:
    uids = {r.actor_user_id for r in rows if r.actor_user_id}
    eids = {r.employee_id for r in rows if r.employee_id}
    users = {u.id: u for u in db.scalars(select(AppUser).where(AppUser.id.in_(uids)))} \
        if uids else {}
    emps = {e.id: e for e in db.scalars(select(Employee).where(Employee.id.in_(eids)))} \
        if eids else {}
    return users, emps


def _utc(dt: datetime) -> datetime:
    """SQLite returns naive values; audit timestamps are stored in UTC."""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


def _load(raw: str | None):
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return raw


def to_dicts(db: Session, rows: list[AuditLog]) -> list[dict]:
    users, emps = _people(db, rows)
    out = []
    for r in rows:
        u, e = users.get(r.actor_user_id), emps.get(r.employee_id)
        out.append({
            "id": r.id, "created_at": _utc(r.created_at), "actor_user_id": r.actor_user_id,
            "actor_name": u.full_name if u else ("system" if r.actor_user_id is None else None),
            "actor_email": u.email if u else None, "actor_role": u.role if u else None,
            "action": r.action, "result": r.result, "target_type": r.target_type,
            "target_id": r.target_id, "employee_id": r.employee_id,
            "employee_name": e.name if e else None,
            "employee_number": e.employee_number if e else None,
            "related_type": r.related_type, "related_id": r.related_id,
            "before": _load(r.before_json), "after": _load(r.after_json),
            "details": _load(r.details_json) or {},
        })
    return out


def search(db: Session, limit: int, offset: int, **filters) -> tuple[list[dict], int]:
    stmt = filtered(**filters)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(AuditLog.id.desc()).limit(limit).offset(offset)).all()
    return to_dicts(db, list(rows)), total


def detail(db: Session, entry_id: int) -> dict:
    row = db.get(AuditLog, entry_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Audit entry not found.")
    out = to_dicts(db, [row])[0]
    same_target = filtered(target_type=row.target_type, target_id=row.target_id)
    history = db.scalars(same_target.where(AuditLog.id != row.id)
                         .order_by(AuditLog.id.desc()).limit(20)).all()
    out["entity_history"] = to_dicts(db, list(history))
    if row.related_type and row.related_id:
        related = filtered(related_type=row.related_type, related_id=row.related_id)
        out["related_history"] = to_dicts(db, list(db.scalars(
            related.where(AuditLog.id != row.id).order_by(AuditLog.id.desc()).limit(20))))
    else:
        out["related_history"] = []
    return out


def facets(db: Session) -> dict:
    def distinct(col):
        return [v for v in db.scalars(select(col).distinct().order_by(col)) if v]
    actor_ids = [v for v in db.scalars(select(AuditLog.actor_user_id).distinct()) if v]
    actors = db.scalars(select(AppUser).where(AppUser.id.in_(actor_ids))
                        .order_by(AppUser.full_name)).all() if actor_ids else []
    return {"actions": distinct(AuditLog.action), "target_types": distinct(AuditLog.target_type),
            "results": distinct(AuditLog.result), "related_types": distinct(AuditLog.related_type),
            "actors": [{"id": a.id, "name": a.full_name, "email": a.email} for a in actors]}


def export(db: Session, actor: AppUser, **filters) -> tuple[str, int]:
    stmt = filtered(**filters)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    if total > EXPORT_LIMIT:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            f"{total} entries match; narrow the filters to at most "
                            f"{EXPORT_LIMIT} before exporting.")
    rows = to_dicts(db, list(db.scalars(stmt.order_by(AuditLog.id))))
    for r in rows:  # flatten structured fields into readable JSON text
        for k in ("before", "after", "details"):
            r[k] = None if r[k] is None else json.dumps(r[k], default=str, sort_keys=True)
    body = to_csv(EXPORT_COLUMNS, rows)
    record_audit(db, actor_user_id=actor.id, action="audit_exported", target_type="audit_log",
                 target_id="-", details={"filters": {k: v for k, v in filters.items() if v},
                                         "rows": len(rows)})
    db.commit()
    return body, len(rows)
