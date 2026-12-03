import logging
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from jose import JWTError, jwt
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.core.rate_limit import limiter
from app.core.security import create_access_token, create_refresh_token, hash_password
from app.database import get_db
from app.models import User
from app.services import oidc
from app.services.oidc import OidcError

logger = logging.getLogger("nexus.sso")

router = APIRouter(prefix="/api/auth/sso", tags=["auth"])

# Carries state + nonce + PKCE verifier across the round trip to the
# identity provider. Signed (so it can't be forged or altered), HttpOnly,
# scoped to these endpoints, and short-lived — no server-side session store.
_STATE_COOKIE = "nexus_sso_state"
_STATE_COOKIE_PATH = "/api/auth/sso"
_STATE_TTL_MINUTES = 10


class SsoConfigOut(BaseModel):
    enabled: bool
    provider_name: str
    password_login_enabled: bool


def _frontend(path: str) -> str:
    return f"{settings.FRONTEND_URL.rstrip('/')}{path}"


def _error_redirect(code: str) -> RedirectResponse:
    response = RedirectResponse(_frontend(f"/login?{urlencode({'sso_error': code})}"), status_code=302)
    response.delete_cookie(_STATE_COOKIE, path=_STATE_COOKIE_PATH)
    return response


def _secure_cookies() -> bool:
    return settings.FRONTEND_URL.lower().startswith("https://")


@router.get("/config", response_model=SsoConfigOut)
def sso_config():
    """Unauthenticated — the login page needs it to decide what to show."""
    return SsoConfigOut(
        enabled=settings.oidc_enabled,
        provider_name=settings.OIDC_PROVIDER_NAME,
        # Without SSO there is no other way in, so the password form can't be hidden.
        password_login_enabled=settings.PASSWORD_LOGIN_ENABLED or not settings.oidc_enabled,
    )


@router.get("/login")
@limiter.limit("20/minute")
def sso_login(request: Request):
    """Starts sign-in: redirects the browser to the identity provider."""
    if not settings.oidc_enabled:
        return _error_redirect("not_configured")

    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    code_verifier, code_challenge = oidc.new_pkce_pair()
    try:
        target = oidc.authorization_url(state=state, nonce=nonce, code_challenge=code_challenge)
    except OidcError as exc:
        logger.error("SSO sign-in could not start: %s", exc)
        return _error_redirect(exc.code)

    cookie = jwt.encode(
        {
            "type": "sso_state",
            "state": state,
            "nonce": nonce,
            "code_verifier": code_verifier,
            "exp": datetime.now(timezone.utc) + timedelta(minutes=_STATE_TTL_MINUTES),
        },
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )
    response = RedirectResponse(target, status_code=302)
    response.set_cookie(
        _STATE_COOKIE,
        cookie,
        max_age=_STATE_TTL_MINUTES * 60,
        path=_STATE_COOKIE_PATH,
        httponly=True,
        secure=_secure_cookies(),
        # Lax (not Strict): the provider's redirect back is a cross-site
        # top-level navigation, which Strict would strip the cookie from.
        samesite="lax",
    )
    return response


def _resolve_user(db: Session, claims: dict) -> User:
    """Maps verified ID-token claims to a Nexus account."""
    subject = str(claims["sub"])
    email = oidc.email_from_claims(claims)

    allowed_domains = settings.oidc_allowed_email_domains
    if allowed_domains and email.rsplit("@", 1)[-1] not in allowed_domains:
        raise OidcError("domain_not_allowed", f"{email} is outside the allowed sign-in domains")

    user = db.query(User).filter(User.oidc_subject == subject).first()
    if user is None:
        user = db.query(User).filter(func.lower(User.email) == email).first()
        if user is not None:
            if user.oidc_subject is not None:
                # This mailbox is already bound to a different identity at
                # the provider — never silently re-bind an account.
                raise OidcError("identity_conflict", f"{email} is already linked to another SSO identity")
            user.oidc_subject = subject
        elif settings.OIDC_AUTO_PROVISION:
            name = claims.get("name")
            user = User(
                email=email,
                full_name=name.strip() if isinstance(name, str) and name.strip() else email.split("@", 1)[0],
                # An unguessable password nobody knows: the account is
                # SSO-only until its owner sets one via "Forgot password".
                hashed_password=hash_password(secrets.token_urlsafe(48)),
                oidc_subject=subject,
                # Explicit: column defaults are only applied at flush, and
                # is_active is read just below, before anything is flushed.
                is_active=True,
                platform_role="member",
            )
            db.add(user)
        else:
            raise OidcError("no_account", f"No Nexus account exists for {email}")

    if not user.is_active:
        raise OidcError("account_deactivated", f"Account {user.email} is deactivated")

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise OidcError("identity_conflict", f"Could not link {email}: {exc.orig}") from exc
    db.refresh(user)
    return user


@router.get("/callback")
@limiter.limit("20/minute")
def sso_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
):
    """The identity provider redirects here. On success the browser is sent
    to the frontend with the Nexus tokens in the URL *fragment* — fragments
    are never sent to a server, so they stay out of access logs and Referer."""
    if not settings.oidc_enabled:
        return _error_redirect("not_configured")
    if error:
        logger.info("Identity provider returned an error to the SSO callback: %s", error)
        return _error_redirect("access_denied" if error == "access_denied" else "provider_error")

    try:
        pending = jwt.decode(request.cookies.get(_STATE_COOKIE, ""), settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        return _error_redirect("session_expired")
    if pending.get("type") != "sso_state" or not code or not state:
        return _error_redirect("session_expired")
    if not secrets.compare_digest(str(pending.get("state", "")), state):
        return _error_redirect("state_mismatch")

    try:
        tokens = oidc.exchange_code(code=code, code_verifier=pending["code_verifier"])
        claims = oidc.verify_id_token(tokens["id_token"], nonce=pending["nonce"], access_token=tokens.get("access_token"))
        user = _resolve_user(db, claims)
    except OidcError as exc:
        logger.warning("SSO sign-in rejected (%s): %s", exc.code, exc)
        return _error_redirect(exc.code)

    fragment = urlencode(
        {"access_token": create_access_token(user.id), "refresh_token": create_refresh_token(user.id)}
    )
    response = RedirectResponse(_frontend(f"/sso/callback#{fragment}"), status_code=302)
    response.delete_cookie(_STATE_COOKIE, path=_STATE_COOKIE_PATH)
    # Belt and braces: the tokens are in the Location header of this response.
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response
