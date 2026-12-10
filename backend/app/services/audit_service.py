"""Append-only audit trail.

Every sensitive action goes through `record_audit`, which derives the common fields
(result, previous/new state, related request/ticket/workflow, affected identity) the same
way for all modules. Rows can't be changed or deleted by the application: an ORM guard
rejects updates/deletes and, on SQLite, database triggers reject them too. Only the
development seed/reset path may lift that, through `audit_maintenance`.
"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from sqlalchemy import DDL, event, text
from sqlalchemy.orm import Session

from app.models import AuditLog

DENIED_ACTIONS = {"login_throttled", "knowledge_upload_rejected", "access_request_policy_blocked"}
RELATED_TYPES = ("access_request", "ticket", "workflow")
_RELATED_KEYS = {"access_request_id": "access_request", "request_id": "access_request",
                 "ticket_id": "ticket", "workflow_id": "workflow"}

TRIGGERS = {
    "audit_logs_no_update": "CREATE TRIGGER IF NOT EXISTS audit_logs_no_update BEFORE UPDATE "
                            "ON audit_logs BEGIN SELECT RAISE(ABORT, "
                            "'audit_logs is append-only'); END",
    "audit_logs_no_delete": "CREATE TRIGGER IF NOT EXISTS audit_logs_no_delete BEFORE DELETE "
                            "ON audit_logs BEGIN SELECT RAISE(ABORT, "
                            "'audit_logs is append-only'); END",
}

_maintenance: ContextVar[bool] = ContextVar("audit_maintenance", default=False)


class AuditImmutableError(RuntimeError):
    pass


def _guard(_mapper, _conn, _target) -> None:
    if not _maintenance.get():
        raise AuditImmutableError("Audit entries are append-only.")


event.listen(AuditLog, "before_update", _guard)
event.listen(AuditLog, "before_delete", _guard)
for _ddl in TRIGGERS.values():  # also created by Base.metadata.create_all (tests, fresh DBs)
    event.listen(AuditLog.__table__, "after_create", DDL(_ddl).execute_if(dialect="sqlite"))


@contextmanager
def audit_maintenance(db: Session) -> Iterator[None]:
    """Development seed/reset only: temporarily allow changing audit rows."""
    sqlite = db.get_bind().dialect.name == "sqlite"
    db.flush()
    if sqlite:
        for name in TRIGGERS:
            db.execute(text(f"DROP TRIGGER IF EXISTS {name}"))
    token = _maintenance.set(True)
    try:
        yield
        db.flush()
    finally:
        _maintenance.reset(token)
        if sqlite:
            for ddl in TRIGGERS.values():
                db.execute(text(ddl))


def infer_result(action: str) -> str:
    if action.endswith("_denied") or action in DENIED_ACTIONS:
        return "denied"
    if "failed" in action:
        return "failure"
    return "success"


def _state(value: Any) -> str | None:
    return None if value is None else json.dumps(value, default=str)


def record_audit(
    db: Session,
    *,
    actor_user_id: int | None,
    action: str,
    target_type: str,
    target_id: object,
    details: dict[str, Any] | None = None,
    result: str | None = None,
    before: Any = None,
    after: Any = None,
    related: tuple[str, object] | None = None,
    employee_id: int | None = None,
) -> None:
    """Append an audit entry to the session. The caller owns the commit.

    Never pass passwords, tokens or other secrets in `details`. Previous/new state come
    from `before`/`after`, or from the conventional `before`, `after`/`changes` keys of
    `details`; the related record and identity are derived from the target and details.
    """
    details = details or {}
    if before is None:
        before = details.get("before")
    if after is None:
        after = details.get("after", details.get("changes"))
    if related is None:
        if target_type in RELATED_TYPES:
            related = (target_type, target_id)
        else:
            related = next(((t, details[k]) for k, t in _RELATED_KEYS.items()
                            if details.get(k) is not None), None)
    if employee_id is None:
        if target_type == "employee":
            employee_id = int(target_id) if str(target_id).isdigit() else None
        elif isinstance(details.get("employee_id"), int):
            employee_id = details["employee_id"]
    db.add(
        AuditLog(
            actor_user_id=actor_user_id,
            action=action,
            target_type=target_type,
            target_id=str(target_id),
            details_json=json.dumps(details, default=str),
            result=result or infer_result(action),
            before_json=_state(before),
            after_json=_state(after),
            related_type=related[0] if related else None,
            related_id=str(related[1]) if related else None,
            employee_id=employee_id,
        )
    )
