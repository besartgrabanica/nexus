import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, model_validator

from app.models.grant import GrantRole


class DocumentShareCreate(BaseModel):
    user_id: uuid.UUID | None = None
    team_id: uuid.UUID | None = None
    role: GrantRole
    can_download: bool = True

    @model_validator(mode="after")
    def _exactly_one_principal(self):
        count = sum(1 for v in (self.user_id, self.team_id) if v is not None)
        if count != 1:
            raise ValueError("Exactly one of user_id/team_id must be set")
        return self


class DocumentShareOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    document_id: uuid.UUID
    user_id: uuid.UUID | None
    team_id: uuid.UUID | None
    role: GrantRole
    can_download: bool = True
    created_by: uuid.UUID
    created_at: datetime
