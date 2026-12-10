"""Shared FastAPI dependencies: current user, permission checks."""

from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import Permission, role_has_permission
from app.core.security import TokenError
from app.models import AppUser
from app.services.audit_service import record_audit
from app.services.auth_service import resolve_user_from_token

_bearer = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    user: AppUser
    token_payload: dict


def get_auth_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> AuthContext:
    unauthorised = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorised
    try:
        user, payload = resolve_user_from_token(db, credentials.credentials)
    except TokenError:
        raise unauthorised from None
    return AuthContext(user=user, token_payload=payload)


def get_current_user(ctx: AuthContext = Depends(get_auth_context)) -> AppUser:
    return ctx.user


def require_permission(*permissions: Permission):
    """Dependency factory: the user must hold at least one of the permissions."""

    def checker(request: Request, user: AppUser = Depends(get_current_user),
                db: Session = Depends(get_db)) -> AppUser:
        if not any(role_has_permission(user.role, p) for p in permissions):
            # Refused attempts are part of the audit trail (who tried what).
            record_audit(db, actor_user_id=user.id, action="access_denied",
                         target_type="endpoint", target_id=request.url.path[:80],
                         details={"method": request.method, "role": user.role,
                                  "required": [p.value for p in permissions]})
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions."
            )
        return user

    return checker
