"""Access-request approval rules, enforced server-side.

This phase only records the *decision*. Provisioning is a separate step that is
built in a later phase; an approval here never changes group membership.
"""

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.permissions import Permission, role_has_permission
from app.models import AccessGroup, AccessRequest, Approval, AppUser, Employee
from app.services.audit_service import record_audit

PRIVILEGED_RISK_LEVELS = {"high", "critical"}


def is_privileged(group: AccessGroup) -> bool:
    return group.risk_level.lower() in PRIVILEGED_RISK_LEVELS


def decide_request(
    db: Session, approver: AppUser, request_id: int, decision: str, comments: str | None
) -> AccessRequest:
    req = db.get(AccessRequest, request_id)
    if req is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Access request not found.")

    # Decisions are final: an ordinary action cannot flip a decided request.
    if req.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, "Request has already been decided.")

    group = db.get(AccessGroup, req.group_id)
    privileged = is_privileged(group)

    def deny(reason: str) -> HTTPException:
        record_audit(
            db, actor_user_id=approver.id, action="approval_denied",
            target_type="access_request", target_id=req.id, details={"reason": reason},
        )
        db.commit()
        return HTTPException(status.HTTP_403_FORBIDDEN, "You may not decide this request.")

    # Separation of duties: nobody decides a request they raised or that grants
    # access to their own identity (stricter than "privileged only" by design).
    if req.requested_by == approver.id or (
        approver.employee_id is not None and approver.employee_id == req.employee_id
    ):
        raise deny("self_approval")

    needed = (
        Permission.REQUEST_APPROVE_PRIVILEGED if privileged else Permission.REQUEST_APPROVE_STANDARD
    )
    if not role_has_permission(approver.role, needed):
        raise deny("missing_permission_privileged" if privileged else "missing_permission")

    # Managers (who lack read-all) may only decide for their direct reports.
    if not role_has_permission(approver.role, Permission.EMPLOYEE_READ_ALL):
        subject = db.get(Employee, req.employee_id)
        if (
            approver.employee_id is None
            or subject is None
            or subject.manager_id != approver.employee_id
        ):
            raise deny("outside_reporting_scope")

    req.status = decision
    db.add(
        Approval(request_id=req.id, approver_user_id=approver.id, decision=decision,
                 comments=comments)
    )
    record_audit(
        db, actor_user_id=approver.id, action=f"access_request_{decision}",
        target_type="access_request", target_id=req.id,
        details={"privileged": privileged, "group_id": group.id},
    )
    db.commit()
    # A JML workflow may be waiting on this decision (approval checkpoint).
    from app.services.workflow_service import resume_for_request
    resume_for_request(db, req.id, approver)
    db.refresh(req)
    return req
