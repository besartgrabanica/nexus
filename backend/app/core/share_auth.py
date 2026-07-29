import hashlib
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Document, PlatformSetting, ShareLink

DEFAULT_SHARE_LINK_DEFAULT_EXPIRY_DAYS = 7
DEFAULT_SHARE_LINK_MAX_EXPIRY_DAYS = 90


def hash_share_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _platform_int(db: Session, key: str, default: int) -> int:
    setting = db.query(PlatformSetting).filter(PlatformSetting.key == key).first()
    if setting and isinstance(setting.value_json, (int, float)):
        return int(setting.value_json)
    return default


def share_link_default_expiry_days(db: Session) -> int:
    return _platform_int(db, "share_link_default_expiry_days", DEFAULT_SHARE_LINK_DEFAULT_EXPIRY_DAYS)


def share_link_max_expiry_days(db: Session) -> int:
    return _platform_int(db, "share_link_max_expiry_days", DEFAULT_SHARE_LINK_MAX_EXPIRY_DAYS)


def get_share_link(token: str, db: Session = Depends(get_db)) -> ShareLink:
    """Standalone dependency deliberately NOT built on Principal/get_principal
    — a share link grants access without a Nexus account, by design. Every
    validity check (hash, expiry, revocation, max-views, soft-deleted
    document) is re-checked on every call; nothing here is cached."""
    not_found = HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This link is invalid, expired, or has been revoked")

    link = db.query(ShareLink).filter(ShareLink.token_hash == hash_share_token(token)).first()
    if link is None:
        raise not_found
    if link.revoked_at is not None:
        raise not_found
    if link.expires_at < datetime.now(timezone.utc):
        raise not_found
    if link.max_views is not None and link.view_count >= link.max_views:
        raise not_found

    document = db.get(Document, link.document_id)
    if document is None or document.deleted_at is not None:
        raise not_found

    return link
