from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.database import get_db
from app.core.permissions import Permission
from app.models import AppUser, Employee
from app.schemas.common import Page
from app.schemas.employee import (
    DepartmentOut,
    EmployeeCreate,
    EmployeeDetail,
    EmployeeOut,
    EmployeeUpdate,
    GroupMembershipOut,
    HistoryEntry,
    RequestSummary,
    StatusChange,
    TicketSummary,
)
from app.services import employee_service as svc

router = APIRouter(tags=["Identity Management"])

StatusFilter = Literal["active", "on_leave", "inactive", "terminated"]


@router.get("/departments", response_model=list[DepartmentOut])
def list_departments(
    _: AppUser = Depends(get_current_user), db: Session = Depends(get_db)
):
    return svc.list_departments(db)


@router.get("/employees", response_model=Page[EmployeeOut])
def list_employees(
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    search: str | None = Query(None, max_length=100),
    department_id: int | None = Query(None, ge=1),
    status_filter: StatusFilter | None = Query(None, alias="status"),
    manager_id: int | None = Query(None, ge=1),
    sort: Literal["name", "employee_number", "created_at"] = "name",
    order: Literal["asc", "desc"] = "asc",
    user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Page[EmployeeOut]:
    """List employees visible to the caller (own record, direct reports, or all)."""
    rows, total = svc.list_employees(
        db, user, limit=limit, offset=offset, search=search, department_id=department_id,
        employment_status=status_filter, manager_id=manager_id, sort=sort,
        descending=order == "desc",
    )
    return Page(items=rows, total=total, limit=limit, offset=offset)


@router.get("/employees/me", response_model=EmployeeDetail)
def my_profile(user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.employee_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No employee profile linked.")
    return svc.employee_detail(db, svc.get_employee_in_scope(db, user, user.employee_id))


@router.get("/employees/{employee_id}", response_model=EmployeeDetail)
def get_employee(
    employee_id: int, user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)
):
    return svc.employee_detail(db, svc.get_employee_in_scope(db, user, employee_id))


@router.get("/employees/{employee_id}/access", response_model=list[GroupMembershipOut])
def employee_access(
    employee_id: int, user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Applications and group memberships of the identity."""
    return svc.group_memberships(db, svc.get_employee_in_scope(db, user, employee_id))


@router.get("/employees/{employee_id}/requests", response_model=list[RequestSummary])
def employee_requests(
    employee_id: int, user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)
):
    return svc.related_requests(db, svc.get_employee_in_scope(db, user, employee_id))


@router.get("/employees/{employee_id}/tickets", response_model=list[TicketSummary])
def employee_tickets(
    employee_id: int, user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)
):
    return svc.related_tickets(db, svc.get_employee_in_scope(db, user, employee_id))


@router.get("/employees/{employee_id}/history", response_model=list[HistoryEntry])
def employee_history(
    employee_id: int,
    user: AppUser = Depends(require_permission(Permission.EMPLOYEE_READ_ALL)),
    db: Session = Depends(get_db),
):
    """Audit history for the identity (IAM staff only)."""
    return svc.identity_history(db, svc.get_employee_in_scope(db, user, employee_id))


@router.post("/employees", response_model=EmployeeOut, status_code=status.HTTP_201_CREATED)
def create_employee(
    body: EmployeeCreate,
    user: AppUser = Depends(require_permission(Permission.EMPLOYEE_WRITE)),
    db: Session = Depends(get_db),
) -> Employee:
    return svc.create_employee(db, user, body)


@router.patch("/employees/{employee_id}", response_model=EmployeeOut)
def update_employee(
    employee_id: int,
    body: EmployeeUpdate,
    user: AppUser = Depends(require_permission(Permission.EMPLOYEE_WRITE)),
    db: Session = Depends(get_db),
) -> Employee:
    return svc.update_employee(db, user, employee_id, body)


@router.post("/employees/{employee_id}/deactivate", response_model=EmployeeOut)
def deactivate_employee(
    employee_id: int,
    body: StatusChange,
    user: AppUser = Depends(require_permission(Permission.EMPLOYEE_WRITE)),
    db: Session = Depends(get_db),
) -> Employee:
    """Mark the identity inactive. The record and its history are kept."""
    return svc.set_employment_status(db, user, employee_id, "inactive", body.reason)


@router.post("/employees/{employee_id}/activate", response_model=EmployeeOut)
def activate_employee(
    employee_id: int,
    body: StatusChange,
    user: AppUser = Depends(require_permission(Permission.EMPLOYEE_WRITE)),
    db: Session = Depends(get_db),
) -> Employee:
    return svc.set_employment_status(db, user, employee_id, "active", body.reason)
