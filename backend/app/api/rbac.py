from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.database import get_db
from app.core.permissions import Permission
from app.models import AccessGroup, Application, AppUser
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
