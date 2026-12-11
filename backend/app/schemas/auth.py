from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: str
    employee_id: int | None = None
    is_active: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserOut


__all__ = ["LoginRequest", "TokenResponse", "UserOut"]


class PasswordChangeIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


class AccountUpdateIn(BaseModel):
    is_active: bool | None = None
    role: str | None = Field(default=None, max_length=50)
    reason: str = Field(min_length=3, max_length=500)


class PasswordResetIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class PasswordResetOut(BaseModel):
    temporary_password: str

