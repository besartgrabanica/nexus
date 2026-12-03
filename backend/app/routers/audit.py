import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_principal
from app.core.permissions import check_document_access
from app.database import get_db
from app.models import AuditEvent, Document, GrantRole
from app.schemas.audit import AuditEventOut

router = APIRouter(prefix="/api/documents", tags=["audit"])


@router.get("/{document_id}/audit", response_model=list[AuditEventOut])
def list_audit_events(
    document_id: uuid.UUID,
    limit: int = Query(100, le=500),
    offset: int = 0,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    document = db.get(Document, document_id)
    if not document:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    # Reading audit history requires editor+ — it's not a viewer-level action since
    # entries carry PII (ip_address/user_agent) about who viewed/downloaded the document.
    if not principal.is_auditor:
        check_document_access(db, principal, GrantRole.editor, document)

    return (
        db.query(AuditEvent)
        .filter(AuditEvent.document_id == document_id)
        .order_by(AuditEvent.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
