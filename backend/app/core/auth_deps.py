import hashlib
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import decode_token
from app.database import get_db
from app.models import ApiKey, User

bearer_scheme = HTTPBearer(auto_error=False)


def hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


@dataclass
class Principal:
    user: User | None = None
    api_key: ApiKey | None = None

    @property
    def is_service(self) -> bool:
        return self.api_key is not None

    @property
    def is_administrator(self) -> bool:
        return bool(self.user and self.user.is_administrator)

    @property
    def is_auditor(self) -> bool:
        return bool(self.user and self.user.is_auditor)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    if credentials is None:
        raise unauthorized

    payload = decode_token(credentials.credentials)
    if not payload or payload.get("type") != "access":
        raise unauthorized

    try:
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError):
        raise unauthorized

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise unauthorized
    return user


def get_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Principal:
    """Resolves the caller as either a JWT-authenticated human user or a
    service API key. The same Authorization header is tried against both —
    whichever validates wins."""
    unauthorized = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    if credentials is None:
        raise unauthorized

    token = credentials.credentials

    payload = decode_token(token)
    if payload and payload.get("type") == "access":
        try:
            user_id = uuid.UUID(payload["sub"])
        except (KeyError, ValueError):
            raise unauthorized
        user = db.get(User, user_id)
        if not user or not user.is_active:
            raise unauthorized
        return Principal(user=user)

    digest = hash_api_key(token)
    api_key = db.query(ApiKey).filter(ApiKey.hashed_key == digest, ApiKey.is_active.is_(True)).first()
    if api_key:
        api_key.last_used_at = datetime.now(timezone.utc)
        db.commit()
        return Principal(api_key=api_key)

    raise unauthorized


def require_service_key_scope(principal: Principal = Depends(get_principal)) -> Principal:
    """Service keys are only ever permitted on document endpoints — this
    dependency is a no-op pass-through used purely to document that intent
    at the router layer; the actual restriction is enforced by routers that
    never wire service-key auth into org/user/grant endpoints at all."""
    return principal


def get_root_admin(credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)) -> None:
    """Guards /admin/api-keys. Only the env-var root key works here — not
    even an Administrator's JWT is sufficient, by design."""
    if credentials is None or credentials.credentials != settings.NEXUS_ROOT_ADMIN_KEY:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid root admin key")


def require_administrator(current_user: User = Depends(get_current_user)) -> User:
    if not current_user.is_administrator:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrators only")
    return current_user


def require_administrator_or_auditor(current_user: User = Depends(get_current_user)) -> User:
    if not (current_user.is_administrator or current_user.is_auditor):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrators and Auditors only")
    return current_user
