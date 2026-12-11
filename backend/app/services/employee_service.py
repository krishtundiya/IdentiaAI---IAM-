"""Employee (identity) management with server-side scoping by role."""

import json

from fastapi import HTTPException, status
from sqlalchemy import Select, func, or_, select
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
    Ticket,
)
from app.schemas.employee import EMPLOYMENT_STATUSES, EmployeeCreate, EmployeeUpdate
from app.services.audit_service import record_audit

SORTABLE = {
    "name": Employee.name,
    "employee_number": Employee.employee_number,
    "created_at": Employee.created_at,
}


def _scope_filter(user: AppUser, stmt: Select) -> Select:
    """Restrict an Employee query to what the user's role is allowed to see."""
    if role_has_permission(user.role, Permission.EMPLOYEE_READ_ALL):
        return stmt
    clauses = []
    if user.employee_id is not None and role_has_permission(
        user.role, Permission.EMPLOYEE_READ_SELF
    ):
        clauses.append(Employee.id == user.employee_id)
    if user.employee_id is not None and role_has_permission(
        user.role, Permission.EMPLOYEE_READ_REPORTS
    ):
        clauses.append(Employee.manager_id == user.employee_id)
    if not clauses:
        return stmt.where(Employee.id == -1)
    return stmt.where(or_(*clauses))


def list_employees(
    db: Session,
    user: AppUser,
    *,
    limit: int,
    offset: int,
    search: str | None = None,
    department_id: int | None = None,
    employment_status: str | None = None,
    manager_id: int | None = None,
    sort: str = "name",
    descending: bool = False,
) -> tuple[list[Employee], int]:
    stmt = _scope_filter(user, select(Employee))
    if search and search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            Employee.name.ilike(like)
            | Employee.email.ilike(like)
            | Employee.employee_number.ilike(like)
            | Employee.ad_username.ilike(like)
        )
    if department_id is not None:
        stmt = stmt.where(Employee.department_id == department_id)
    if employment_status is not None:
        stmt = stmt.where(Employee.employment_status == employment_status)
    if manager_id is not None:
        stmt = stmt.where(Employee.manager_id == manager_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    column = SORTABLE.get(sort, Employee.name)
    order = column.desc() if descending else column.asc()
    rows = db.scalars(stmt.order_by(order, Employee.id).limit(limit).offset(offset)).all()
    return list(rows), total


def get_employee_in_scope(db: Session, user: AppUser, employee_id: int) -> Employee:
    # Out-of-scope and non-existent records both yield 404 so existence isn't leaked.
    emp = db.scalar(_scope_filter(user, select(Employee)).where(Employee.id == employee_id))
    if emp is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found.")
    return emp


def employee_detail(db: Session, emp: Employee) -> dict:
    manager = db.get(Employee, emp.manager_id) if emp.manager_id else None
    reports = db.scalar(select(func.count(Employee.id)).where(Employee.manager_id == emp.id))
    data = {c.name: getattr(emp, c.name) for c in Employee.__table__.columns}
    data.update(
        department_name=db.get(Department, emp.department_id).name,
        manager_name=manager.name if manager else None,
        direct_report_count=reports or 0,
    )
    return data


def group_memberships(db: Session, emp: Employee) -> list[dict]:
    rows = db.execute(
        select(EmployeeGroup, AccessGroup, Application)
        .join(AccessGroup, AccessGroup.id == EmployeeGroup.group_id)
        .join(Application, Application.id == AccessGroup.application_id)
        .where(EmployeeGroup.employee_id == emp.id)
        .order_by(Application.name, AccessGroup.name)
    ).all()
    return [
        {
            "membership_id": m.id, "group_id": g.id, "group_name": g.name,
            "application_id": a.id, "application_name": a.name, "risk_level": g.risk_level,
            "status": m.status, "assigned_at": m.assigned_at,
        }
        for m, g, a in rows
    ]


def related_requests(db: Session, emp: Employee) -> list[dict]:
    """The identity's access requests, with the group and application they are for."""
    rows = db.execute(
        select(AccessRequest, AccessGroup.name, Application.name)
        .join(AccessGroup, AccessGroup.id == AccessRequest.group_id)
        .join(Application, Application.id == AccessGroup.application_id)
        .where(AccessRequest.employee_id == emp.id)
        .order_by(AccessRequest.id.desc())
    ).all()
    return [
        {"id": r.id, "group_id": r.group_id, "group_name": group, "application_name": app,
         "request_type": r.request_type, "justification": r.justification, "status": r.status,
         "current_stage": r.current_stage, "created_at": r.created_at}
        for r, group, app in rows
    ]


def related_tickets(db: Session, emp: Employee) -> list[Ticket]:
    return list(db.scalars(
        select(Ticket).where(Ticket.employee_id == emp.id).order_by(Ticket.id.desc())
    ).all())


def identity_history(db: Session, emp: Employee) -> list[dict]:
    rows = db.execute(
        select(AuditLog, AppUser.full_name)
        .join(AppUser, AppUser.id == AuditLog.actor_user_id, isouter=True)
        .where(AuditLog.target_type == "employee", AuditLog.target_id == str(emp.id))
        .order_by(AuditLog.id.desc())
    ).all()
    return [
        {"id": r.id, "action": r.action, "actor_user_id": r.actor_user_id, "actor_name": actor,
         "created_at": r.created_at, "details": json.loads(r.details_json or "{}")}
        for r, actor in rows
    ]


def _validate_refs(db: Session, department_id: int | None, manager_id: int | None) -> None:
    if department_id is not None and db.get(Department, department_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown department.")
    if manager_id is not None and db.get(Employee, manager_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown manager.")


def _creates_cycle(db: Session, emp_id: int, new_manager_id: int) -> bool:
    """True if `new_manager_id` is `emp_id` or reports (transitively) to it."""
    seen: set[int] = set()
    current: int | None = new_manager_id
    while current is not None and current not in seen:
        if current == emp_id:
            return True
        seen.add(current)
        current = db.scalar(select(Employee.manager_id).where(Employee.id == current))
    return False


def create_employee(db: Session, actor: AppUser, data: EmployeeCreate) -> Employee:
    _validate_refs(db, data.department_id, data.manager_id)
    clash = db.scalar(
        select(Employee.id).where(
            (Employee.email == data.email)
            | (Employee.employee_number == data.employee_number)
            | (Employee.ad_username == data.ad_username)
        )
    )
    if clash is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Employee number, email or AD username already exists."
        )
    emp = Employee(**data.model_dump(), employment_status="active", is_synthetic=True)
    db.add(emp)
    db.flush()
    record_audit(
        db, actor_user_id=actor.id, action="employee_created", target_type="employee",
        target_id=emp.id, details={"employee_number": emp.employee_number},
    )
    db.commit()
    return emp


def update_employee(
    db: Session, actor: AppUser, employee_id: int, data: EmployeeUpdate
) -> Employee:
    emp = db.get(Employee, employee_id)
    if emp is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found.")
    changes = {k: v for k, v in data.model_dump(exclude_unset=True).items()
               if getattr(emp, k) != v}
    if "department_id" in changes and changes["department_id"] is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Department is required.")
    _validate_refs(db, changes.get("department_id"), changes.get("manager_id"))
    if changes.get("manager_id") is not None and _creates_cycle(db, emp.id, changes["manager_id"]):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Manager change would create a reporting loop.",
        )
    if not changes:
        return emp
    before = {k: getattr(emp, k) for k in changes}
    for key, value in changes.items():
        setattr(emp, key, value)
    record_audit(
        db, actor_user_id=actor.id, action="employee_updated", target_type="employee",
        target_id=emp.id, details={"before": before, "after": changes},
    )
    db.commit()
    return emp


def set_employment_status(
    db: Session, actor: AppUser, employee_id: int, new_status: str, reason: str
) -> Employee:
    """Activate/deactivate an identity. Never deletes the record or its history."""
    if new_status not in EMPLOYMENT_STATUSES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown status.")
    emp = db.get(Employee, employee_id)
    if emp is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found.")
    if emp.employment_status == new_status:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Identity is already {new_status}.")
    before = emp.employment_status
    emp.employment_status = new_status
    record_audit(
        db, actor_user_id=actor.id,
        action="employee_activated" if new_status == "active" else "employee_deactivated",
        target_type="employee", target_id=emp.id,
        details={"before": before, "after": new_status, "reason": reason},
    )
    db.commit()
    return emp


def list_departments(db: Session) -> list[Department]:
    return list(db.scalars(select(Department).order_by(Department.name)).all())
