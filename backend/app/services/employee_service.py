"""Employee access with server-side scoping by role."""

from fastapi import HTTPException, status
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core.permissions import Permission, role_has_permission
from app.models import AppUser, Department, Employee
from app.schemas.employee import EmployeeCreate, EmployeeUpdate
from app.services.audit_service import record_audit


def _scope_filter(user: AppUser, stmt: Select) -> Select:
    """Restrict an Employee query to what the user's role is allowed to see."""
    if role_has_permission(user.role, Permission.EMPLOYEE_READ_ALL):
        return stmt
    visible_ids: list[int] = []
    if user.employee_id is not None and role_has_permission(
        user.role, Permission.EMPLOYEE_READ_SELF
    ):
        visible_ids.append(user.employee_id)
    clauses = [Employee.id.in_(visible_ids)] if visible_ids else []
    if user.employee_id is not None and role_has_permission(
        user.role, Permission.EMPLOYEE_READ_REPORTS
    ):
        clauses.append(Employee.manager_id == user.employee_id)
    if not clauses:
        return stmt.where(Employee.id == -1)
    return stmt.where(or_(*clauses))


def list_employees(
    db: Session, user: AppUser, *, limit: int, offset: int, search: str | None
) -> tuple[list[Employee], int]:
    stmt = _scope_filter(user, select(Employee))
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(Employee.name.ilike(like) | Employee.email.ilike(like))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Employee.id).limit(limit).offset(offset)).all()
    return list(rows), total


def get_employee_in_scope(db: Session, user: AppUser, employee_id: int) -> Employee:
    # Out-of-scope and non-existent records both yield 404 so existence isn't leaked.
    emp = db.scalar(_scope_filter(user, select(Employee)).where(Employee.id == employee_id))
    if emp is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found.")
    return emp


def _validate_refs(db: Session, department_id: int | None, manager_id: int | None) -> None:
    if department_id is not None and db.get(Department, department_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unknown department.")
    if manager_id is not None and db.get(Employee, manager_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unknown manager.")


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
    changes = data.model_dump(exclude_unset=True)
    _validate_refs(db, changes.get("department_id"), changes.get("manager_id"))
    if changes.get("manager_id") == emp.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Employee cannot manage self.")
    before = {k: getattr(emp, k) for k in changes}
    for key, value in changes.items():
        setattr(emp, key, value)
    record_audit(
        db, actor_user_id=actor.id, action="employee_updated", target_type="employee",
        target_id=emp.id, details={"before": before, "after": changes},
    )
    db.commit()
    return emp
