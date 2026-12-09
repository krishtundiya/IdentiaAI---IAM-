from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.employee import EmployeeCreate


class DirectoryUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_number: str
    name: str
    email: str
    job_title: str
    department_id: int
    employment_status: str
    ad_username: str
    ad_account_enabled: bool
    ad_account_locked: bool
    ad_must_change_password: bool
    ad_password_last_set: datetime | None
    ad_last_logon_at: datetime | None
    ou_id: int | None


class DirectoryUserDetail(DirectoryUserOut):
    ou_distinguished_name: str | None
    department_name: str
    privileged_group_count: int


class DirectoryUserCreate(EmployeeCreate):
    ou_id: int


class DirectoryUserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_title: str | None = Field(default=None, min_length=1, max_length=150)
    ou_id: int | None = None


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class EnableIn(ReasonIn):
    override: bool = False  # break-glass: enable although the identity is not active


class ResetPasswordOut(BaseModel):
    message: str
    must_change_password: bool
    password_last_set: datetime


class GroupAddIn(ReasonIn):
    group_id: int
    access_request_id: int | None = None


class OUOut(BaseModel):
    id: int
    name: str
    distinguished_name: str
    parent_id: int | None
    description: str | None
    user_count: int


class DirectoryGroupOut(BaseModel):
    id: int
    name: str
    application_id: int
    application_name: str
    risk_level: str
    privileged: bool
    member_count: int


class GroupMemberOut(BaseModel):
    employee_id: int
    name: str
    ad_username: str
    ad_account_enabled: bool
    employment_status: str
    assigned_at: datetime


class MembershipHistoryOut(BaseModel):
    id: int
    action: str
    actor_user_id: int | None
    created_at: datetime
    details: dict


class InactiveAccountOut(DirectoryUserOut):
    days_since_logon: int | None  # null = never logged on


class NLSearchIn(BaseModel):
    query: str = Field(min_length=3, max_length=200)
