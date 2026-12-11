import time
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    TokenError,
    burn_password_check,
    create_access_token,
    credentials_version,
    decode_access_token,
    verify_password,
)
from app.models import AppUser, Employee, RevokedToken
from app.services.audit_service import record_audit

# In-memory failed-login tracker keyed by email. Good enough for a single-process
# local app; a shared store (e.g. Redis) would be needed for multiple workers.
_failures: dict[str, list[float]] = {}


class AuthenticationError(Exception):
    """Generic login failure. Deliberately does not say which check failed."""


class TooManyAttemptsError(Exception):
    pass


def reset_login_throttle() -> None:
    _failures.clear()


def _recent_failures(email: str) -> list[float]:
    window = get_settings().login_lockout_seconds
    cutoff = time.monotonic() - window
    recent = [t for t in _failures.get(email, []) if t > cutoff]
    _failures[email] = recent
    return recent


# A login linked to a workforce identity follows that identity's lifecycle: once the person
# is deactivated/terminated, or their directory account is disabled, the login stops working
# (existing tokens included), as single sign-on would behave.
BLOCKED_EMPLOYMENT = ("inactive", "terminated")


def identity_allows_login(db: Session, user: AppUser) -> bool:
    if user.employee_id is None:
        return True
    emp = db.get(Employee, user.employee_id)
    return emp is not None and emp.employment_status not in BLOCKED_EMPLOYMENT \
        and emp.ad_account_enabled


def authenticate(db: Session, email: str, password: str) -> tuple[AppUser, str, datetime]:
    settings = get_settings()
    key = email.strip().lower()

    if len(_recent_failures(key)) >= settings.login_max_failures:
        record_audit(
            db, actor_user_id=None, action="login_throttled", target_type="app_user",
            target_id=key,
        )
        db.commit()
        raise TooManyAttemptsError

    user = db.scalar(select(AppUser).where(AppUser.email == key))
    if user is None:
        burn_password_check(password)
    password_ok = user is not None and verify_password(password, user.password_hash)

    identity_ok = user is not None and identity_allows_login(db, user)
    if user is None or not password_ok or not user.is_active or not identity_ok:
        _failures.setdefault(key, []).append(time.monotonic())
        reason = (
            "unknown_user" if user is None else "bad_password" if not password_ok
            else "inactive" if not user.is_active else "identity_not_active"
        )
        record_audit(
            db,
            actor_user_id=user.id if user else None,
            action="login_failed",
            target_type="app_user",
            target_id=user.id if user else key,
            details={"reason": reason},
        )
        db.commit()
        raise AuthenticationError

    _failures.pop(key, None)
    token, _jti, expires = create_access_token(
        user.id, credentials_version(user.credentials_changed_at))
    record_audit(
        db, actor_user_id=user.id, action="login_success", target_type="app_user",
        target_id=user.id,
    )
    db.commit()
    return user, token, expires


def resolve_user_from_token(db: Session, token: str) -> tuple[AppUser, dict]:
    """Return the active user for a valid, non-revoked token or raise TokenError."""
    payload = decode_access_token(token)
    if db.scalar(select(RevokedToken.id).where(RevokedToken.jti == payload["jti"])):
        raise TokenError("Token has been revoked.")
    user = db.get(AppUser, int(payload["sub"]))
    if user is None or not user.is_active or not identity_allows_login(db, user):
        raise TokenError("User is not active.")
    if payload.get("cv", 0) != credentials_version(user.credentials_changed_at):
        # Issued before the last password change or reset: that session has ended.
        raise TokenError("Token predates a credential change.")
    return user, payload


def revoke_token(db: Session, user: AppUser, payload: dict) -> None:
    now = datetime.now(UTC)
    # Housekeeping: expired entries can no longer be replayed, so drop them.
    db.execute(delete(RevokedToken).where(RevokedToken.expires_at < now))
    db.add(
        RevokedToken(
            jti=payload["jti"], expires_at=datetime.fromtimestamp(payload["exp"], UTC)
        )
    )
    record_audit(
        db, actor_user_id=user.id, action="logout", target_type="app_user", target_id=user.id
    )
    db.commit()
