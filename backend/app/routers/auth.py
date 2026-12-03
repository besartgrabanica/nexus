import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.config import settings
from app.core.auth_deps import get_current_user
from app.core.rate_limit import limiter
from app.core.security import create_access_token, create_refresh_token, decode_token, hash_password, verify_password
from app.database import get_db
from app.models import Grant, PasswordResetToken, User
from app.schemas.auth import ForgotPasswordRequest, RefreshRequest, ResetPasswordRequest, TokenResponse
from app.schemas.user import UserMe
from app.services.notifications import send_password_reset_email
from datetime import datetime, timezone

router = APIRouter(prefix="/api/auth", tags=["auth"])


# Password-guessing surface — same per-IP throttling approach as the
# unauthenticated /api/share/* endpoints (see public_share.py), just a
# tighter limit since this one grants real account access on success.
@router.post("/token", response_model=TokenResponse)
@limiter.limit("20/minute")
def login(request: Request, form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    # OAuth2PasswordRequestForm's "username" field is the raw identifier the
    # user typed — accept either their email or their (optional) username.
    identifier = form_data.username
    user = db.query(User).filter(or_(User.email == identifier, User.username == identifier)).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email/username or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account is deactivated")
    # SSO-enforced deployments: a correct password is still refused for
    # everyone except Superadmins, who keep it as a break-glass way in when
    # the identity provider is down. Checked only after the password has
    # verified, so this response can't be used to probe which accounts exist.
    if settings.oidc_enabled and not settings.PASSWORD_LOGIN_ENABLED and not user.is_administrator:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Password sign-in is disabled. Use single sign-on.",
        )

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)):
    unauthorized = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")
    data = decode_token(payload.refresh_token)
    if not data or data.get("type") != "refresh":
        raise unauthorized
    try:
        user_id = uuid.UUID(data["sub"])
    except (KeyError, ValueError):
        raise unauthorized

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise unauthorized

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


@router.get("/me", response_model=UserMe)
def me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    grants = db.query(Grant).filter(Grant.user_id == current_user.id).all()
    return UserMe.model_validate({**current_user.__dict__, "grants": grants})


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).first()
    if user:
        reset_token = PasswordResetToken(user_id=user.id)
        db.add(reset_token)
        db.commit()
        db.refresh(reset_token)
        send_password_reset_email(user.email, reset_token.token)
    # Always 200 regardless of whether the email exists — avoid enumeration.
    return {"detail": "If that email exists, a reset link has been sent."}


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    reset_token = db.query(PasswordResetToken).filter(PasswordResetToken.token == payload.token).first()
    if not reset_token or reset_token.used_at is not None:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Reset token is invalid or already used")
    if reset_token.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Reset token has expired")

    user = db.get(User, reset_token.user_id)
    user.hashed_password = hash_password(payload.new_password)
    reset_token.used_at = datetime.now(timezone.utc)
    db.commit()
    return {"detail": "Password has been reset."}
