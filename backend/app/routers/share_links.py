import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_principal
from app.core.permissions import check_document_access
from app.core.security import hash_password
from app.core.share_auth import hash_share_token, share_link_default_expiry_days, share_link_max_expiry_days
from app.database import get_db
from app.models import GrantRole, ShareLink
from app.routers.documents import _get_document_or_404
from app.schemas.share_link import ShareLinkCreate, ShareLinkCreated, ShareLinkOut

router = APIRouter(prefix="/api/documents", tags=["share-links"])


def _out(link: ShareLink, *, token: str | None = None) -> ShareLinkOut | ShareLinkCreated:
    base = dict(
        id=link.id,
        document_id=link.document_id,
        permissions=link.permissions,
        expires_at=link.expires_at,
        max_views=link.max_views,
        view_count=link.view_count,
        revoked_at=link.revoked_at,
        has_password=link.password_hash is not None,
        created_at=link.created_at,
    )
    if token is not None:
        return ShareLinkCreated(**base, token=token)
    return ShareLinkOut(**base)


@router.post("/{document_id}/share-links", response_model=ShareLinkCreated)
def create_share_link(
    document_id: uuid.UUID, payload: ShareLinkCreate, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    document = _get_document_or_404(db, document_id)
    check_document_access(db, principal, GrantRole.editor, document)  # sharing externally needs more than viewer
    if principal.user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Share links require a human user")

    default_days = share_link_default_expiry_days(db)
    max_days = share_link_max_expiry_days(db)
    requested_days = payload.expires_in_days if payload.expires_in_days is not None else default_days
    if requested_days <= 0 or requested_days > max_days:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"expires_in_days must be between 1 and {max_days}")

    raw_token = secrets.token_urlsafe(32)
    link = ShareLink(
        document_id=document_id,
        created_by=principal.user.id,
        token_hash=hash_share_token(raw_token),
        version_id=document.current_version_id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=requested_days),
        max_views=payload.max_views,
        password_hash=hash_password(payload.password) if payload.password else None,
    )
    db.add(link)
    db.commit()
    db.refresh(link)
    return _out(link, token=raw_token)


@router.get("/{document_id}/share-links", response_model=list[ShareLinkOut])
def list_share_links(document_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    document = _get_document_or_404(db, document_id)
    check_document_access(db, principal, GrantRole.editor, document)
    links = db.query(ShareLink).filter(ShareLink.document_id == document_id).order_by(ShareLink.created_at.desc()).all()
    return [_out(link) for link in links]


@router.delete("/{document_id}/share-links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_share_link(
    document_id: uuid.UUID, link_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    document = _get_document_or_404(db, document_id)
    check_document_access(db, principal, GrantRole.editor, document)
    link = db.get(ShareLink, link_id)
    if link is None or link.document_id != document_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Share link not found")
    link.revoked_at = datetime.now(timezone.utc)
    db.commit()
