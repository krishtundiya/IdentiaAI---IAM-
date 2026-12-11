"""Simulated Active Directory administration.

Everything here changes rows in the local IDENTIA AI database only. There is no
LDAP/AD connection and no command execution of any kind.
"""

import json
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import Select, exists, func, or_, select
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
    EmployeeGroup,
    OrganizationalUnit,
)
from app.schemas.directory import DirectoryUserCreate, DirectoryUserUpdate
from app.schemas.employee import EmployeeCreate
from app.services import employee_service
from app.services.approval_service import PRIVILEGED_RISK_LEVELS
from app.services.audit_service import record_audit

# Identity states whose directory account may be enabled by an ordinary action.
ENABLEABLE_STATUSES = ("active", "on_leave")
# Directory edits plus grants/removals applied by access requests, workflows and reviews.
MEMBERSHIP_ACTIONS = ("group_member_added", "group_member_removed",
                      "access_provisioned", "access_revoked")


def _now() -> datetime:
    return datetime.now(UTC)


def _as_aware(value: datetime | None) -> datetime | None:
    # SQLite returns naive datetimes; treat them as UTC.
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def get_user(db: Session, employee_id: int) -> Employee:
    emp = db.get(Employee, employee_id)
    if emp is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Directory user not found.")
    return emp


def _audit(db: Session, actor: AppUser, action: str, emp: Employee, **details) -> None:
    record_audit(db, actor_user_id=actor.id, action=action, target_type="employee",
                 target_id=emp.id, details={"simulated": True, **details})


def _privileged_member_clause():
    return exists().where(
        EmployeeGroup.employee_id == Employee.id,
        EmployeeGroup.status == "active",
        EmployeeGroup.group_id == AccessGroup.id,
        AccessGroup.risk_level.in_(PRIVILEGED_RISK_LEVELS),
    )


def filtered_users(
    *,
    search: str | None = None,
    ou_id: int | None = None,
    department_id: int | None = None,
    enabled: bool | None = None,
    locked: bool | None = None,
    group_id: int | None = None,
    privileged: bool | None = None,
    inactive_days: int | None = None,
) -> Select:
    stmt = select(Employee)
    if search and search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(Employee.name.ilike(like), Employee.ad_username.ilike(like),
                              Employee.email.ilike(like)))
    if ou_id is not None:
        stmt = stmt.where(Employee.ou_id == ou_id)
    if department_id is not None:
        stmt = stmt.where(Employee.department_id == department_id)
    if enabled is not None:
        stmt = stmt.where(Employee.ad_account_enabled.is_(enabled))
    if locked is not None:
        stmt = stmt.where(Employee.ad_account_locked.is_(locked))
    if group_id is not None:
        stmt = stmt.where(exists().where(EmployeeGroup.employee_id == Employee.id,
                                         EmployeeGroup.group_id == group_id,
                                         EmployeeGroup.status == "active"))
    if privileged is not None:
        clause = _privileged_member_clause()
        stmt = stmt.where(clause if privileged else ~clause)
    if inactive_days is not None:
        cutoff = _now() - timedelta(days=inactive_days)
        stmt = stmt.where(
            Employee.ad_account_enabled.is_(True),
            or_(Employee.ad_last_logon_at.is_(None), Employee.ad_last_logon_at < cutoff),
        )
    return stmt


def page(db: Session, stmt: Select, limit: int, offset: int) -> tuple[list[Employee], int]:
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Employee.ad_username).limit(limit).offset(offset)).all()
    return list(rows), total


def user_detail(db: Session, emp: Employee) -> dict:
    ou = db.get(OrganizationalUnit, emp.ou_id) if emp.ou_id else None
    priv = db.scalar(
        select(func.count(EmployeeGroup.id))
        .join(AccessGroup, AccessGroup.id == EmployeeGroup.group_id)
        .where(EmployeeGroup.employee_id == emp.id, EmployeeGroup.status == "active",
               AccessGroup.risk_level.in_(PRIVILEGED_RISK_LEVELS))
    )
    data = {c.name: getattr(emp, c.name) for c in Employee.__table__.columns}
    data.update(ou_distinguished_name=ou.distinguished_name if ou else None,
                department_name=db.get(Department, emp.department_id).name,
                privileged_group_count=priv or 0)
    return data


def _check_ou(db: Session, ou_id: int) -> OrganizationalUnit:
    ou = db.get(OrganizationalUnit, ou_id)
    if ou is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown organisational unit.")
    return ou


def create_user(db: Session, actor: AppUser, data: DirectoryUserCreate) -> Employee:
    ou = _check_ou(db, data.ou_id)
    emp = employee_service.create_employee(
        db, actor, EmployeeCreate(**data.model_dump(exclude={"ou_id"}))
    )
    emp.ou_id = ou.id
    emp.ad_account_enabled = True
    emp.ad_must_change_password = True  # initial password is never known to anyone
    emp.ad_password_last_set = _now()
    _audit(db, actor, "directory_user_created", emp, ou=ou.distinguished_name)
    db.commit()
    return emp


def update_user(db: Session, actor: AppUser, emp_id: int, data: DirectoryUserUpdate) -> Employee:
    emp = get_user(db, emp_id)
    changes = {k: v for k, v in data.model_dump(exclude_unset=True).items()
               if getattr(emp, k) != v}
    if "ou_id" in changes:
        if changes["ou_id"] is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "An OU is required.")
        _check_ou(db, changes["ou_id"])
    if not changes:
        return emp
    before = {k: getattr(emp, k) for k in changes}
    for k, v in changes.items():
        setattr(emp, k, v)
    _audit(db, actor, "directory_user_modified", emp, before=before, after=changes)
    db.commit()
    return emp


def enable(db: Session, actor: AppUser, emp_id: int, reason: str, override: bool) -> Employee:
    emp = get_user(db, emp_id)
    if emp.ad_account_enabled:
        raise HTTPException(status.HTTP_409_CONFLICT, "Account is already enabled.")
    if emp.employment_status not in ENABLEABLE_STATUSES:
        if not override:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Identity is {emp.employment_status}. Reactivate the identity first, or a "
                "System Administrator may use an audited override.",
            )
        if not role_has_permission(actor.role, Permission.DIRECTORY_OVERRIDE):
            _audit(db, actor, "directory_enable_override_denied", emp, reason=reason)
            db.commit()
            raise HTTPException(status.HTTP_403_FORBIDDEN,
                                "Only a System Administrator may override this rule.")
    emp.ad_account_enabled = True
    _audit(db, actor, "directory_account_enabled", emp, reason=reason,
           override=emp.employment_status not in ENABLEABLE_STATUSES,
           employment_status=emp.employment_status)
    db.commit()
    return emp


def disable(db: Session, actor: AppUser, emp_id: int, reason: str) -> Employee:
    emp = get_user(db, emp_id)
    if not emp.ad_account_enabled:
        raise HTTPException(status.HTTP_409_CONFLICT, "Account is already disabled.")
    emp.ad_account_enabled = False  # lock state is deliberately left untouched
    _audit(db, actor, "directory_account_disabled", emp, reason=reason)
    db.commit()
    return emp


def set_lock(db: Session, actor: AppUser, emp_id: int, locked: bool, reason: str) -> Employee:
    emp = get_user(db, emp_id)
    if emp.ad_account_locked == locked:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Account is already {'locked' if locked else 'unlocked'}.")
    emp.ad_account_locked = locked  # never changes enabled/disabled
    _audit(db, actor, "directory_account_locked" if locked else "directory_account_unlocked",
           emp, reason=reason)
    db.commit()
    return emp


def reset_password(db: Session, actor: AppUser, emp_id: int, reason: str) -> dict:
    """Simulate a reset: record the event and force a change at next logon.

    No password is generated, returned or stored, so nothing secret can leak.
    """
    emp = get_user(db, emp_id)
    if not emp.ad_account_enabled:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Account is disabled. Enable it before resetting the password.")
    emp.ad_password_last_set = _now()
    emp.ad_must_change_password = True
    _audit(db, actor, "directory_password_reset", emp, reason=reason)
    db.commit()
    return {
        "message": "Simulated password reset recorded. In a real directory the user would "
                   "receive a one-time credential through an approved channel.",
        "must_change_password": True,
        "password_last_set": emp.ad_password_last_set,
    }


def list_ous(db: Session) -> list[dict]:
    counts = dict(db.execute(
        select(Employee.ou_id, func.count(Employee.id)).group_by(Employee.ou_id)
    ).all())
    ous = db.scalars(select(OrganizationalUnit).order_by(OrganizationalUnit.distinguished_name))
    return [
        {"id": o.id, "name": o.name, "distinguished_name": o.distinguished_name,
         "parent_id": o.parent_id, "description": o.description,
         "user_count": counts.get(o.id, 0)}
        for o in ous
    ]


def list_groups(db: Session, search: str | None, privileged: bool | None) -> list[dict]:
    member_count = (
        select(func.count(EmployeeGroup.id))
        .where(EmployeeGroup.group_id == AccessGroup.id, EmployeeGroup.status == "active")
        .scalar_subquery()
    )
    stmt = (select(AccessGroup, Application.name, member_count)
            .join(Application, Application.id == AccessGroup.application_id))
    if search and search.strip():
        stmt = stmt.where(AccessGroup.name.ilike(f"%{search.strip()}%"))
    if privileged is not None:
        in_priv = AccessGroup.risk_level.in_(PRIVILEGED_RISK_LEVELS)
        stmt = stmt.where(in_priv if privileged else ~in_priv)
    rows = db.execute(stmt.order_by(AccessGroup.name)).all()
    return [
        {"id": g.id, "name": g.name, "application_id": g.application_id,
         "application_name": app_name, "risk_level": g.risk_level,
         "privileged": g.risk_level in PRIVILEGED_RISK_LEVELS, "member_count": count or 0}
        for g, app_name, count in rows
    ]


def group_members(db: Session, group_id: int) -> list[dict]:
    if db.get(AccessGroup, group_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Group not found.")
    rows = db.execute(
        select(Employee, EmployeeGroup)
        .join(EmployeeGroup, EmployeeGroup.employee_id == Employee.id)
        .where(EmployeeGroup.group_id == group_id, EmployeeGroup.status == "active")
        .order_by(Employee.ad_username)
    ).all()
    return [
        {"employee_id": e.id, "name": e.name, "ad_username": e.ad_username,
         "ad_account_enabled": e.ad_account_enabled, "employment_status": e.employment_status,
         "assigned_at": m.assigned_at}
        for e, m in rows
    ]


def add_member(db: Session, actor: AppUser, emp_id: int, group_id: int, reason: str,
               access_request_id: int | None) -> EmployeeGroup:
    emp = get_user(db, emp_id)
    group = db.get(AccessGroup, group_id)
    if group is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Group not found.")
    if emp.employment_status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Identity is {emp.employment_status}; it cannot receive new access.")
    if not emp.ad_account_enabled:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Directory account is disabled; it cannot receive new access.")
    membership = db.scalar(select(EmployeeGroup).where(EmployeeGroup.employee_id == emp.id,
                                                       EmployeeGroup.group_id == group.id))
    if membership is not None and membership.status == "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "User is already a member of this group.")

    privileged = group.risk_level in PRIVILEGED_RISK_LEVELS
    request = None
    if privileged:
        # Stronger control: privileged groups are only granted against an approved access
        # request for exactly this identity and group. The request is then consumed.
        if access_request_id is None:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                "Privileged group: an approved access request is required.")
        request = db.get(AccessRequest, access_request_id)
        if (request is None or request.employee_id != emp.id or request.group_id != group.id
                or request.status != "approved"):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "The access request must be approved and match this user and group.",
            )
        request.status = "fulfilled"

    if membership is None:
        membership = EmployeeGroup(employee_id=emp.id, group_id=group.id, status="active")
        db.add(membership)
    else:  # re-grant after removal: reuse the row, history lives in the audit log
        membership.status = "active"
        membership.assigned_at = _now()
        membership.removed_at = None
    db.flush()
    _audit(db, actor, "group_member_added", emp, group_id=group.id, group_name=group.name,
           privileged=privileged, reason=reason,
           access_request_id=request.id if request else None)
    db.commit()
    return membership


def remove_member(db: Session, actor: AppUser, emp_id: int, group_id: int, reason: str) -> None:
    emp = get_user(db, emp_id)
    membership = db.scalar(select(EmployeeGroup).where(EmployeeGroup.employee_id == emp.id,
                                                       EmployeeGroup.group_id == group_id))
    if membership is None or membership.status != "active":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Active membership not found.")
    group = db.get(AccessGroup, group_id)
    membership.status = "removed"
    membership.removed_at = _now()
    _audit(db, actor, "group_member_removed", emp, group_id=group.id, group_name=group.name,
           reason=reason)
    db.commit()


def membership_history(db: Session, emp_id: int) -> list[dict]:
    get_user(db, emp_id)
    rows = db.scalars(
        select(AuditLog).where(AuditLog.target_type == "employee",
                               AuditLog.target_id == str(emp_id),
                               AuditLog.action.in_(MEMBERSHIP_ACTIONS))
        .order_by(AuditLog.id.desc())
    ).all()
    return [{"id": r.id, "action": r.action, "actor_user_id": r.actor_user_id,
             "created_at": r.created_at, "details": json.loads(r.details_json or "{}")}
            for r in rows]


def inactive_accounts(db: Session, days: int, limit: int, offset: int) -> tuple[list[dict], int]:
    rows, total = page(db, filtered_users(inactive_days=days), limit, offset)
    now = _now()
    out = []
    for e in rows:
        last = _as_aware(e.ad_last_logon_at)
        item = {c.name: getattr(e, c.name) for c in Employee.__table__.columns}
        item["days_since_logon"] = (now - last).days if last else None
        out.append(item)
    return out, total
