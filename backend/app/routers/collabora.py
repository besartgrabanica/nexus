import secrets
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.config import settings
from app.core.auth_deps import Principal, get_principal
from app.core.permissions import check_document_access, document_access
from app.core.wopi_auth import hash_wopi_token
from app.database import get_db
from app.models import GrantRole, WopiAccessToken
from app.routers.documents import _get_document_or_404
from app.schemas.collabora import CollaboraSessionOut

router = APIRouter(prefix="/api/documents", tags=["collabora"])


@router.post("/{document_id}/collabora/session", response_model=CollaboraSessionOut)
def create_collabora_session(
    document_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    document = _get_document_or_404(db, document_id)
    check_document_access(db, principal, GrantRole.editor, document)
    if principal.user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Collabora editing requires a human user")

    raw_token = secrets.token_urlsafe(32)
    db.add(
        WopiAccessToken(
            token_hash=hash_wopi_token(raw_token),
            document_id=document_id,
            user_id=principal.user.id,
            can_write=True,
            can_export=document_access(db, principal, document).can_download,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=settings.WOPI_TOKEN_TTL_MINUTES),
        )
    )
    db.commit()

    wopi_src = f"{settings.FRONTEND_URL}/wopi/files/{document_id}"
    iframe_src = f"{settings.FRONTEND_URL}/browser/dist/cool.html?WOPISrc={quote(wopi_src, safe='')}&access_token={raw_token}"
    return CollaboraSessionOut(iframe_src=iframe_src)
