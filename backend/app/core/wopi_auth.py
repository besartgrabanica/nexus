import hashlib
import uuid
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import WopiAccessToken


def hash_wopi_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def get_wopi_token(
    file_id: uuid.UUID, access_token: str = Query(...), db: Session = Depends(get_db)
) -> WopiAccessToken:
    """Validates the access_token query param Collabora sends on every WOPI
    call. Deliberately NOT built on Principal/get_principal — WOPI requests
    are server-to-server from Collabora, not browser calls carrying a user's
    JWT or a service API key."""
    unauthorized = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired WOPI access token")
    if not access_token:
        raise unauthorized

    token = db.query(WopiAccessToken).filter(WopiAccessToken.token_hash == hash_wopi_token(access_token)).first()
    if token is None:
        raise unauthorized
    if token.expires_at < datetime.now(timezone.utc):
        raise unauthorized
    if token.document_id != file_id:
        # A token minted for document A must never be usable against document
        # B's WOPI URL, even if somehow replayed there — this is the critical
        # check that keeps a leaked/misdirected token single-document-scoped.
        raise unauthorized
    return token
