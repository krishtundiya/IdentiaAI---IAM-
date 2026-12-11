from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, get_current_user
from app.core.database import get_db
from app.core.rate_limit import check_rate_limit
from app.models import AppUser
from app.schemas.auth import LoginRequest, PasswordChangeIn, TokenResponse, UserOut
from app.services import account_service, auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    try:
        user, token, expires = auth_service.authenticate(db, body.email, body.password)
    except auth_service.TooManyAttemptsError:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "Too many failed attempts. Try again later."
        ) from None
    except auth_service.AuthenticationError:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    return TokenResponse(access_token=token, expires_at=expires, user=UserOut.model_validate(user))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)) -> None:
    auth_service.revoke_token(db, ctx.user, ctx.token_payload)


@router.get("/me", response_model=UserOut)
def me(user: AppUser = Depends(get_current_user)) -> AppUser:
    return user


@router.post("/change-password", response_model=TokenResponse)
def change_password(body: PasswordChangeIn, ctx: AuthContext = Depends(get_auth_context),
                    db: Session = Depends(get_db)) -> TokenResponse:
    """Change your own password. Other sessions end; this one gets a fresh token."""
    check_rate_limit(f"password-change:{ctx.user.id}", 5,
                     message="Too many password change attempts. Wait a minute and try again.")
    token, expires = account_service.change_own_password(
        db, ctx.user, body.current_password, body.new_password)
    return TokenResponse(access_token=token, expires_at=expires,
                         user=UserOut.model_validate(ctx.user))

