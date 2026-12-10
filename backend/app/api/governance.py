from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.database import get_db
from app.core.permissions import Permission
from app.models import AppUser
from app.schemas.governance import (
    CampaignCreate,
    CampaignDetail,
    CampaignSummary,
    ConflictStatusIn,
    DecisionIn,
    MyReviewItem,
    ReasonIn,
    ReassignIn,
    ReviewItem,
    SodConflictList,
    SodConflictOut,
    SodRuleCreate,
    SodRuleOut,
    SodRuleUpdate,
)
from app.services import certification_service as cert
from app.services import sod_service as sod

router = APIRouter(tags=["Access Governance"])
manage = require_permission(Permission.CERTIFICATION_MANAGE)


# --- certification campaigns -------------------------------------------------------------

@router.get("/certifications", response_model=list[CampaignSummary])
def list_campaigns(user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)):
    """IAM staff see every campaign; reviewers see campaigns they have items in."""
    return cert.list_campaigns(db, user)


@router.get("/certifications/my-items", response_model=list[MyReviewItem])
def my_items(user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)):
    """Open (pending or under investigation) items assigned to me."""
    return cert.my_open_items(db, user)


@router.get("/certifications/reviewers")
def reviewers(user: AppUser = Depends(manage), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(select(AppUser).where(AppUser.is_active.is_(True),
                                            AppUser.role != "Employee")
                      .order_by(AppUser.full_name)).all()
    return [{"id": u.id, "full_name": u.full_name, "role": u.role} for u in rows]


@router.post("/certifications", response_model=CampaignDetail,
             status_code=status.HTTP_201_CREATED)
def create_campaign(body: CampaignCreate, user: AppUser = Depends(manage),
                    db: Session = Depends(get_db)):
    return _detail(db, user, cert.create_campaign(db, user, body))


def _detail(db: Session, user: AppUser, campaign) -> dict:
    return {**cert.summary(db, campaign, user),
            "reviewers": cert.reviewer_breakdown(db, campaign) if cert.is_manager(user) else [],
            "can_manage": cert.is_manager(user)}


@router.get("/certifications/{campaign_id}", response_model=CampaignDetail)
def get_campaign(campaign_id: int, user: AppUser = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    return _detail(db, user, cert.get_campaign(db, user, campaign_id))


@router.get("/certifications/{campaign_id}/items", response_model=list[ReviewItem])
def campaign_items(campaign_id: int, decision: str | None = Query(default=None, pattern=
                   "^(open|pending|investigate|retain|revoke)$"), mine: bool = False,
                   user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)):
    campaign = cert.get_campaign(db, user, campaign_id)
    return cert.item_rows(db, user, campaign, decision=decision, mine=mine)


@router.post("/certifications/{campaign_id}/items/{item_id}/decision", response_model=ReviewItem)
def decide(campaign_id: int, item_id: int, body: DecisionIn,
           user: AppUser = Depends(get_current_user), db: Session = Depends(get_db)):
    campaign = cert.get_campaign(db, user, campaign_id)
    item = cert.decide(db, user, campaign, item_id, body.decision, body.comments)
    db.refresh(campaign)
    return cert._rows(db, user, campaign, [item])[0]


@router.post("/certifications/{campaign_id}/items/{item_id}/reassign", response_model=ReviewItem)
def reassign(campaign_id: int, item_id: int, body: ReassignIn, user: AppUser = Depends(manage),
             db: Session = Depends(get_db)):
    campaign = cert.get_campaign(db, user, campaign_id)
    item = cert.reassign(db, user, campaign, item_id, body.reviewer_user_id, body.reason)
    return cert._rows(db, user, campaign, [item])[0]


@router.post("/certifications/{campaign_id}/remediate")
def remediate(campaign_id: int, user: AppUser = Depends(require_permission(
              Permission.REQUEST_FULFIL)), db: Session = Depends(get_db)) -> dict:
    """Provision the access removals raised by revoke decisions (policy-checked)."""
    return cert.remediate(db, user, cert.get_campaign(db, user, campaign_id))


@router.post("/certifications/{campaign_id}/cancel", response_model=CampaignDetail)
def cancel(campaign_id: int, body: ReasonIn, user: AppUser = Depends(manage),
           db: Session = Depends(get_db)):
    campaign = cert.cancel(db, user, cert.get_campaign(db, user, campaign_id), body.reason)
    return _detail(db, user, campaign)


@router.get("/certifications/{campaign_id}/export")
def export(campaign_id: int, user: AppUser = Depends(manage), db: Session = Depends(get_db)):
    campaign = cert.get_campaign(db, user, campaign_id)
    body = cert.export_csv(db, user, campaign)
    return Response(content=body, media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="certification-{campaign.id}.csv"'})


# --- segregation of duties ---------------------------------------------------------------

@router.get("/sod/rules", response_model=list[SodRuleOut])
def sod_rules(user: AppUser = Depends(manage), db: Session = Depends(get_db)):
    return sod.list_rules(db)


@router.get("/sod/entitlements")
def entitlements(user: AppUser = Depends(manage), db: Session = Depends(get_db)) -> list[dict]:
    return sod.entitlement_catalogue(db)


@router.post("/sod/rules", response_model=SodRuleOut, status_code=status.HTTP_201_CREATED)
def create_rule(body: SodRuleCreate, user: AppUser = Depends(require_permission(
                Permission.POLICY_MANAGE)), db: Session = Depends(get_db)):
    rule = sod.create_rule(db, user, **body.model_dump())
    return next(r for r in sod.list_rules(db) if r["id"] == rule.id)


@router.patch("/sod/rules/{rule_id}", response_model=SodRuleOut)
def update_rule(rule_id: int, body: SodRuleUpdate, user: AppUser = Depends(require_permission(
                Permission.POLICY_MANAGE)), db: Session = Depends(get_db)):
    sod.update_rule(db, user, rule_id, body.model_dump(exclude_unset=True))
    return next(r for r in sod.list_rules(db) if r["id"] == rule_id)


@router.post("/sod/scan")
def scan(user: AppUser = Depends(manage), db: Session = Depends(get_db)) -> dict:
    return sod.scan(db, user)


@router.get("/sod/conflicts", response_model=SodConflictList)
def conflicts(status_: str | None = Query(default="unresolved", alias="status", pattern=
              "^(unresolved|open|investigating|risk_accepted|resolved)$"),
              rule_id: int | None = None, employee_id: int | None = None,
              severity: str | None = None, user: AppUser = Depends(manage),
              db: Session = Depends(get_db)):
    """Synchronises with live access data first, so results reflect current memberships."""
    sod.scan(db, user)
    return {"disclaimer": sod.DISCLAIMER,
            "items": sod.conflict_rows(db, status_=status_, rule_id=rule_id,
                                       employee_id=employee_id, severity=severity)}


@router.post("/sod/conflicts/{conflict_id}/status", response_model=SodConflictOut)
def conflict_status(conflict_id: int, body: ConflictStatusIn, user: AppUser = Depends(manage),
                    db: Session = Depends(get_db)):
    c = sod.set_status(db, user, conflict_id, body.status, body.note)
    return next(r for r in sod.conflict_rows(db, status_=None, employee_id=c.employee_id)
                if r["id"] == c.id)
