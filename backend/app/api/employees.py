from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.database import get_db
from app.core.permissions import Permission
from app.models import AppUser, Employee
from app.schemas.common import Page
from app.schemas.employee import EmployeeCreate, EmployeeOut, EmployeeUpdate
from app.services import employee_service

router = APIRouter(prefix="/employees", tags=["Employees"])


@router.get("", response_model=Page[EmployeeOut])
def list_employees(
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    search: str | None = Query(None, max_length=100),
    user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Page[EmployeeOut]:
    """List employees visible to the caller (own record, direct reports, or all)."""
    rows, total = employee_service.list_employees(
        db, user, limit=limit, offset=offset, search=search
    )
    return Page(items=rows, total=total, limit=limit, offset=offset)


@router.get("/me", response_model=EmployeeOut)
def my_profile(user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.employee_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No employee profile linked.")
    return employee_service.get_employee_in_scope(db, user, user.employee_id)


@router.get("/{employee_id}", response_model=EmployeeOut)
def get_employee(
    employee_id: int, user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> Employee:
    return employee_service.get_employee_in_scope(db, user, employee_id)


@router.post("", response_model=EmployeeOut, status_code=status.HTTP_201_CREATED)
def create_employee(
    body: EmployeeCreate,
    user: AppUser = Depends(require_permission(Permission.EMPLOYEE_WRITE)),
    db: Session = Depends(get_db),
) -> Employee:
    return employee_service.create_employee(db, user, body)


@router.patch("/{employee_id}", response_model=EmployeeOut)
def update_employee(
    employee_id: int,
    body: EmployeeUpdate,
    user: AppUser = Depends(require_permission(Permission.EMPLOYEE_WRITE)),
    db: Session = Depends(get_db),
) -> Employee:
    return employee_service.update_employee(db, user, employee_id, body)
