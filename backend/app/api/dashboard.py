from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.core.permissions import Permission
from app.models import AppUser
from app.services.dashboard_service import build_summary

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


class Metrics(BaseModel):
    total_identities: int
    active_identities: int
    inactive_identities: int
    applications: int
    pending_access_requests: int
    pending_approvals: int
    open_tickets: int
    failed_workflows: int
    high_risk_identities: int


class Bucket(BaseModel):
    label: str
    count: int


class Charts(BaseModel):
    ticket_categories: list[Bucket]
    department_identities: list[Bucket]
    risk_severity: list[Bucket]
    workflow_statuses: list[Bucket]


class Activity(BaseModel):
    id: int
    action: str
    target_type: str
    target_id: str
    actor_user_id: int | None
    actor_name: str | None = None
    created_at: datetime
    details: dict


class DashboardSummary(BaseModel):
    metrics: Metrics
    charts: Charts
    recent_activity: list[Activity] | None  # null when the caller may not view audit data


@router.get("/summary", response_model=DashboardSummary)
def summary(
    user: AppUser = Depends(require_permission(Permission.DASHBOARD_VIEW)),
    db: Session = Depends(get_db),
):
    return build_summary(db, user)
