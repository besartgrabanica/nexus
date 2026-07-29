import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AuditEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    document_id: uuid.UUID
    version_id: uuid.UUID | None
    event_type: str
    actor_kind: str
    actor_user_id: uuid.UUID | None
    actor_label: str | None
    ip_address: str | None
    created_at: datetime
