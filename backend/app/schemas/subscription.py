import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, model_validator


class SubscriptionCreate(BaseModel):
    document_id: uuid.UUID | None = None
    folder_id: uuid.UUID | None = None
    event_types: list[str] = []

    @model_validator(mode="after")
    def _exactly_one_target(self):
        count = sum(1 for v in (self.document_id, self.folder_id) if v is not None)
        if count != 1:
            raise ValueError("Exactly one of document_id/folder_id must be set")
        return self


class SubscriptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    user_id: uuid.UUID
    document_id: uuid.UUID | None
    folder_id: uuid.UUID | None
    event_types: list[str]
    created_at: datetime
