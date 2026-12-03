import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_principal
from app.core.checkout import get_active_checkout, new_lock_token
from app.core.permissions import check_document_access, has_document_access
from app.database import get_db
from app.models import Document, DocumentCheckout, GrantRole
from app.routers.documents import _get_document_or_404
from app.schemas.checkout import CheckoutStatusOut
from app.services.audit import record_event

router = APIRouter(prefix="/api/documents", tags=["checkout"])


def _status_out(checkout: DocumentCheckout | None, principal: Principal) -> CheckoutStatusOut:
    if checkout is None:
        return CheckoutStatusOut(checked_out=False)
    return CheckoutStatusOut(
        checked_out=True,
        checked_out_by=checkout.checked_out_by,
        checked_out_by_email=checkout.checked_out_by_user.email if checkout.checked_out_by_user else None,
        checked_out_at=checkout.checked_out_at,
        source=checkout.source,
        is_mine=bool(principal.user and checkout.checked_out_by == principal.user.id),
    )


@router.get("/{document_id}/checkout-status", response_model=CheckoutStatusOut)
def checkout_status(document_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    document = _get_document_or_404(db, document_id)
    check_document_access(db, principal, GrantRole.reader, document)
    return _status_out(get_active_checkout(db, document_id), principal)


@router.post("/{document_id}/checkout", response_model=CheckoutStatusOut)
def checkout_document(
    document_id: uuid.UUID, request: Request, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    document = _get_document_or_404(db, document_id)
    check_document_access(db, principal, GrantRole.editor, document)
    if principal.user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Checkout requires a human user")

    existing = get_active_checkout(db, document_id)
    if existing is not None:
        if existing.checked_out_by == principal.user.id:
            return _status_out(existing, principal)
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Document is already checked out")

    checkout = DocumentCheckout(
        document_id=document_id, checked_out_by=principal.user.id, lock_token=new_lock_token(), source="manual"
    )
    db.add(checkout)
    db.commit()
    record_event(db, document=document, event_type="checked_out", principal=principal, request=request)
    return _status_out(checkout, principal)


@router.post("/{document_id}/checkin", response_model=CheckoutStatusOut)
def checkin_document(
    document_id: uuid.UUID, request: Request, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    document = _get_document_or_404(db, document_id)
    check_document_access(db, principal, GrantRole.editor, document)

    checkout = get_active_checkout(db, document_id)
    if checkout is None:
        return _status_out(None, principal)

    is_owner = principal.user and checkout.checked_out_by == principal.user.id
    is_admin = has_document_access(db, principal, GrantRole.manager, document)
    if not is_owner and not is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the checkout owner or a scope admin can check in")

    checkout.released_at = datetime.now(timezone.utc)
    db.commit()
    record_event(db, document=document, event_type="checked_in", principal=principal, request=request)
    return _status_out(None, principal)
