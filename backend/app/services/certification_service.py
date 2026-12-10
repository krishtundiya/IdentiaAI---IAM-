"""Access certification campaigns.

A campaign fixes its scope when it is created: one review item per active membership in
scope, each assigned to one reviewer. Reviewers decide their own items:

    retain       - access confirmed (final)
    revoke       - access must go (final): raises an approved revoke access request that IAM
                   staff provision through the normal, policy-checked removal process
    investigate  - not yet decided; needs follow-up, then retain or revoke

Completion = final items (retain + revoke) / all items. The campaign completes by itself
when every item is final. Nobody reviews their own access.
"""

import csv
import io
from datetime import UTC, date, datetime

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import Permission, role_has_permission
from app.models import (
    AccessGroup,
    AccessRequest,
    AccessReviewCampaign,
    AccessReviewItem,
    Application,
    Approval,
    AppUser,
    Department,
    Employee,
    EmployeeGroup,
    GroupEntitlement,
    SodConflict,
    SodRule,
)
from app.services import rbac_service
from app.services.audit_service import record_audit

FINAL = ("retain", "revoke")
OPEN_ITEM = ("pending", "investigate")
OPEN_REQUEST = ("pending", "approved", "provisioning_failed")
PRIVILEGED = ("high", "critical")


def _now() -> datetime:
    return datetime.now(UTC)


def is_manager(user: AppUser) -> bool:
    return role_has_permission(user.role, Permission.CERTIFICATION_MANAGE)


def _audit(db: Session, actor: AppUser, action: str, target_type: str, target_id, **details):
    record_audit(db, actor_user_id=actor.id, action=action, target_type=target_type,
                 target_id=target_id, details=details)


# --- create ------------------------------------------------------------------------------

def _scope_query(db: Session, scope_type: str, scope_id: int | None):
    q = (select(EmployeeGroup, Employee)
         .join(Employee, Employee.id == EmployeeGroup.employee_id)
         .join(AccessGroup, AccessGroup.id == EmployeeGroup.group_id)
         .where(EmployeeGroup.status == "active"))
    if scope_type == "department":
        if db.get(Department, scope_id or 0) is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown department.")
        q = q.where(Employee.department_id == scope_id)
    elif scope_type == "application":
        if db.get(Application, scope_id or 0) is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown application.")
        q = q.where(AccessGroup.application_id == scope_id)
    elif scope_type == "privileged":
        q = q.where(func.lower(AccessGroup.risk_level).in_(PRIVILEGED))
    return q.order_by(Employee.name, EmployeeGroup.group_id)


def _pick_reviewer(candidates: list[AppUser | None], subject_id: int) -> AppUser | None:
    for user in candidates:
        if user is not None and user.is_active and user.employee_id != subject_id:
            return user
    return None


def create_campaign(db: Session, actor: AppUser, data) -> AccessReviewCampaign:
    start = data.start_date or date.today()
    if data.due_date < start:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "The due date must be on or after the start date.")
    if db.scalar(select(AccessReviewCampaign.id).where(AccessReviewCampaign.name == data.name)):
        raise HTTPException(status.HTTP_409_CONFLICT, "A campaign with this name already exists.")
    fallback = db.get(AppUser, data.fallback_reviewer_user_id)
    if fallback is None or not fallback.is_active:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown fallback reviewer.")
    if not role_has_permission(fallback.role, Permission.REQUEST_APPROVE_STANDARD):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "The fallback reviewer must be a manager or IAM staff.")
    rows = db.execute(_scope_query(db, data.scope_type, data.scope_id)).all()
    if not rows:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "No active access matches this scope.")

    by_employee = {u.employee_id: u for u in db.scalars(select(AppUser).where(
        AppUser.employee_id.is_not(None)))}
    employees = list({e.id: e for _, e in rows}.values())
    basis = rbac_service.membership_basis(db, employees)

    campaign = AccessReviewCampaign(
        name=data.name, description=data.description, status="active", start_date=start,
        due_date=data.due_date, scope_type=data.scope_type, scope_id=data.scope_id,
        reviewer_strategy=data.reviewer_strategy, fallback_reviewer_user_id=fallback.id,
        created_by_user_id=actor.id)
    db.add(campaign)
    db.flush()
    reviewers: dict[int, int] = {}
    for membership, emp in rows:
        manager = by_employee.get(emp.manager_id) if data.reviewer_strategy == "manager" else None
        reviewer = _pick_reviewer([manager, fallback, actor], emp.id)
        if reviewer is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                f"No eligible reviewer for {emp.name}: reviewers cannot "
                                "certify their own access.")
        reviewers[reviewer.id] = reviewers.get(reviewer.id, 0) + 1
        db.add(AccessReviewItem(
            campaign_id=campaign.id, employee_group_id=membership.id, employee_id=emp.id,
            group_id=membership.group_id, reviewer_user_id=reviewer.id, decision="pending",
            basis=basis.get((emp.id, membership.group_id), "unexplained")))
    _audit(db, actor, "certification_campaign_created", "access_review_campaign", campaign.id,
           name=campaign.name, scope_type=data.scope_type, scope_id=data.scope_id,
           items=len(rows), reviewers=reviewers)
    db.commit()
    return campaign


# --- access ------------------------------------------------------------------------------

def get_campaign(db: Session, user: AppUser, campaign_id: int) -> AccessReviewCampaign:
    c = db.get(AccessReviewCampaign, campaign_id)
    if c is None or not (is_manager(user) or db.scalar(select(AccessReviewItem.id).where(
            AccessReviewItem.campaign_id == c.id,
            AccessReviewItem.reviewer_user_id == user.id).limit(1))):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Campaign not found.")
    return c


def _get_item(db: Session, campaign: AccessReviewCampaign, item_id: int) -> AccessReviewItem:
    item = db.get(AccessReviewItem, item_id)
    if item is None or item.campaign_id != campaign.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Review item not found.")
    return item


def _require_active(campaign: AccessReviewCampaign) -> None:
    if campaign.status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, f"Campaign is {campaign.status}.")


# --- decisions ---------------------------------------------------------------------------

def _raise_revoke_request(db: Session, actor: AppUser, campaign: AccessReviewCampaign,
                          item: AccessReviewItem, comments: str) -> AccessRequest | None:
    membership = db.get(EmployeeGroup, item.employee_group_id)
    if membership is None or membership.status != "active":
        return None  # access already gone; nothing to remove
    existing = db.scalar(select(AccessRequest).where(
        AccessRequest.employee_id == item.employee_id, AccessRequest.group_id == item.group_id,
        AccessRequest.request_type == "revoke", AccessRequest.status.in_(OPEN_REQUEST)))
    if existing is not None:
        return existing
    req = AccessRequest(
        employee_id=item.employee_id, requested_by=actor.id, group_id=item.group_id,
        request_type="revoke", status="approved", required_stages=1, current_stage=None,
        justification=f"Certification '{campaign.name}' (item #{item.id}): {comments}",
        updated_at=_now())
    db.add(req)
    db.flush()
    # The reviewer's decision is the approval; provisioning remains a separate IAM step.
    db.add(Approval(request_id=req.id, approver_user_id=actor.id, decision="approved",
                    stage="manager", comments=f"Certification revoke decision: {comments}"))
    _audit(db, actor, "access_request_created", "access_request", req.id,
           employee_id=req.employee_id, group_id=req.group_id, request_type="revoke",
           source="certification", campaign_id=campaign.id, item_id=item.id)
    return req


def _maybe_complete(db: Session, actor: AppUser, campaign: AccessReviewCampaign) -> None:
    db.flush()  # sessions don't autoflush; the count must see this decision
    remaining = db.scalar(select(func.count()).select_from(AccessReviewItem).where(
        AccessReviewItem.campaign_id == campaign.id,
        AccessReviewItem.decision.in_(OPEN_ITEM)))
    if remaining == 0 and campaign.status == "active":
        campaign.status, campaign.completed_at = "completed", _now()
        _audit(db, actor, "certification_campaign_completed", "access_review_campaign",
               campaign.id, name=campaign.name)


def decide(db: Session, actor: AppUser, campaign: AccessReviewCampaign, item_id: int,
           decision: str, comments: str | None) -> AccessReviewItem:
    _require_active(campaign)
    item = _get_item(db, campaign, item_id)
    denied = None
    if item.reviewer_user_id != actor.id:
        denied = "not_assigned_reviewer"
    elif actor.employee_id is not None and actor.employee_id == item.employee_id:
        denied = "self_review"
    if denied:
        _audit(db, actor, "certification_decision_denied", "access_review_item", item.id,
               reason=denied, campaign_id=campaign.id)
        db.commit()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the assigned reviewer can decide "
                            "this item, and never for their own access.")
    if item.decision in FINAL:
        raise HTTPException(status.HTTP_409_CONFLICT, "This item has already been decided.")
    comments = (comments or "").strip() or None
    if decision in ("revoke", "investigate") and not comments:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            f"A comment is required to {decision}.")
    before = item.decision
    item.decision, item.comments = decision, comments
    item.decided_by_user_id, item.decided_at = actor.id, _now()
    if decision == "revoke":
        req = _raise_revoke_request(db, actor, campaign, item, comments)
        item.access_request_id = req.id if req else None
    _audit(db, actor, f"certification_item_{decision}", "access_review_item", item.id,
           campaign_id=campaign.id, employee_id=item.employee_id, group_id=item.group_id,
           before=before, comments=comments, access_request_id=item.access_request_id)
    _maybe_complete(db, actor, campaign)
    db.commit()
    return item


def reassign(db: Session, actor: AppUser, campaign: AccessReviewCampaign, item_id: int,
             reviewer_user_id: int, reason: str) -> AccessReviewItem:
    _require_active(campaign)
    item = _get_item(db, campaign, item_id)
    if item.decision in FINAL:
        raise HTTPException(status.HTTP_409_CONFLICT, "Decided items cannot be reassigned.")
    reviewer = db.get(AppUser, reviewer_user_id)
    if reviewer is None or not reviewer.is_active:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown reviewer.")
    if not role_has_permission(reviewer.role, Permission.REQUEST_APPROVE_STANDARD):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Reviewers must be managers or IAM staff.")
    if reviewer.employee_id == item.employee_id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Reviewers cannot certify their own access.")
    before, item.reviewer_user_id = item.reviewer_user_id, reviewer.id
    _audit(db, actor, "certification_item_reassigned", "access_review_item", item.id,
           campaign_id=campaign.id, before=before, after=reviewer.id, reason=reason)
    db.commit()
    return item


def cancel(db: Session, actor: AppUser, campaign: AccessReviewCampaign, reason: str):
    _require_active(campaign)
    campaign.status, campaign.completed_at = "cancelled", _now()
    _audit(db, actor, "certification_campaign_cancelled", "access_review_campaign",
           campaign.id, reason=reason)
    db.commit()
    return campaign


def remediate(db: Session, actor: AppUser, campaign: AccessReviewCampaign) -> dict:
    """Provision every revoke decision whose access request is still waiting."""
    from app.services import access_request_service

    outcomes: dict[str, int] = {}
    items = db.scalars(select(AccessReviewItem).where(
        AccessReviewItem.campaign_id == campaign.id, AccessReviewItem.decision == "revoke",
        AccessReviewItem.access_request_id.is_not(None))).all()
    for item in items:
        req = db.get(AccessRequest, item.access_request_id)
        if req.status not in access_request_service.PROVISIONABLE:
            continue
        req = access_request_service.provision(db, actor, req)
        outcomes[req.status] = outcomes.get(req.status, 0) + 1
    _audit(db, actor, "certification_remediation_run", "access_review_campaign", campaign.id,
           outcomes=outcomes)
    db.commit()
    return outcomes


# --- read models -------------------------------------------------------------------------

def summary(db: Session, campaign: AccessReviewCampaign, user: AppUser | None = None) -> dict:
    q = select(AccessReviewItem.decision, func.count()).where(
        AccessReviewItem.campaign_id == campaign.id)
    if user is not None and not is_manager(user):
        q = q.where(AccessReviewItem.reviewer_user_id == user.id)
    counts = dict(db.execute(q.group_by(AccessReviewItem.decision)).all())
    total = sum(counts.values())
    done = counts.get("retain", 0) + counts.get("revoke", 0)
    req_status = dict(db.execute(
        select(AccessRequest.status, func.count())
        .join(AccessReviewItem, AccessReviewItem.access_request_id == AccessRequest.id)
        .where(AccessReviewItem.campaign_id == campaign.id)
        .group_by(AccessRequest.status)).all())
    creator = db.get(AppUser, campaign.created_by_user_id) if campaign.created_by_user_id else None
    return {
        "id": campaign.id, "name": campaign.name, "description": campaign.description,
        "status": campaign.status, "start_date": campaign.start_date,
        "due_date": campaign.due_date, "scope_type": campaign.scope_type,
        "scope_id": campaign.scope_id, "scope_label": _scope_label(db, campaign),
        "reviewer_strategy": campaign.reviewer_strategy,
        "created_by_name": creator.full_name if creator else None,
        "created_at": campaign.created_at, "completed_at": campaign.completed_at,
        "overdue": campaign.status == "active" and campaign.due_date < date.today(),
        "total": total, "pending": counts.get("pending", 0),
        "investigate": counts.get("investigate", 0), "retain": counts.get("retain", 0),
        "revoke": counts.get("revoke", 0), "completed": done,
        "percent_complete": round(100 * done / total, 1) if total else 0.0,
        "revocations": {"fulfilled": req_status.get("fulfilled", 0),
                        "awaiting_provisioning": req_status.get("approved", 0)
                        + req_status.get("provisioning_failed", 0),
                        "policy_blocked": req_status.get("policy_blocked", 0)},
    }


def _scope_label(db: Session, c: AccessReviewCampaign) -> str:
    if c.scope_type == "department":
        d = db.get(Department, c.scope_id)
        return f"Department: {d.name if d else c.scope_id}"
    if c.scope_type == "application":
        a = db.get(Application, c.scope_id)
        return f"Application: {a.name if a else c.scope_id}"
    if c.scope_type == "privileged":
        return "Privileged (high/critical) access"
    return "All active access"


def reviewer_breakdown(db: Session, campaign: AccessReviewCampaign) -> list[dict]:
    rows = db.execute(
        select(AppUser.id, AppUser.full_name, AccessReviewItem.decision, func.count())
        .join(AppUser, AppUser.id == AccessReviewItem.reviewer_user_id)
        .where(AccessReviewItem.campaign_id == campaign.id)
        .group_by(AppUser.id, AppUser.full_name, AccessReviewItem.decision)).all()
    out: dict[int, dict] = {}
    for uid, name, decision, n in rows:
        r = out.setdefault(uid, {"reviewer_user_id": uid, "reviewer_name": name, "total": 0,
                                 "completed": 0})
        r["total"] += n
        if decision in FINAL:
            r["completed"] += n
    return sorted(out.values(), key=lambda r: r["reviewer_name"])


def list_campaigns(db: Session, user: AppUser) -> list[dict]:
    q = select(AccessReviewCampaign).order_by(AccessReviewCampaign.id.desc())
    if not is_manager(user):
        q = q.where(AccessReviewCampaign.id.in_(select(AccessReviewItem.campaign_id).where(
            AccessReviewItem.reviewer_user_id == user.id)))
    return [summary(db, c, user) for c in db.scalars(q)]


def _sod_by_item(db: Session, items: list[AccessReviewItem]) -> dict[int, list[str]]:
    """item id -> unresolved SoD rules this membership contributes to."""
    emp_ids = {i.employee_id for i in items}
    conflicts = db.execute(select(SodConflict.employee_id, SodRule).join(
        SodRule, SodRule.id == SodConflict.rule_id).where(
        SodConflict.status != "resolved", SodConflict.employee_id.in_(emp_ids or {0}))).all()
    if not conflicts:
        return {}
    group_ents: dict[int, set[int]] = {}
    for gid, eid in db.execute(select(GroupEntitlement.group_id,
                                      GroupEntitlement.entitlement_id)):
        group_ents.setdefault(gid, set()).add(eid)
    out: dict[int, list[str]] = {}
    for item in items:
        ents = group_ents.get(item.group_id, set())
        for emp_id, rule in conflicts:
            if emp_id == item.employee_id and ents & {rule.entitlement_a_id,
                                                      rule.entitlement_b_id}:
                out.setdefault(item.id, []).append(rule.name)
    return out


def item_rows(db: Session, user: AppUser, campaign: AccessReviewCampaign, *,
              decision: str | None = None, mine: bool = False) -> list[dict]:
    q = select(AccessReviewItem).where(AccessReviewItem.campaign_id == campaign.id)
    if mine or not is_manager(user):
        q = q.where(AccessReviewItem.reviewer_user_id == user.id)
    if decision == "open":
        q = q.where(AccessReviewItem.decision.in_(OPEN_ITEM))
    elif decision:
        q = q.where(AccessReviewItem.decision == decision)
    items = db.scalars(q.order_by(AccessReviewItem.id)).all()
    return _rows(db, user, campaign, items)


def _rows(db: Session, user: AppUser, campaign, items: list[AccessReviewItem]) -> list[dict]:
    emps = {e.id: e for e in db.scalars(select(Employee).where(
        Employee.id.in_({i.employee_id for i in items} or {0})))}
    groups = {g.id: (g, app) for g, app in db.execute(
        select(AccessGroup, Application.name)
        .join(Application, Application.id == AccessGroup.application_id))}
    users = dict(db.execute(select(AppUser.id, AppUser.full_name)).all())
    depts = dict(db.execute(select(Department.id, Department.name)).all())
    reqs = {r.id: r for r in db.scalars(select(AccessRequest).where(AccessRequest.id.in_(
        {i.access_request_id for i in items if i.access_request_id} or {0})))}
    sod = _sod_by_item(db, items)
    active = campaign.status == "active"
    out = []
    for i in items:
        emp, (group, app) = emps[i.employee_id], groups[i.group_id]
        req = reqs.get(i.access_request_id)
        out.append({
            "id": i.id, "campaign_id": i.campaign_id, "employee_id": emp.id,
            "employee_name": emp.name, "employee_number": emp.employee_number,
            "department": depts.get(emp.department_id),
            "employment_status": emp.employment_status, "group_id": group.id,
            "group_name": group.name, "application": app, "risk_level": group.risk_level,
            "basis": i.basis, "reviewer_user_id": i.reviewer_user_id,
            "reviewer_name": users.get(i.reviewer_user_id), "decision": i.decision,
            "comments": i.comments, "decided_at": i.decided_at,
            "decided_by_name": users.get(i.decided_by_user_id),
            "access_request_id": i.access_request_id,
            "remediation_status": req.status if req else None,
            "sod_rules": sod.get(i.id, []),
            "can_decide": active and i.decision in OPEN_ITEM and i.reviewer_user_id == user.id
            and user.employee_id != i.employee_id,
        })
    return out


def my_open_items(db: Session, user: AppUser) -> list[dict]:
    out = []
    campaigns = db.scalars(select(AccessReviewCampaign).where(
        AccessReviewCampaign.status == "active",
        AccessReviewCampaign.id.in_(select(AccessReviewItem.campaign_id).where(
            AccessReviewItem.reviewer_user_id == user.id,
            AccessReviewItem.decision.in_(OPEN_ITEM))))).all()
    for c in campaigns:
        for row in item_rows(db, user, c, decision="open", mine=True):
            out.append({**row, "campaign_name": c.name, "due_date": c.due_date})
    return out


EXPORT_COLUMNS = ["item_id", "employee_number", "employee_name", "department",
                  "employment_status", "application", "group_name", "risk_level", "basis",
                  "reviewer", "decision", "comments", "decided_by", "decided_at",
                  "access_request_id", "remediation_status", "sod_rules"]


def export_csv(db: Session, user: AppUser, campaign: AccessReviewCampaign) -> str:
    s = summary(db, campaign)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([f"# Certification export: {campaign.name} ({s['status']}); "
                f"{s['completed']}/{s['total']} complete ({s['percent_complete']}%); "
                f"due {campaign.due_date}; synthetic data"])
    w.writerow(EXPORT_COLUMNS)
    for r in item_rows(db, user, campaign):
        w.writerow([r["id"], r["employee_number"], r["employee_name"], r["department"] or "",
                    r["employment_status"], r["application"], r["group_name"], r["risk_level"],
                    r["basis"] or "", r["reviewer_name"] or "", r["decision"],
                    _safe(r["comments"]), r["decided_by_name"] or "",
                    r["decided_at"].isoformat() if r["decided_at"] else "",
                    r["access_request_id"] or "", r["remediation_status"] or "",
                    "; ".join(r["sod_rules"])])
    _audit(db, user, "certification_exported", "access_review_campaign", campaign.id,
           rows=s["total"])
    db.commit()
    return buf.getvalue()


def _safe(value: str | None) -> str:
    """Neutralise spreadsheet formula injection in free text."""
    if not value:
        return ""
    return "'" + value if value[0] in "=+-@\t\r" else value
