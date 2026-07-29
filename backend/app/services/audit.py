import uuid

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal
from app.models import AuditEvent, Document, DocumentVersion


def record_event(
    db: Session,
    *,
    document: Document,
    event_type: str,
    principal: Principal | None = None,
    version: DocumentVersion | None = None,
    actor_label: str | None = None,
    metadata: dict | None = None,
    request: Request | None = None,
    share_link_id: uuid.UUID | None = None,
) -> AuditEvent:
    if share_link_id is not None:
        actor_kind = "share_link"
    elif principal is not None and principal.is_service:
        actor_kind = "service_key"
    else:
        actor_kind = "user"

    event = AuditEvent(
        document_id=document.id,
        version_id=version.id if version else None,
        event_type=event_type,
        actor_kind=actor_kind,
        actor_user_id=principal.user.id if (principal and principal.user) else None,
        actor_label=actor_label or (principal.api_key.name if (principal and principal.is_service) else None),
        share_link_id=share_link_id,
        ip_address=request.client.host if (request and request.client) else None,
        user_agent=request.headers.get("user-agent") if request else None,
        event_metadata=metadata,
    )
    db.add(event)
    db.commit()
    return event
