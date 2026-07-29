import secrets
import uuid

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal
from app.models import Document, DocumentCheckout


def get_active_checkout(db: Session, document_id: uuid.UUID) -> DocumentCheckout | None:
    return (
        db.query(DocumentCheckout)
        .filter(DocumentCheckout.document_id == document_id, DocumentCheckout.released_at.is_(None))
        .first()
    )


def assert_not_locked_by_other(db: Session, document: Document, principal: Principal) -> None:
    """Enforced on version-writing endpoints (manual upload, WOPI PutFile).
    Service-key writes intentionally bypass this — the three consumer apps
    (complAI/ProcessStream/ai_workforce_scheduler) have no concept of checkout
    and enforcing it against them would break existing integrations."""
    if principal.is_service:
        return
    checkout = get_active_checkout(db, document.id)
    if checkout is None:
        return
    # A manual checkout blocks everyone except its own owner (the classic
    # "you checked it out, you can keep editing it manually" flow). A
    # Collabora-sourced lock blocks EVERYONE, including the checkout's own
    # owner — the document is live-open in an editing session, so a manual
    # sideload from any tab/channel during that window is exactly the
    # conflict checkout exists to prevent, not a safe self-edit.
    if checkout.source != "collabora" and principal.user and checkout.checked_out_by == principal.user.id:
        return
    raise HTTPException(
        status_code=status.HTTP_423_LOCKED,
        detail="Document is checked out by another user",
    )


def new_lock_token() -> str:
    # Server-to-server correlation token only (Nexus <-> Collabora over the
    # docker network for WOPI locking) — never exposed to a browser, so unlike
    # ApiKey/share-link tokens this doesn't need to be hashed at rest.
    return secrets.token_urlsafe(32)
