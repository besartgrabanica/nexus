import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_principal
from app.core.permissions import check_document_access
from app.database import get_db
from app.models import DocumentShare, GrantRole, Team, User
from app.routers.documents import _get_document_or_404
from app.schemas.document_share import DocumentShareCreate, DocumentShareOut

router = APIRouter(prefix="/api/documents", tags=["document-shares"])


@router.post("/{document_id}/shares", response_model=DocumentShareOut)
def create_document_share(
    document_id: uuid.UUID, payload: DocumentShareCreate, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    document = _get_document_or_404(db, document_id)
    check_document_access(db, principal, GrantRole.manager, document)
    if principal.user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Document shares require a human user")

    if payload.user_id is not None and not db.get(User, payload.user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if payload.team_id is not None and not db.get(Team, payload.team_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found")

    share = DocumentShare(
        document_id=document_id, user_id=payload.user_id, team_id=payload.team_id, role=payload.role, can_download=payload.can_download,
        created_by=principal.user.id,
    )
    db.add(share)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This document is already shared with that user/team")
    db.refresh(share)
    return share


@router.get("/{document_id}/shares", response_model=list[DocumentShareOut])
def list_document_shares(document_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    document = _get_document_or_404(db, document_id)
    # Anyone who can see the document can see who else it's shared with —
    # managing (create/revoke) requires admin, but listing only viewer.
    check_document_access(db, principal, GrantRole.reader, document)
    return (
        db.query(DocumentShare)
        .filter(DocumentShare.document_id == document_id)
        .order_by(DocumentShare.created_at.desc())
        .all()
    )


@router.delete("/{document_id}/shares/{share_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_document_share(
    document_id: uuid.UUID, share_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    document = _get_document_or_404(db, document_id)
    check_document_access(db, principal, GrantRole.manager, document)
    share = db.get(DocumentShare, share_id)
    if share is None or share.document_id != document_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document share not found")
    db.delete(share)
    db.commit()
