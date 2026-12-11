from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.database import get_db
from app.core.permissions import Permission
from app.models import (
    AccessGroup,
    Application,
    AppUser,
    EmployeeGroup,
    Entitlement,
    GroupEntitlement,
)
from app.schemas.access_request import (
    EffectiveAccess,
    ExcessiveAccessRow,
    RoleAssignIn,
    RoleOut,
)
from app.services import employee_service, rbac_service

router = APIRouter(prefix="/rbac", tags=["Roles & Effective Access"])


@router.get("/roles", response_model=list[RoleOut])
def roles(user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return rbac_service.list_roles(db)


@router.get("/groups")
def requestable_groups(user: AppUser = Depends(get_current_user),
                       db: Session = Depends(get_db)) -> list[dict]:
    """Catalogue of access groups that can be requested."""
    rows = db.execute(select(AccessGroup, Application)
                      .join(Application, Application.id == AccessGroup.application_id)
                      .where(Application.is_active.is_(True))
                      .order_by(Application.name, AccessGroup.name)).all()
    return [{"group_id": g.id, "group_name": g.name, "application": a.name,
             "application_id": a.id,
             "risk_level": g.risk_level, "description": g.description} for g, a in rows]


@router.get("/applications")
def application_catalogue(
    user: AppUser = Depends(require_permission(Permission.EMPLOYEE_READ_ALL)),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Applications with their access groups, entitlements and current holder counts."""
    holders = dict(db.execute(
        select(EmployeeGroup.group_id, func.count())
        .where(EmployeeGroup.status == "active")
        .group_by(EmployeeGroup.group_id)).all())
    ents: dict[int, list[dict]] = {}
    for group_id, ent in db.execute(
            select(GroupEntitlement.group_id, Entitlement)
            .join(Entitlement, Entitlement.id == GroupEntitlement.entitlement_id)
            .order_by(Entitlement.name)).all():
        ents.setdefault(group_id, []).append({"name": ent.name, "risk_level": ent.risk_level})
    out = []
    for app_row in db.scalars(select(Application).order_by(Application.name)).all():
        groups = sorted(app_row.access_groups, key=lambda g: g.name)
        out.append({
            "id": app_row.id, "name": app_row.name,
            "application_type": app_row.application_type,
            "description": app_row.description, "is_active": app_row.is_active,
            "connector_status": app_row.connector_status,
            "groups": [{"id": g.id, "name": g.name, "description": g.description,
                        "risk_level": g.risk_level, "holders": holders.get(g.id, 0),
                        "entitlements": ents.get(g.id, [])} for g in groups],
        })
    return out


@router.get("/employees/{employee_id}/effective-access", response_model=EffectiveAccess)
def effective_access(employee_id: int, user: AppUser = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    emp = employee_service.get_employee_in_scope(db, user, employee_id)
    return rbac_service.effective_access(db, emp)


@router.post("/employees/{employee_id}/roles", status_code=status.HTTP_204_NO_CONTENT)
def assign_role(employee_id: int, body: RoleAssignIn,
                user: AppUser = Depends(require_permission(Permission.EMPLOYEE_WRITE)),
                db: Session = Depends(get_db)) -> None:
    emp = employee_service.get_employee_in_scope(db, user, employee_id)
    rbac_service.assign_role(db, user, emp, body.role_id, body.reason)


@router.delete("/employees/{employee_id}/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_role(employee_id: int, role_id: int, reason: str,
                user: AppUser = Depends(require_permission(Permission.EMPLOYEE_WRITE)),
                db: Session = Depends(get_db)) -> None:
    emp = employee_service.get_employee_in_scope(db, user, employee_id)
    rbac_service.remove_role(db, user, emp, role_id, reason)


@router.get("/excessive-access", response_model=list[ExcessiveAccessRow])
def excessive_access(high_risk_only: bool = False,
                     user: AppUser = Depends(require_permission(Permission.EMPLOYEE_READ_ALL)),
                     db: Session = Depends(get_db)):
    return rbac_service.excessive_access_report(db, high_risk_only=high_risk_only)
