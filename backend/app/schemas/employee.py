from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

_EMAIL_PATTERN = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+$"
EMPLOYMENT_STATUSES = ("active", "on_leave", "inactive", "terminated")


class EmployeeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_number: str
    name: str
    email: str
    job_title: str
    department_id: int
    manager_id: int | None
    employment_status: str
    ad_username: str
    ad_account_locked: bool
    ad_account_enabled: bool


class EmployeeCreate(BaseModel):
    employee_number: str = Field(min_length=3, max_length=50)
    name: str = Field(min_length=1, max_length=255)
    email: str = Field(pattern=_EMAIL_PATTERN, max_length=255)
    job_title: str = Field(min_length=1, max_length=150)
    department_id: int
    manager_id: int | None = None
    ad_username: str = Field(min_length=2, max_length=100, pattern=r"^[A-Za-z0-9._-]+$")

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("name", "job_title", "employee_number")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v


class EmployeeUpdate(BaseModel):
    """Partial update of profile attributes.

    Identifiers and lifecycle state are intentionally not editable here: status changes
    go through the explicit, audited activate/deactivate actions.
    """

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    job_title: str | None = Field(default=None, min_length=1, max_length=150)
    department_id: int | None = None
    manager_id: int | None = None

    @field_validator("name", "job_title")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v


class StatusChange(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class EmployeeDetail(EmployeeOut):
    department_name: str
    manager_name: str | None
    direct_report_count: int
    created_at: datetime


class GroupMembershipOut(BaseModel):
    membership_id: int
    group_id: int
    group_name: str
    application_id: int
    application_name: str
    risk_level: str
    status: str
    assigned_at: datetime


class RequestSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    group_id: int
    group_name: str
    application_name: str
    request_type: str
    justification: str
    status: str
    current_stage: str | None
    created_at: datetime


class TicketSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_number: str
    category: str
    priority: str
    status: str
    created_at: datetime


class HistoryEntry(BaseModel):
    id: int
    action: str
    actor_user_id: int | None
    actor_name: str | None = None
    created_at: datetime
    details: dict


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
