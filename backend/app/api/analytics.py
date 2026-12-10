from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.config import get_settings
from app.core.database import get_db
from app.core.permissions import Permission
from app.core.rate_limit import check_rate_limit
from app.models import AppUser
from app.schemas.analytics import (
    FindingStatusIn,
    IdentityRisk,
    IdentityRiskDetail,
    Overview,
    RiskFindingOut,
    RiskSummaryOut,
)
from app.services import employee_service
from app.services import risk_service as svc

router = APIRouter(prefix="/analytics", tags=["Security Analytics"])
analyst = require_permission(Permission.SECURITY_ANALYTICS)
STATUS = "^(unresolved|open|investigating|dismissed|resolved|all)$"


@router.get("/rules")
def rules(user: AppUser = Depends(analyst)) -> dict:
    """The documented detection rules, thresholds and scoring method."""
    return svc.rule_catalogue()


@router.get("/overview", response_model=Overview)
def overview(user: AppUser = Depends(analyst), db: Session = Depends(get_db)):
    """Re-evaluates the rules against current data first."""
    as_of = datetime.now(UTC)
    svc.sync(db, user, as_of)
    return svc.overview(db, as_of)


@router.get("/identities", response_model=list[IdentityRisk])
def identities(level: str | None = Query(default=None, pattern="^(low|medium|high|critical)$"),
               category: str | None = None, user: AppUser = Depends(analyst),
               db: Session = Depends(get_db)):
    svc.sync(db, user)
    rows = svc.identity_scores(db)
    return [r for r in rows if (not level or r["level"] == level)
            and (not category or category in r["categories"])]


@router.get("/identities/{employee_id}", response_model=IdentityRiskDetail)
def identity(employee_id: int, user: AppUser = Depends(analyst), db: Session = Depends(get_db)):
    emp = employee_service.get_employee_in_scope(db, user, employee_id)
    svc.sync(db, user)
    return svc.identity_detail(db, emp)


@router.post("/identities/{employee_id}/summary", response_model=RiskSummaryOut)
def summary(employee_id: int, user: AppUser = Depends(analyst), db: Session = Depends(get_db)):
    """AI explanation of the findings. Cannot add evidence or change the score."""
    check_rate_limit(f"risk-ai:{user.id}", get_settings().ai_requests_per_minute)
    emp = employee_service.get_employee_in_scope(db, user, employee_id)
    svc.sync(db, user)
    return svc.summarize(db, user, emp)


@router.get("/findings", response_model=list[RiskFindingOut])
def findings(rule_id: str | None = None,
             status_: str | None = Query(default="unresolved", alias="status", pattern=STATUS),
             severity: str | None = None, user: AppUser = Depends(analyst),
             db: Session = Depends(get_db)):
    svc.sync(db, user)
    return svc.findings(db, rule_id=rule_id, status_=status_, severity=severity)


@router.post("/findings/{finding_id}/status", response_model=RiskFindingOut)
def finding_status(finding_id: int, body: FindingStatusIn, user: AppUser = Depends(analyst),
                   db: Session = Depends(get_db)):
    row = svc.set_status(db, user, finding_id, body.status, body.note)
    return next(f for f in svc.findings(db, employee_id=row.employee_id, status_="all")
                if f["id"] == row.id)
