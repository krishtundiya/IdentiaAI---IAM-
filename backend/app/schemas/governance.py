from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

ScopeType = Literal["all", "department", "application", "privileged"]
Severity = Literal["low", "medium", "high", "critical"]


class CampaignCreate(BaseModel):
    name: str = Field(min_length=3, max_length=150)
    description: str | None = Field(default=None, max_length=1000)
    start_date: date | None = None
    due_date: date
    scope_type: ScopeType = "all"
    scope_id: int | None = None
    reviewer_strategy: Literal["manager", "fixed"] = "manager"
    # Reviews items whose subject has no manager login (or all items for "fixed").
    fallback_reviewer_user_id: int


class DecisionIn(BaseModel):
    decision: Literal["retain", "revoke", "investigate"]
    comments: str | None = Field(default=None, max_length=1000)


class ReassignIn(BaseModel):
    reviewer_user_id: int
    reason: str = Field(min_length=3, max_length=500)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class Revocations(BaseModel):
    fulfilled: int
    awaiting_provisioning: int
    policy_blocked: int


class CampaignSummary(BaseModel):
    id: int
    name: str
    description: str | None
    status: str
    start_date: date
    due_date: date
    scope_type: str
    scope_id: int | None
    scope_label: str
    reviewer_strategy: str
    created_by_name: str | None
    created_at: datetime | None
    completed_at: datetime | None
    overdue: bool
    total: int
    pending: int
    investigate: int
    retain: int
    revoke: int
    completed: int
    percent_complete: float
    revocations: Revocations


class ReviewerProgress(BaseModel):
    reviewer_user_id: int
    reviewer_name: str
    total: int
    completed: int


class CampaignDetail(CampaignSummary):
    reviewers: list[ReviewerProgress]
    can_manage: bool


class ReviewItem(BaseModel):
    id: int
    campaign_id: int
    employee_id: int
    employee_name: str
    employee_number: str
    department: str | None
    employment_status: str
    group_id: int
    group_name: str
    application: str
    risk_level: str
    basis: str | None
    reviewer_user_id: int
    reviewer_name: str | None
    decision: str
    comments: str | None
    decided_at: datetime | None
    decided_by_name: str | None
    access_request_id: int | None
    remediation_status: str | None
    sod_rules: list[str]
    can_decide: bool


class MyReviewItem(ReviewItem):
    campaign_name: str
    due_date: date


class SodRuleCreate(BaseModel):
    name: str = Field(min_length=3, max_length=150)
    entitlement_a_id: int
    entitlement_b_id: int
    severity: Severity = "high"
    description: str | None = Field(default=None, max_length=1000)
    remediation: str | None = Field(default=None, max_length=1000)


class SodRuleUpdate(BaseModel):
    severity: Severity | None = None
    description: str | None = Field(default=None, max_length=1000)
    remediation: str | None = Field(default=None, max_length=1000)
    is_active: bool | None = None


class SodRuleOut(BaseModel):
    id: int
    name: str
    description: str | None
    severity: str
    remediation: str | None
    is_active: bool
    entitlement_a_id: int
    entitlement_b_id: int
    entitlement_a: str
    entitlement_b: str
    open_conflicts: int


class GroupVia(BaseModel):
    group_id: int
    group_name: str
    application: str


class SodConflictOut(BaseModel):
    id: int
    status: str
    status_note: str | None
    detected_at: datetime
    last_seen_at: datetime | None
    resolved_at: datetime | None
    updated_by_name: str | None
    rule_id: int
    rule_name: str
    severity: str
    entitlement_a: str
    entitlement_b: str
    employee_id: int
    employee_name: str
    employee_number: str
    department: str | None
    employment_status: str
    via_a: list[GroupVia]
    via_b: list[GroupVia]
    explanation: str
    remediation: str


class SodConflictList(BaseModel):
    disclaimer: str
    items: list[SodConflictOut]


class ConflictStatusIn(BaseModel):
    status: Literal["open", "investigating", "risk_accepted"]
    note: str = Field(min_length=3, max_length=1000)
