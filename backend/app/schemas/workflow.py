from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.employee import EmployeeCreate

WorkflowType = Literal["joiner", "mover", "leaver"]
WorkflowStatus = Literal["pending", "in_progress", "awaiting_approval", "failed", "completed",
                         "cancelled"]


class _Reason(BaseModel):
    reason: str = Field(min_length=5, max_length=500)

    @field_validator("reason")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class JoinerIn(EmployeeCreate, _Reason):
    start_date: date
    # Extra (non-birthright) access; each one needs an approved access request.
    additional_group_ids: list[int] = Field(default_factory=list, max_length=10)


class MoverIn(_Reason):
    employee_id: int
    department_id: int
    job_title: str | None = Field(default=None, min_length=1, max_length=150)
    manager_id: int | None = None


class LeaverIn(_Reason):
    employee_id: int
    termination_date: date


class CancelIn(_Reason):
    pass


class ConnectorIn(BaseModel):
    status: Literal["online", "offline"]


class WorkflowSummary(BaseModel):
    id: int
    workflow_type: str
    status: str
    employee_id: int
    employee_name: str
    employee_number: str
    initiated_by_name: str | None
    reason: str | None
    created_at: datetime
    updated_at: datetime | None
    completed_at: datetime | None
    steps_total: int
    steps_done: int
    failed_steps: int


class StepOut(BaseModel):
    id: int
    step_order: int
    step_name: str
    step_type: str
    status: str
    attempts: int
    error_message: str | None
    group_id: int | None
    access_request_id: int | None
    result: dict | None
    can_retry: bool
    started_at: datetime | None
    completed_at: datetime | None


class WorkflowDetail(WorkflowSummary):
    params: dict
    report: dict
    steps: list[StepOut]


class GroupRef(BaseModel):
    group_id: int
    group_name: str
    application: str
    risk_level: str


class AccessDifference(BaseModel):
    retain: list[GroupRef]
    remove: list[GroupRef]
    request: list[GroupRef]
    review: list[GroupRef]
    target_roles: list[str]
