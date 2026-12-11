"""Password hashing (Argon2id) and JWT access-token helpers."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings

_hasher = PasswordHasher()
# Verified against when the login email is unknown, so response time does not reveal
# whether an account exists.
_DUMMY_HASH = _hasher.hash("not-a-real-password")


class TokenError(Exception):
    """Raised when a token is missing claims, expired, or fails verification."""


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    """Return True only for a matching Argon2 hash; never raises on bad input."""
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def burn_password_check(password: str) -> None:
    verify_password(password, None)


def credentials_version(changed_at: datetime | None) -> int:
    """Millisecond stamp of the last password change (0 if never). Carried in tokens as `cv`."""
    return 0 if changed_at is None else int(changed_at.timestamp() * 1000)


def create_access_token(user_id: int, cv: int = 0) -> tuple[str, str, datetime]:
    """Return (token, jti, expiry)."""
    settings = get_settings()
    now = datetime.now(UTC)
    expires = now + timedelta(minutes=settings.access_token_expire_minutes)
    jti = uuid.uuid4().hex
    token = jwt.encode(
        {"sub": str(user_id), "jti": jti, "iat": now, "exp": expires, "cv": cv},
        settings.secret_key,
        algorithm=settings.jwt_algorithm,
    )
    return token, jti, expires


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "sub", "jti"]},
        )
    except jwt.PyJWTError as exc:
        raise TokenError("Invalid or expired token.") from exc
    if not str(payload["sub"]).isdigit():
        raise TokenError("Invalid token subject.")
    return payload
