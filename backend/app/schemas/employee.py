from pydantic import BaseModel, ConfigDict, Field, field_validator

_EMAIL_PATTERN = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+$"
_STATUSES = {"active", "on_leave", "terminated", "inactive", "disabled"}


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
    """Partial update. Account state and identifiers are intentionally not editable here."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    job_title: str | None = Field(default=None, min_length=1, max_length=150)
    department_id: int | None = None
    manager_id: int | None = None
    employment_status: str | None = None

    @field_validator("employment_status")
    @classmethod
    def _status(cls, v: str | None) -> str | None:
        if v is not None and v not in _STATUSES:
            raise ValueError(f"must be one of {sorted(_STATUSES)}")
        return v
