"""Login account administration: password change and reset, enable/disable, role change.

Everything here is a deterministic, backend-enforced rule. Each change is audited without
recording any password. A password change or reset ends the account's other sessions
(see `credentials_changed_at`).
"""

import secrets
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import Role
from app.core.security import (
    create_access_token,
    credentials_version,
    hash_password,
    verify_password,
)
from app.models import AppUser
from app.services.audit_service import record_audit

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128


def _now_ms() -> datetime:
    # Millisecond precision, matching the `cv` claim carried in tokens.
    now = datetime.now(UTC)
    return now.replace(microsecond=now.microsecond // 1000 * 1000)


def password_problem(password: str, email: str) -> str | None:
    """Return why a new password is not acceptable, or None."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Use at least {MIN_PASSWORD_LENGTH} characters."
    if len(password) > MAX_PASSWORD_LENGTH:
        return f"Use at most {MAX_PASSWORD_LENGTH} characters."
    if password.strip() != password or not password.strip():
        return "Do not start or end the password with spaces."
    if email.split("@")[0].lower() in password.lower():
        return "Do not include your email name in the password."
    return None


def change_own_password(db: Session, user: AppUser, current: str, new: str) -> tuple[str, datetime]:
    """Change the signed-in user's password; return a fresh token for this session."""
    if not verify_password(current, user.password_hash):
        record_audit(db, actor_user_id=user.id, action="password_change", result="failure",
                     target_type="app_user", target_id=user.id,
                     details={"reason": "current password incorrect"})
        db.commit()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect.")
    if new == current:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Choose a password different from the current one.")
    problem = password_problem(new, user.email)
    if problem:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, problem)
    user.password_hash = hash_password(new)
    user.credentials_changed_at = _now_ms()
    record_audit(db, actor_user_id=user.id, action="password_change", target_type="app_user",
                 target_id=user.id)
    db.commit()
    token, _jti, expires = create_access_token(
        user.id, credentials_version(user.credentials_changed_at))
    return token, expires


def _get_other_account(db: Session, actor: AppUser, user_id: int) -> AppUser:
    target = db.get(AppUser, user_id)
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Account not found.")
    if target.id == actor.id:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "You cannot change your own account here. "
                            "Use Change password in the account menu.")
    return target


def _active_admins(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(AppUser).where(
        AppUser.role == Role.SYSTEM_ADMIN.value, AppUser.is_active.is_(True))) or 0


def update_account(db: Session, actor: AppUser, user_id: int, *, is_active: bool | None,
                   role: str | None, reason: str) -> AppUser:
    target = _get_other_account(db, actor, user_id)
    before = {"is_active": target.is_active, "role": target.role}
    if role is not None:
        try:
            Role(role)
        except ValueError:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown role.") from None
        if target.employee_id is None and role in (Role.MANAGER.value, Role.EMPLOYEE.value):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "Manager and Employee accounts must be linked to an identity.")
    removes_admin = target.role == Role.SYSTEM_ADMIN.value and target.is_active and (
        (role is not None and role != Role.SYSTEM_ADMIN.value) or is_active is False)
    if removes_admin and _active_admins(db) <= 1:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "At least one active System Administrator must remain.")
    if is_active is not None:
        target.is_active = is_active
    if role is not None:
        target.role = role
    after = {"is_active": target.is_active, "role": target.role}
    if after == before:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Nothing to change.")
    record_audit(db, actor_user_id=actor.id, action="account_update", target_type="app_user",
                 target_id=target.id, before=before, after=after,
                 details={"reason": reason})
    db.commit()
    db.refresh(target)
    return target


def reset_password(db: Session, actor: AppUser, user_id: int, reason: str) -> str:
    """Set a random temporary password and end the account's sessions. Returned once."""
    target = _get_other_account(db, actor, user_id)
    temporary = secrets.token_urlsafe(12)  # 16 URL-safe characters
    target.password_hash = hash_password(temporary)
    target.credentials_changed_at = _now_ms()
    record_audit(db, actor_user_id=actor.id, action="password_reset", target_type="app_user",
                 target_id=target.id, details={"reason": reason})
    db.commit()
    return temporary
