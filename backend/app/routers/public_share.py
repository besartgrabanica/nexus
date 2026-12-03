from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.rate_limit import limiter
from app.core.security import verify_password
from app.core.share_auth import get_share_link
from app.core.storage import display_filename
from app.database import get_db
from app.models import Document, DocumentVersion, ShareLink
from app.schemas.share_link import PublicShareMeta, VerifyPasswordIn
from app.services.audit import record_event

# Deliberately unauthenticated — no get_principal/get_current_user dependency
# anywhere in this router. A share link is a bearer credential in its own
# right, validated entirely by app.core.share_auth.get_share_link.
router = APIRouter(prefix="/api/share", tags=["public-share"])


def _resolve_version(db: Session, link: ShareLink, document: Document) -> DocumentVersion:
    version_id = link.version_id or document.current_version_id
    version = db.get(DocumentVersion, version_id) if version_id else None
    if version is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No version available for this share link")
    return version


@router.get("/{token}", response_model=PublicShareMeta)
@limiter.limit("30/minute")
def get_share_meta(token: str, request: Request, link: ShareLink = Depends(get_share_link), db: Session = Depends(get_db)):
    document = db.get(Document, link.document_id)
    version = _resolve_version(db, link, document)
    return PublicShareMeta(
        title=document.title, doc_type=document.doc_type, mime_type=version.mime_type, requires_password=link.password_hash is not None
    )


@router.post("/{token}/verify-password")
@limiter.limit("10/minute")
def verify_share_password(token: str, request: Request, payload: VerifyPasswordIn, link: ShareLink = Depends(get_share_link)):
    if link.password_hash is None:
        return {"valid": True}
    return {"valid": verify_password(payload.password, link.password_hash)}


@router.get("/{token}/content")
@limiter.limit("30/minute")
def get_share_content(
    token: str, request: Request, password: str | None = None, link: ShareLink = Depends(get_share_link), db: Session = Depends(get_db)
):
    if link.password_hash is not None:
        if not password or not verify_password(password, link.password_hash):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Password required or incorrect")

    document = db.get(Document, link.document_id)
    version = _resolve_version(db, link, document)

    link.view_count += 1
    record_event(
        db, document=document, version=version, event_type="shared_link_accessed", share_link_id=link.id,
        request=request, metadata={"share_link_id": str(link.id)},
    )
    db.commit()

    # View-only: this is the same inline-preview content endpoint documents use
    # internally — never the attachment/download path — a policy label that
    # limits casual redistribution, not DRM (a determined recipient can still
    # screenshot/save what's rendered).
    filename = display_filename(version)
    return FileResponse(path=version.file_path, media_type=version.mime_type, filename=filename, content_disposition_type="inline")
