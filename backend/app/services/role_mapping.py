"""Deterministic role mappings: department -> roles -> access groups."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AccessGroup,
    Application,
    DepartmentRole,
    Employee,
    EmployeeGroup,
    Role,
    RoleGroup,
)


def department_roles(db: Session, department_id: int) -> list[Role]:
    return list(db.scalars(
        select(Role).join(DepartmentRole, DepartmentRole.role_id == Role.id)
        .where(DepartmentRole.department_id == department_id).order_by(Role.name)
    ))


def groups_for_roles(db: Session, role_ids: list[int]) -> set[int]:
    if not role_ids:
        return set()
    return set(db.scalars(select(RoleGroup.group_id).where(RoleGroup.role_id.in_(role_ids))))


def department_groups(db: Session, department_id: int) -> set[int]:
    return groups_for_roles(db, [r.id for r in department_roles(db, department_id)])


def active_group_ids(db: Session, employee_id: int) -> set[int]:
    return set(db.scalars(select(EmployeeGroup.group_id).where(
        EmployeeGroup.employee_id == employee_id, EmployeeGroup.status == "active")))


def describe_groups(db: Session, group_ids: set[int]) -> list[dict]:
    if not group_ids:
        return []
    rows = db.execute(
        select(AccessGroup, Application.name)
        .join(Application, Application.id == AccessGroup.application_id)
        .where(AccessGroup.id.in_(group_ids)).order_by(Application.name, AccessGroup.name)
    ).all()
    return [{"group_id": g.id, "group_name": g.name, "application": app,
             "risk_level": g.risk_level} for g, app in rows]


def access_difference(db: Session, emp: Employee, target_department_id: int) -> dict:
    """Compare current access with what the target department's roles require.

    retain  - current access the target roles still need
    remove  - birthright access from the old department the target roles don't need
    request - target role access the identity doesn't have yet
    review  - other current access (individually requested); kept, flagged for review
    """
    current = active_group_ids(db, emp.id)
    old_expected = department_groups(db, emp.department_id)
    new_expected = department_groups(db, target_department_id)
    return {
        "retain": describe_groups(db, current & new_expected),
        "remove": describe_groups(db, (current & old_expected) - new_expected),
        "request": describe_groups(db, new_expected - current),
        "review": describe_groups(db, current - old_expected - new_expected),
        "target_roles": [r.name for r in department_roles(db, target_department_id)],
    }
