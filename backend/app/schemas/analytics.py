from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class RiskFindingOut(BaseModel):
    id: int
    employee_id: int
    employee_name: str
    employee_number: str
    rule_id: str
    rule_name: str
    category: str
    severity: str
    points: int
    summary: str
    evidence: list[dict]
    rule_description: str | None
    recommendation: str | None
    status: str
    status_note: str | None
    first_detected_at: datetime
    last_seen_at: datetime
    resolved_at: datetime | None
    updated_by_name: str | None


class IdentityRisk(BaseModel):
    employee_id: int
    employee_name: str
    employee_number: str
    department: str | None
    employment_status: str
    score: int
    level: str
    top_severity: str
    rule_ids: list[str]
    categories: list[str]
    open_findings: int


class Breakdown(BaseModel):
    rule_id: str
    rule_name: str
    points: int


class IdentityRiskDetail(BaseModel):
    employee_id: int
    employee_name: str
    employee_number: str
    department: str | None
    employment_status: str
    score: int
    level: str
    raw_points: int
    breakdown: list[Breakdown]
    findings: list[RiskFindingOut]
    disclaimer: str


class Overview(BaseModel):
    as_of: datetime
    identities_flagged: int
    identities_total: int
    by_level: dict[str, int]
    by_category: dict[str, int]
    by_rule: dict[str, int]
    by_status: dict[str, int]
    top_identities: list[IdentityRisk]
    disclaimer: str


class FindingStatusIn(BaseModel):
    status: Literal["open", "investigating", "dismissed"]
    note: str = Field(min_length=3, max_length=1000)


class RiskSummaryOut(BaseModel):
    employee_id: int
    summary: str
    cited_rules: list[str]
    provider: str
    model_name: str | None
    fallback_reason: str | None
    score: int
    level: str
    disclaimer: str
