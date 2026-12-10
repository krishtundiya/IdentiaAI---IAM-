"""Simulated provisioning connector shared by JML workflows and access requests.

Every operation is idempotent: granting access that is already active, or revoking
access that is already gone, succeeds without changing anything. Operations never
commit; the caller owns the transaction. Each application has a simulated connector
that an administrator can switch offline to demonstrate failures and retries.
"""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AccessGroup, Application, AppUser, Employee, EmployeeGroup
from app.services.audit_service import record_audit

PRIVILEGED_RISK_LEVELS = {"high", "critical"}


class ProvisioningError(Exception):
    """A provisioning operation failed. `reason` is safe to show and store."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def is_privileged(group: AccessGroup) -> bool:
    return group.risk_level.lower() in PRIVILEGED_RISK_LEVELS


def _connector(db: Session, group: AccessGroup) -> Application:
    app = db.get(Application, group.application_id)
    if app.connector_status != "online":
        raise ProvisioningError(f"Simulated connector for {app.name} is offline.")
    return app


def active_membership(db: Session, employee_id: int, group_id: int) -> EmployeeGroup | None:
    m = db.scalar(select(EmployeeGroup).where(EmployeeGroup.employee_id == employee_id,
                                              EmployeeGroup.group_id == group_id))
    return m if m is not None and m.status == "active" else None


def grant(db: Session, actor: AppUser, emp: Employee, group: AccessGroup, *, source: str,
          reference: str, access_request_id: int | None = None) -> str:
    """Return "granted" or "already_present". Raises ProvisioningError."""
    if active_membership(db, emp.id, group.id):
        return "already_present"
    if emp.employment_status != "active":
        raise ProvisioningError(f"Identity is {emp.employment_status}; access cannot be granted.")
    if not emp.ad_account_enabled:
        raise ProvisioningError("Directory account is disabled; access cannot be granted.")
    _connector(db, group)
    membership = db.scalar(select(EmployeeGroup).where(EmployeeGroup.employee_id == emp.id,
                                                       EmployeeGroup.group_id == group.id))
    if membership is None:
        db.add(EmployeeGroup(employee_id=emp.id, group_id=group.id, status="active"))
    else:
        membership.status = "active"
        membership.assigned_at = datetime.now(UTC)
        membership.removed_at = None
    db.flush()
    record_audit(db, actor_user_id=actor.id, action="access_provisioned", target_type="employee",
                 target_id=emp.id, details={"group_id": group.id, "group_name": group.name,
                                            "source": source, "reference": reference,
                                            "access_request_id": access_request_id})
    return "granted"


def revoke(db: Session, actor: AppUser, emp: Employee, group: AccessGroup, *, source: str,
           reference: str) -> str:
    """Return "revoked" or "not_present". Raises ProvisioningError."""
    membership = active_membership(db, emp.id, group.id)
    if membership is None:
        return "not_present"
    _connector(db, group)
    membership.status = "removed"
    membership.removed_at = datetime.now(UTC)
    record_audit(db, actor_user_id=actor.id, action="access_revoked", target_type="employee",
                 target_id=emp.id, details={"group_id": group.id, "group_name": group.name,
                                            "source": source, "reference": reference})
    return "revoked"
