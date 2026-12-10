"""Access-request approval rules, enforced server-side.

Stages:
- standard grant or any revoke: one "manager" stage
- privileged grant (risk high/critical): "manager" stage, then an additional "iam" stage

Who may decide:
- manager stage: the subject's line manager, or IAM staff acting for the business
- iam stage: IAM staff with privileged-approval permission, and not the person who
  approved the manager stage
- never the requester, never the subject (no self-approval), never twice for one request

A decision only records approval. Provisioning is a separate, later state.
Decisions are final: an ordinary user action cannot change a decided request.
"""

from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.permissions import Permission, role_has_permission
from app.models import AccessGroup, AccessRequest, Approval, AppUser, Employee
from app.services.audit_service import record_audit
from app.services.provisioning import PRIVILEGED_RISK_LEVELS

STAGES = ("manager", "iam")


def is_privileged(group: AccessGroup) -> bool:
    return group.risk_level.lower() in PRIVILEGED_RISK_LEVELS


def stages_for(request_type: str, group: AccessGroup) -> int:
    return 2 if request_type == "grant" and is_privileged(group) else 1


def eligibility(db: Session, approver: AppUser, req: AccessRequest) -> str | None:
    """Return None if `approver` may decide the current stage, else a denial reason."""
    if req.status != "pending":
        return "not_pending"
    stage = req.current_stage or "manager"  # rows created before staged approval
    if req.requested_by == approver.id:
        return "self_approval"
    if approver.employee_id is not None and approver.employee_id == req.employee_id:
        return "self_approval"
    if any(a.approver_user_id == approver.id for a in req.approvals):
        return "already_approved_earlier_stage"
    iam = role_has_permission(approver.role, Permission.REQUEST_APPROVE_PRIVILEGED)
    if stage == "iam":
        return None if iam else "missing_permission_privileged"
    # manager stage
    if iam:
        return None
    if not role_has_permission(approver.role, Permission.REQUEST_APPROVE_STANDARD):
        return "missing_permission"
    subject = db.get(Employee, req.employee_id)
    if approver.employee_id is None or subject is None or subject.manager_id != approver.employee_id:
        return "outside_reporting_scope"
    return None


def decide_request(
    db: Session, approver: AppUser, request_id: int, decision: str, comments: str | None
) -> AccessRequest:
    req = db.get(AccessRequest, request_id)
    if req is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Access request not found.")
    if req.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, "Request has already been decided.")
    if decision == "rejected" and not (comments and comments.strip()):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "A comment is required when rejecting a request.")

    group = db.get(AccessGroup, req.group_id)
    reason = eligibility(db, approver, req)
    if reason is not None:
        record_audit(db, actor_user_id=approver.id, action="approval_denied",
                     target_type="access_request", target_id=req.id,
                     details={"reason": reason, "stage": req.current_stage})
        db.commit()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You may not decide this request.")

    stage = req.current_stage or "manager"
    db.add(Approval(request_id=req.id, approver_user_id=approver.id, decision=decision,
                    comments=comments, stage=stage))
    if decision == "rejected":
        req.status, req.current_stage = "rejected", None
    elif stage == "manager" and req.required_stages > 1:
        req.current_stage = "iam"  # privileged: additional IAM approval still needed
    else:
        req.status, req.current_stage = "approved", None
    req.updated_at = datetime.now(UTC)
    record_audit(db, actor_user_id=approver.id, action=f"access_request_{decision}",
                 target_type="access_request", target_id=req.id,
                 details={"stage": stage, "privileged": is_privileged(group),
                          "group_id": group.id, "status_after": req.status,
                          "next_stage": req.current_stage})
    db.commit()
    if req.status != "pending":
        # A JML workflow may be waiting on this decision (approval checkpoint).
        from app.services.workflow_service import resume_for_request
        resume_for_request(db, req.id, approver)
    db.refresh(req)
    return req
