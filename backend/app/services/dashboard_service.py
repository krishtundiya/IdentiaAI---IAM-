"""Database-backed dashboard metrics. No hardcoded figures."""

import json
from datetime import UTC

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import Permission, role_has_permission
from app.models import (
    AccessGroup,
    AccessRequest,
    Application,
    AppUser,
    AuditLog,
    Department,
    Employee,
    Ticket,
    Workflow,
)
from app.services.approval_service import PRIVILEGED_RISK_LEVELS

OPEN_TICKET_STATUSES = ("open", "in_progress", "escalated")
HIGH_RISK_SEVERITIES = ("high", "critical")


def _counts(db: Session, column) -> list[dict]:
    rows = db.execute(select(column, func.count()).group_by(column).order_by(column)).all()
    return [{"label": str(label), "count": count} for label, count in rows]


def pending_approvals_for(db: Session, user: AppUser) -> int:
    """Pending requests this user is actually allowed to decide (mirrors approval rules)."""
    stmt = (
        select(func.count(AccessRequest.id))
        .join(AccessGroup, AccessGroup.id == AccessRequest.group_id)
        .join(Employee, Employee.id == AccessRequest.employee_id)
        .where(AccessRequest.status == "pending", AccessRequest.requested_by != user.id)
    )
    if user.employee_id is not None:
        stmt = stmt.where(AccessRequest.employee_id != user.employee_id)
    can_priv = role_has_permission(user.role, Permission.REQUEST_APPROVE_PRIVILEGED)
    can_std = role_has_permission(user.role, Permission.REQUEST_APPROVE_STANDARD)
    if not can_std and not can_priv:
        return 0
    if not can_priv:
        stmt = stmt.where(AccessGroup.risk_level.not_in(PRIVILEGED_RISK_LEVELS))
    if not role_has_permission(user.role, Permission.EMPLOYEE_READ_ALL):
        if user.employee_id is None:
            return 0
        stmt = stmt.where(Employee.manager_id == user.employee_id)
    return db.scalar(stmt) or 0


def build_summary(db: Session, user: AppUser) -> dict:
    total = db.scalar(select(func.count(Employee.id))) or 0
    active = db.scalar(
        select(func.count(Employee.id)).where(Employee.employment_status == "active")
    ) or 0
    from app.services.risk_service import identity_scores

    risk_levels = identity_scores(db)
    metrics = {
        "total_identities": total,
        "active_identities": active,
        "inactive_identities": total - active,
        "applications": db.scalar(
            select(func.count(Application.id)).where(Application.is_active.is_(True))
        ) or 0,
        "pending_access_requests": db.scalar(
            select(func.count(AccessRequest.id)).where(AccessRequest.status == "pending")
        ) or 0,
        "pending_approvals": pending_approvals_for(db, user),
        "open_tickets": db.scalar(
            select(func.count(Ticket.id)).where(Ticket.status.in_(OPEN_TICKET_STATUSES))
        ) or 0,
        "failed_workflows": db.scalar(
            select(func.count(Workflow.id)).where(Workflow.status == "failed")
        ) or 0,
        # From the stored rule findings (Phase 11 analytics): identities at high/critical.
        "high_risk_identities": sum(1 for i in risk_levels if i["level"] in HIGH_RISK_SEVERITIES),
    }
    dept_rows = db.execute(
        select(Department.name, func.count(Employee.id))
        .join(Employee, Employee.department_id == Department.id, isouter=True)
        .group_by(Department.name)
        .order_by(Department.name)
    ).all()
    charts = {
        "ticket_categories": _counts(db, Ticket.category),
        "department_identities": [{"label": n, "count": c} for n, c in dept_rows],
        "risk_severity": [{"label": lv, "count": sum(1 for i in risk_levels if i["level"] == lv)}
                          for lv in ("critical", "high", "medium", "low")],
        "workflow_statuses": _counts(db, Workflow.status),
    }
    recent: list[dict] | None = None
    if role_has_permission(user.role, Permission.AUDIT_VIEW):
        rows = db.execute(
            select(AuditLog, AppUser.full_name)
            .join(AppUser, AppUser.id == AuditLog.actor_user_id, isouter=True)
            .order_by(AuditLog.id.desc()).limit(8)).all()
        recent = [
            {
                "id": r.id, "action": r.action, "target_type": r.target_type,
                "target_id": r.target_id, "actor_user_id": r.actor_user_id,
                "actor_name": actor_name,
                "created_at": r.created_at.replace(tzinfo=r.created_at.tzinfo or UTC),
                "details": json.loads(r.details_json or "{}"),
            }
            for r, actor_name in rows
        ]
    return {"metrics": metrics, "charts": charts, "recent_activity": recent}
