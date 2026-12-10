"""Role-based access model: roles, role assignments, and effective-access analysis.

Expected access for an identity = groups of its department's roles + groups of roles
assigned to it directly. Every actual group membership is explained by one basis:

    role              - an expected group (department or assigned role)
    approved_request  - granted through a fulfilled access request (or approved JML step)
    unexplained       - neither; reported as excessive access

The analysis is deterministic; nothing here changes access.
"""

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AccessGroup,
    AccessRequest,
    Application,
    AppUser,
    Department,
    DepartmentRole,
    Employee,
    EmployeeGroup,
    EmployeeRole,
    Entitlement,
    GroupEntitlement,
    Role,
    RoleGroup,
    SodRule,
)
from app.services.audit_service import record_audit

# --- roles -------------------------------------------------------------------------------

def list_roles(db: Session) -> list[dict]:
    roles = db.scalars(select(Role).order_by(Role.name)).all()
    depts = db.execute(select(DepartmentRole.role_id, Department.name)
                       .join(Department, Department.id == DepartmentRole.department_id)).all()
    groups = db.execute(
        select(RoleGroup.role_id, AccessGroup, Application.name)
        .join(AccessGroup, AccessGroup.id == RoleGroup.group_id)
        .join(Application, Application.id == AccessGroup.application_id)
        .order_by(Application.name)).all()
    return [{
        "id": r.id, "name": r.name, "description": r.description,
        "departments": sorted(d for rid, d in depts if rid == r.id),
        "groups": [{"group_id": g.id, "group_name": g.name, "application": app,
                    "risk_level": g.risk_level} for rid, g, app in groups if rid == r.id],
    } for r in roles]


def assigned_roles(db: Session, employee_id: int) -> list[dict]:
    rows = db.execute(select(EmployeeRole, Role).join(Role, Role.id == EmployeeRole.role_id)
                      .where(EmployeeRole.employee_id == employee_id).order_by(Role.name)).all()
    return [{"role_id": r.id, "name": r.name, "reason": er.reason,
             "assigned_at": er.created_at} for er, r in rows]


def assign_role(db: Session, actor: AppUser, emp: Employee, role_id: int, reason: str) -> None:
    role = db.get(Role, role_id)
    if role is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown role.")
    if emp.employment_status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Roles can only be assigned to active identities.")
    if db.scalar(select(EmployeeRole).where(EmployeeRole.employee_id == emp.id,
                                            EmployeeRole.role_id == role.id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "The identity already has this role.")
    db.add(EmployeeRole(employee_id=emp.id, role_id=role.id, assigned_by_user_id=actor.id,
                        reason=reason))
    record_audit(db, actor_user_id=actor.id, action="role_assigned", target_type="employee",
                 target_id=emp.id, details={"role_id": role.id, "role": role.name,
                                            "reason": reason})
    db.commit()


def remove_role(db: Session, actor: AppUser, emp: Employee, role_id: int, reason: str) -> None:
    link = db.scalar(select(EmployeeRole).where(EmployeeRole.employee_id == emp.id,
                                                EmployeeRole.role_id == role_id))
    if link is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The identity does not have this role.")
    role = db.get(Role, role_id)
    db.delete(link)
    record_audit(db, actor_user_id=actor.id, action="role_removed", target_type="employee",
                 target_id=emp.id, details={"role_id": role_id, "role": role.name,
                                            "reason": reason})
    db.commit()


# --- effective access --------------------------------------------------------------------

def _group_info(db: Session) -> dict[int, dict]:
    rows = db.execute(select(AccessGroup, Application.name)
                      .join(Application, Application.id == AccessGroup.application_id)).all()
    return {g.id: {"group_id": g.id, "group_name": g.name, "application": app,
                   "risk_level": g.risk_level} for g, app in rows}


def _group_entitlements(db: Session) -> dict[int, list[tuple[int, str]]]:
    out: dict[int, list[tuple[int, str]]] = {}
    for gid, eid, name in db.execute(
            select(GroupEntitlement.group_id, Entitlement.id, Entitlement.name)
            .join(Entitlement, Entitlement.id == GroupEntitlement.entitlement_id)):
        out.setdefault(gid, []).append((eid, name))
    return out


def _role_groups(db: Session) -> dict[int, set[int]]:
    out: dict[int, set[int]] = {}
    for rid, gid in db.execute(select(RoleGroup.role_id, RoleGroup.group_id)):
        out.setdefault(rid, set()).add(gid)
    return out


def _expected(db: Session, emp: Employee, role_groups: dict[int, set[int]],
              role_names: dict[int, str]) -> dict[int, list[str]]:
    """group_id -> names of the roles that grant it."""
    role_ids = set(db.scalars(select(DepartmentRole.role_id)
                              .where(DepartmentRole.department_id == emp.department_id)))
    role_ids |= set(db.scalars(select(EmployeeRole.role_id)
                               .where(EmployeeRole.employee_id == emp.id)))
    out: dict[int, list[str]] = {}
    for rid in sorted(role_ids, key=lambda r: role_names[r]):
        for gid in role_groups.get(rid, ()):
            out.setdefault(gid, []).append(role_names[rid])
    return out


def _requested(db: Session, employee_id: int) -> set[int]:
    """Groups granted through a fulfilled grant request for this identity."""
    return set(db.scalars(select(AccessRequest.group_id).where(
        AccessRequest.employee_id == employee_id, AccessRequest.request_type == "grant",
        AccessRequest.status == "fulfilled")))


def membership_basis(db: Session, employees: list[Employee]) -> dict[tuple[int, int], str]:
    """(employee_id, group_id) -> basis for every active membership of the given identities."""
    role_names = dict(db.execute(select(Role.id, Role.name)).all())
    role_groups = _role_groups(db)
    ids = {e.id for e in employees}
    held: dict[int, set[int]] = {}
    for eid, gid in db.execute(select(EmployeeGroup.employee_id, EmployeeGroup.group_id).where(
            EmployeeGroup.status == "active", EmployeeGroup.employee_id.in_(ids or {0}))):
        held.setdefault(eid, set()).add(gid)
    out = {}
    for emp in employees:
        if emp.id not in held:
            continue
        expected = set(_expected(db, emp, role_groups, role_names))
        requested = _requested(db, emp.id)
        active = emp.employment_status == "active"
        for gid in held[emp.id]:
            out[(emp.id, gid)] = ("unexplained" if not active else "role" if gid in expected
                                  else "approved_request" if gid in requested else "unexplained")
    return out


def effective_access(db: Session, emp: Employee) -> dict:
    info, ents = _group_info(db), _group_entitlements(db)
    role_names = dict(db.execute(select(Role.id, Role.name)).all())
    expected = _expected(db, emp, _role_groups(db), role_names)
    requested = _requested(db, emp.id)
    actual_ids = set(db.scalars(select(EmployeeGroup.group_id).where(
        EmployeeGroup.employee_id == emp.id, EmployeeGroup.status == "active")))
    active = emp.employment_status == "active"

    actual = []
    for gid in actual_ids:
        if not active:
            basis = "unexplained"  # an inactive identity should hold no access at all
        elif gid in expected:
            basis = "role"
        elif gid in requested:
            basis = "approved_request"
        else:
            basis = "unexplained"
        actual.append({**info[gid], "basis": basis, "roles": expected.get(gid, []),
                       "entitlements": sorted(n for _, n in ents.get(gid, []))})
    actual.sort(key=lambda g: (g["application"], g["group_name"]))

    held_ents = {eid for gid in actual_ids for eid, _ in ents.get(gid, [])}
    ent_names = {eid: n for pairs in ents.values() for eid, n in pairs}
    conflicts = [{"rule": r.name, "severity": r.severity,
                  "entitlements": [ent_names.get(r.entitlement_a_id),
                                   ent_names.get(r.entitlement_b_id)]}
                 for r in db.scalars(select(SodRule).where(SodRule.is_active.is_(True))
                                     .order_by(SodRule.name))
                 if {r.entitlement_a_id, r.entitlement_b_id} <= held_ents]
    dept = db.get(Department, emp.department_id) if emp.department_id else None
    return {
        "employee_id": emp.id, "employee_name": emp.name,
        "department": dept.name if dept else None,
        "department_roles": sorted(role_names[r] for r in db.scalars(
            select(DepartmentRole.role_id).where(DepartmentRole.department_id == emp.department_id))),
        "assigned_roles": assigned_roles(db, emp.id),
        "actual": actual,
        "missing": [{**info[g], "roles": r} for g, r in sorted(expected.items())
                    if g not in actual_ids] if active else [],
        "excess": [g for g in actual if g["basis"] == "unexplained"],
        "sod_conflicts": conflicts,
    }


def excessive_access_report(db: Session, *, high_risk_only: bool = False) -> list[dict]:
    """Org-wide: every active membership that no role or fulfilled request explains."""
    info = _group_info(db)
    role_names = dict(db.execute(select(Role.id, Role.name)).all())
    role_groups = _role_groups(db)
    rows = db.execute(select(Employee, EmployeeGroup.group_id)
                      .join(EmployeeGroup, EmployeeGroup.employee_id == Employee.id)
                      .where(EmployeeGroup.status == "active")
                      .order_by(Employee.name)).all()
    depts = dict(db.execute(select(Department.id, Department.name)).all())
    cache: dict[int, tuple[set[int], set[int]]] = {}
    out = []
    for emp, gid in rows:
        if emp.id not in cache:
            cache[emp.id] = (set(_expected(db, emp, role_groups, role_names)),
                             _requested(db, emp.id))
        expected, requested = cache[emp.id]
        active = emp.employment_status == "active"
        if active and (gid in expected or gid in requested):
            continue
        g = info[gid]
        if high_risk_only and g["risk_level"].lower() not in ("high", "critical"):
            continue
        out.append({"employee_id": emp.id, "employee_name": emp.name,
                    "employee_number": emp.employee_number,
                    "department": depts.get(emp.department_id),
                    "employment_status": emp.employment_status,
                    "reason": "no role or approved request" if active
                    else f"identity is {emp.employment_status}", **g})
    return out
