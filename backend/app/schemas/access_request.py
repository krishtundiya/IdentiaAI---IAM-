from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

RequestType = Literal["grant", "revoke"]
RequestStatus = Literal["pending", "approved", "rejected", "cancelled", "fulfilled",
                        "provisioning_failed", "policy_blocked"]
RequestScope = Literal["mine", "approvals", "all"]


class AccessRequestCreate(BaseModel):
    # Omitted => the request is for the caller's own identity.
    employee_id: int | None = None
    group_id: int
    request_type: RequestType = "grant"
    justification: str = Field(min_length=10, max_length=1000)


class DecisionIn(BaseModel):
    decision: Literal["approved", "rejected"]
    comments: str | None = Field(default=None, max_length=1000)


class CancelRequestIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class AccessRequestSummary(BaseModel):
    id: int
    employee_id: int
    employee_name: str
    employee_number: str
    group_id: int
    group_name: str
    application_name: str
    risk_level: str
    privileged: bool
    request_type: str
    status: str
    current_stage: str | None
    required_stages: int
    justification: str
    requested_by_name: str | None
    created_at: datetime
    updated_at: datetime | None
    provisioned_at: datetime | None


class ApprovalOut(BaseModel):
    stage: str
    decision: str
    comments: str | None
    approver_name: str | None
    decided_at: datetime


class PolicyCheck(BaseModel):
    check: str
    passed: bool
    detail: str


class AccessRequestDetail(AccessRequestSummary):
    approvals: list[ApprovalOut]
    provisioning_error: str | None
    policy_checks: list[PolicyCheck] | None
    workflow_id: int | None
    can_decide: bool
    can_cancel: bool
    can_provision: bool


class RoleOut(BaseModel):
    id: int
    name: str
    description: str | None
    departments: list[str]
    groups: list[dict]


class RoleAssignIn(BaseModel):
    role_id: int
    reason: str = Field(min_length=3, max_length=500)


class EffectiveGroup(BaseModel):
    group_id: int
    group_name: str
    application: str
    risk_level: str
    basis: Literal["role", "approved_request", "unexplained"]
    roles: list[str]
    entitlements: list[str]


class EffectiveAccess(BaseModel):
    employee_id: int
    employee_name: str
    department: str | None
    department_roles: list[str]
    assigned_roles: list[dict]
    actual: list[EffectiveGroup]
    missing: list[dict]
    excess: list[EffectiveGroup]
    sod_conflicts: list[dict]


class ExcessiveAccessRow(BaseModel):
    employee_id: int
    employee_name: str
    employee_number: str
    department: str | None
    employment_status: str
    reason: str
    group_id: int
    group_name: str
    application: str
    risk_level: str
