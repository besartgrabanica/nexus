import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AccessEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    event_type: str
    actor_user_id: uuid.UUID | None
    actor_label: str
    summary: str
    details: dict | None
    created_at: datetime
