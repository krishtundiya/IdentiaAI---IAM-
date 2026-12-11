"""Access request lifecycle: submit, track, cancel, and controlled provisioning.

    pending (manager stage -> iam stage for privileged) -> approved | rejected | cancelled
    approved -> [policy validation] -> fulfilled | provisioning_failed | policy_blocked
    provisioning_failed -> (retry) -> fulfilled | provisioning_failed | policy_blocked

Approval (approval_service) and provisioning (here) are separate states. Provisioning
only ever starts from an approved request and re-validates deterministic policy first;
rejected, cancelled or pending requests can never provision.
"""

import json
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.permissions import Permission, role_has_permission
from app.models import (
    AccessGroup,
    AccessRequest,
    Application,
    Approval,
    AppUser,
    Employee,
    GroupEntitlement,
    SodRule,
    WorkflowStep,
)
from app.schemas.access_request import AccessRequestCreate
from app.services import provisioning, role_mapping
from app.services.approval_service import eligibility, is_privileged, stages_for
from app.services.audit_service import record_audit

OPEN = ("pending",)
PROVISIONABLE = ("approved", "provisioning_failed")


def _now() -> datetime:
    return datetime.now(UTC)


def is_staff(user: AppUser) -> bool:
    return role_has_permission(user.role, Permission.REQUEST_FULFIL)


def _audit(db: Session, actor: AppUser, action: str, req: AccessRequest, **details) -> None:
    record_audit(db, actor_user_id=actor.id, action=action, target_type="access_request",
                 target_id=req.id, details={"employee_id": req.employee_id,
                                            "group_id": req.group_id,
                                            "request_type": req.request_type, **details})


# --- scope -------------------------------------------------------------------------------

def _visible(user: AppUser):
    """Staff see all; others see requests they raised, for themselves, or for reports."""
    if is_staff(user):
        return None
    clauses = [AccessRequest.requested_by == user.id]
    if user.employee_id is not None:
        clauses.append(AccessRequest.employee_id == user.employee_id)
        if role_has_permission(user.role, Permission.EMPLOYEE_READ_REPORTS):
            reports = select(Employee.id).where(Employee.manager_id == user.employee_id)
            clauses.append(AccessRequest.employee_id.in_(reports))
    return or_(*clauses)


def get_request(db: Session, user: AppUser, request_id: int) -> AccessRequest:
    q = select(AccessRequest).where(AccessRequest.id == request_id)
    if (clause := _visible(user)) is not None:
        q = q.where(clause)
    req = db.scalar(q)
    if req is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Access request not found.")
    return req


def _can_request_for(db: Session, user: AppUser, employee: Employee) -> bool:
    if is_staff(user) or employee.id == user.employee_id:
        return True
    return (role_has_permission(user.role, Permission.EMPLOYEE_READ_REPORTS)
            and user.employee_id is not None and employee.manager_id == user.employee_id)


# --- create / cancel ---------------------------------------------------------------------

def create(db: Session, user: AppUser, data: AccessRequestCreate) -> AccessRequest:
    employee_id = data.employee_id or user.employee_id
    if employee_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Choose the identity the request is for.")
    emp = db.get(Employee, employee_id)
    if emp is None or not _can_request_for(db, user, emp):
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "You can only request access for yourself or your direct reports.")
    group = db.get(AccessGroup, data.group_id)
    if group is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown access group.")
    holds = provisioning.active_membership(db, emp.id, group.id) is not None
    if data.request_type == "grant":
        if emp.employment_status != "active":
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"Identity is {emp.employment_status}; it cannot receive access.")
        if holds:
            raise HTTPException(status.HTTP_409_CONFLICT, "The identity already has this access.")
    elif not holds:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "The identity does not hold this access, so it cannot be revoked.")
    duplicate = db.scalar(select(AccessRequest.id).where(
        AccessRequest.employee_id == emp.id, AccessRequest.group_id == group.id,
        AccessRequest.request_type == data.request_type,
        AccessRequest.status.in_(("pending", "approved", "provisioning_failed"))))
    if duplicate is not None:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"An open request for this access already exists (#{duplicate}).")

    req = AccessRequest(employee_id=emp.id, requested_by=user.id, group_id=group.id,
                        justification=data.justification, request_type=data.request_type,
                        status="pending", current_stage="manager",
                        required_stages=stages_for(data.request_type, group), updated_at=_now())
    db.add(req)
    db.flush()
    _audit(db, user, "access_request_created", req, privileged=is_privileged(group),
           required_stages=req.required_stages)
    db.commit()
    return req


def cancel(db: Session, user: AppUser, req: AccessRequest, reason: str) -> AccessRequest:
    if req.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, "Only pending requests can be cancelled.")
    if req.requested_by != user.id and req.employee_id != user.employee_id and not is_staff(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "Only the requester or the subject can cancel this request.")
    req.status, req.current_stage, req.updated_at = "cancelled", None, _now()
    _audit(db, user, "access_request_cancelled", req, reason=reason)
    db.commit()
    from app.services.workflow_service import resume_for_request
    resume_for_request(db, req.id, user)
    return req


# --- provisioning ------------------------------------------------------------------------

def _workflow_step(db: Session, req: AccessRequest) -> WorkflowStep | None:
    return db.scalar(select(WorkflowStep).where(WorkflowStep.access_request_id == req.id))


def _entitlement_ids(db: Session, group_ids: set[int]) -> set[int]:
    if not group_ids:
        return set()
    return set(db.scalars(select(GroupEntitlement.entitlement_id)
                          .where(GroupEntitlement.group_id.in_(group_ids))))


def sod_conflicts(db: Session, held_groups: set[int], new_group: int) -> list[str]:
    """SoD rules that granting `new_group` would newly violate, given the groups held."""
    new = _entitlement_ids(db, {new_group})
    held = _entitlement_ids(db, held_groups - {new_group})
    after = held | new
    out = []
    for rule in db.scalars(select(SodRule).where(SodRule.is_active.is_(True)).order_by(SodRule.name)):
        pair = {rule.entitlement_a_id, rule.entitlement_b_id}
        if pair <= after and not pair <= held:
            out.append(rule.name)
    return out


def policy_failure_message(checks: list[dict]) -> str:
    """Name each failed check, e.g. "Policy check failed: No segregation-of-duties
    conflict (Payment Creation vs Payment Approval)"."""
    failed = [f"{c['check']} ({c['detail']})" for c in checks if not c["passed"]]
    return "Policy check failed: " + "; ".join(failed)


def validate_policy(db: Session, req: AccessRequest) -> list[dict]:
    """Deterministic checks run immediately before provisioning."""
    emp = db.get(Employee, req.employee_id)
    group = db.get(AccessGroup, req.group_id)
    app = db.get(Application, group.application_id)
    checks = [
        {"check": "Request is approved", "passed": req.status in PROVISIONABLE,
         "detail": req.status},
        {"check": "Required approvals recorded",
         "passed": db.scalar(select(func.count()).select_from(Approval).where(
             Approval.request_id == req.id, Approval.decision == "approved"))
         >= req.required_stages, "detail": f"{req.required_stages} required"},
        {"check": "Application is active", "passed": app.is_active, "detail": app.name},
    ]
    if req.request_type == "grant":
        checks.append({"check": "Identity is active", "passed": emp.employment_status == "active",
                       "detail": emp.employment_status})
        checks.append({"check": "Directory account is enabled", "passed": emp.ad_account_enabled,
                       "detail": "enabled" if emp.ad_account_enabled else "disabled"})
        conflicts = sod_conflicts(db, role_mapping.active_group_ids(db, emp.id), group.id)
        checks.append({"check": "No segregation-of-duties conflict", "passed": not conflicts,
                       "detail": ", ".join(conflicts) or "none"})
    return checks


def provision(db: Session, actor: AppUser, req: AccessRequest) -> AccessRequest:
    if req.status not in PROVISIONABLE:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Request is {req.status}; only approved requests are provisioned.")
    if (step := _workflow_step(db, req)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"This request is provisioned by workflow #{step.workflow_id}.")
    checks = validate_policy(db, req)
    req.policy_result_json = json.dumps(checks)
    req.updated_at = _now()
    if not all(c["passed"] for c in checks):
        req.status = "policy_blocked"
        req.provisioning_error = policy_failure_message(checks)
        _audit(db, actor, "access_request_policy_blocked", req, failed=req.provisioning_error)
        db.commit()
        return req
    emp = db.get(Employee, req.employee_id)
    group = db.get(AccessGroup, req.group_id)
    ref = f"access_request:{req.id}"
    try:
        if req.request_type == "grant":
            outcome = provisioning.grant(db, actor, emp, group, source="access_request",
                                         reference=ref, access_request_id=req.id)
        else:
            outcome = provisioning.revoke(db, actor, emp, group, source="access_request",
                                          reference=ref)
    except provisioning.ProvisioningError as exc:
        req.status, req.provisioning_error = "provisioning_failed", exc.reason
        _audit(db, actor, "access_request_provisioning_failed", req, error=exc.reason)
        db.commit()
        return req
    req.status, req.provisioning_error, req.provisioned_at = "fulfilled", None, _now()
    _audit(db, actor, "access_request_fulfilled", req, outcome=outcome)
    db.commit()
    return req


# --- read models -------------------------------------------------------------------------

def _names(db: Session, req: AccessRequest) -> dict:
    emp = db.get(Employee, req.employee_id)
    group = db.get(AccessGroup, req.group_id)
    app = db.get(Application, group.application_id)
    requester = db.get(AppUser, req.requested_by)
    return {"employee_name": emp.name, "employee_number": emp.employee_number,
            "group_name": group.name, "application_name": app.name,
            "risk_level": group.risk_level, "privileged": is_privileged(group),
            "requested_by_name": requester.full_name if requester else None}


def to_summary(db: Session, req: AccessRequest) -> dict:
    return {"id": req.id, "employee_id": req.employee_id, "group_id": req.group_id,
            "request_type": req.request_type, "status": req.status,
            "current_stage": req.current_stage, "required_stages": req.required_stages,
            "justification": req.justification, "created_at": req.created_at,
            "updated_at": req.updated_at, "provisioned_at": req.provisioned_at,
            **_names(db, req)}


def to_detail(db: Session, user: AppUser, req: AccessRequest) -> dict:
    approvals = db.scalars(select(Approval).where(Approval.request_id == req.id)
                           .order_by(Approval.id)).all()
    users = {a.approver_user_id: db.get(AppUser, a.approver_user_id) for a in approvals}
    step = _workflow_step(db, req)
    return {
        **to_summary(db, req),
        "approvals": [{"stage": a.stage, "decision": a.decision, "comments": a.comments,
                       "approver_name": users[a.approver_user_id].full_name
                       if users[a.approver_user_id] else None, "decided_at": a.decided_at}
                      for a in approvals],
        "provisioning_error": req.provisioning_error,
        "policy_checks": json.loads(req.policy_result_json) if req.policy_result_json else None,
        "workflow_id": step.workflow_id if step else None,
        "can_decide": eligibility(db, user, req) is None,
        "can_cancel": req.status == "pending" and (
            req.requested_by == user.id or req.employee_id == user.employee_id
            or is_staff(user)),
        "can_provision": is_staff(user) and req.status in PROVISIONABLE and step is None,
    }


def list_requests(db: Session, user: AppUser, *, scope: str, status_: str | None,
                  request_type: str | None, limit: int, offset: int) -> tuple[list[dict], int]:
    q = select(AccessRequest)
    if scope == "mine":
        clauses = [AccessRequest.requested_by == user.id]
        if user.employee_id is not None:
            clauses.append(AccessRequest.employee_id == user.employee_id)
        q = q.where(or_(*clauses))
    elif (clause := _visible(user)) is not None:
        q = q.where(clause)
    if status_:
        q = q.where(AccessRequest.status == status_)
    if request_type:
        q = q.where(AccessRequest.request_type == request_type)
    q = q.order_by(AccessRequest.id.desc())
    if scope == "approvals":
        # Eligibility depends on stage, reporting line and earlier approvers: filter in code.
        pending = db.scalars(q.where(AccessRequest.status == "pending")).all()
        mine = [r for r in pending if eligibility(db, user, r) is None]
        return [to_summary(db, r) for r in mine[offset:offset + limit]], len(mine)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.limit(limit).offset(offset)).all()
    return [to_summary(db, r) for r in rows], total
