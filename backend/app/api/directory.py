"""Simulated Active Directory administration API (no real directory is contacted)."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.core.permissions import Permission
from app.models import AppUser
from app.schemas.common import Page
from app.schemas.directory import (
    DirectoryGroupOut,
    DirectoryUserCreate,
    DirectoryUserDetail,
    DirectoryUserOut,
    DirectoryUserUpdate,
    EnableIn,
    GroupAddIn,
    GroupMemberOut,
    InactiveAccountOut,
    MembershipHistoryOut,
    NLSearchIn,
    OUOut,
    ReasonIn,
    ResetPasswordOut,
)
from app.services import directory_service as svc
from app.services import nl_directory_search

router = APIRouter(prefix="/directory", tags=["Directory (simulated)"])
staff = require_permission(Permission.DIRECTORY_MANAGE)


@router.get("/users", response_model=Page[DirectoryUserOut])
def list_users(
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    search: str | None = Query(None, max_length=100),
    ou_id: int | None = Query(None, ge=1),
    department_id: int | None = Query(None, ge=1),
    enabled: bool | None = None,
    locked: bool | None = None,
    group_id: int | None = Query(None, ge=1),
    privileged: bool | None = None,
    inactive_days: int | None = Query(None, ge=1, le=3650),
    _: AppUser = Depends(staff),
    db: Session = Depends(get_db),
):
    stmt = svc.filtered_users(search=search, ou_id=ou_id, department_id=department_id,
                              enabled=enabled, locked=locked, group_id=group_id,
                              privileged=privileged, inactive_days=inactive_days)
    rows, total = svc.page(db, stmt, limit, offset)
    return Page(items=rows, total=total, limit=limit, offset=offset)


@router.post("/search", response_model=dict)
def natural_language_search(
    body: NLSearchIn,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    _: AppUser = Depends(staff),
    db: Session = Depends(get_db),
):
    """Map an allowlisted question to structured filters, then run the normal query."""
    try:
        parsed = nl_directory_search.parse(db, body.query)
    except nl_directory_search.UnsupportedQuery as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"{exc} Try: " + "; ".join(nl_directory_search.SUPPORTED_EXAMPLES),
        ) from None
    rows, total = svc.page(db, svc.filtered_users(**parsed.filters), limit, offset)
    return {
        "intents": parsed.intents,
        "filters": parsed.filters,
        "explanation": "Users where " + " and ".join(parsed.explanation),
        "results": Page[DirectoryUserOut](items=rows, total=total, limit=limit, offset=offset),
    }


@router.get("/search/examples", response_model=list[str])
def search_examples(_: AppUser = Depends(staff)):
    return nl_directory_search.SUPPORTED_EXAMPLES


@router.get("/inactive", response_model=Page[InactiveAccountOut])
def inactive(
    days: int = Query(90, ge=1, le=3650),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    _: AppUser = Depends(staff),
    db: Session = Depends(get_db),
):
    """Enabled accounts with no logon in `days` days (or never)."""
    rows, total = svc.inactive_accounts(db, days, limit, offset)
    return Page(items=rows, total=total, limit=limit, offset=offset)


@router.post("/users", response_model=DirectoryUserDetail, status_code=status.HTTP_201_CREATED)
def create_user(body: DirectoryUserCreate, actor: AppUser = Depends(staff),
                db: Session = Depends(get_db)):
    return svc.user_detail(db, svc.create_user(db, actor, body))


@router.get("/users/{employee_id}", response_model=DirectoryUserDetail)
def get_user(employee_id: int, _: AppUser = Depends(staff), db: Session = Depends(get_db)):
    return svc.user_detail(db, svc.get_user(db, employee_id))


@router.patch("/users/{employee_id}", response_model=DirectoryUserDetail)
def update_user(employee_id: int, body: DirectoryUserUpdate, actor: AppUser = Depends(staff),
                db: Session = Depends(get_db)):
    return svc.user_detail(db, svc.update_user(db, actor, employee_id, body))


@router.post("/users/{employee_id}/enable", response_model=DirectoryUserDetail)
def enable(employee_id: int, body: EnableIn, actor: AppUser = Depends(staff),
           db: Session = Depends(get_db)):
    return svc.user_detail(db, svc.enable(db, actor, employee_id, body.reason, body.override))


@router.post("/users/{employee_id}/disable", response_model=DirectoryUserDetail)
def disable(employee_id: int, body: ReasonIn, actor: AppUser = Depends(staff),
            db: Session = Depends(get_db)):
    return svc.user_detail(db, svc.disable(db, actor, employee_id, body.reason))


@router.post("/users/{employee_id}/lock", response_model=DirectoryUserDetail)
def lock(employee_id: int, body: ReasonIn, actor: AppUser = Depends(staff),
         db: Session = Depends(get_db)):
    """Simulate a lockout (e.g. to reproduce a ticket)."""
    return svc.user_detail(db, svc.set_lock(db, actor, employee_id, True, body.reason))


@router.post("/users/{employee_id}/unlock", response_model=DirectoryUserDetail)
def unlock(employee_id: int, body: ReasonIn, actor: AppUser = Depends(staff),
           db: Session = Depends(get_db)):
    return svc.user_detail(db, svc.set_lock(db, actor, employee_id, False, body.reason))


@router.post("/users/{employee_id}/reset-password", response_model=ResetPasswordOut)
def reset_password(employee_id: int, body: ReasonIn, actor: AppUser = Depends(staff),
                   db: Session = Depends(get_db)):
    return svc.reset_password(db, actor, employee_id, body.reason)


@router.get("/users/{employee_id}/group-history", response_model=list[MembershipHistoryOut])
def group_history(employee_id: int, _: AppUser = Depends(staff), db: Session = Depends(get_db)):
    return svc.membership_history(db, employee_id)


@router.post("/users/{employee_id}/groups", status_code=status.HTTP_201_CREATED,
             response_model=dict)
def add_group(employee_id: int, body: GroupAddIn, actor: AppUser = Depends(staff),
              db: Session = Depends(get_db)):
    m = svc.add_member(db, actor, employee_id, body.group_id, body.reason,
                       body.access_request_id)
    return {"membership_id": m.id, "status": m.status}


@router.post("/users/{employee_id}/groups/{group_id}/remove",
             status_code=status.HTTP_204_NO_CONTENT)
def remove_group(employee_id: int, group_id: int, body: ReasonIn,
                 actor: AppUser = Depends(staff), db: Session = Depends(get_db)) -> None:
    svc.remove_member(db, actor, employee_id, group_id, body.reason)


@router.get("/ous", response_model=list[OUOut])
def list_ous(_: AppUser = Depends(staff), db: Session = Depends(get_db)):
    return svc.list_ous(db)


@router.get("/groups", response_model=list[DirectoryGroupOut])
def list_groups(search: str | None = Query(None, max_length=100), privileged: bool | None = None,
                _: AppUser = Depends(staff), db: Session = Depends(get_db)):
    return svc.list_groups(db, search, privileged)


@router.get("/groups/{group_id}/members", response_model=list[GroupMemberOut])
def members(group_id: int, _: AppUser = Depends(staff), db: Session = Depends(get_db)):
    return svc.group_members(db, group_id)
