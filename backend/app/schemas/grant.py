import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, model_validator

from app.models.grant import GrantRole


class GrantCreate(BaseModel):
    user_id: uuid.UUID | None = None
    team_id: uuid.UUID | None = None
    role: GrantRole
    can_download: bool = True
    department_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    division_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _exactly_one_scope(self):
        count = sum(1 for v in (self.department_id, self.project_id, self.division_id) if v is not None)
        if count != 1:
            raise ValueError("Exactly one of department_id/project_id/division_id must be set")
        return self

    @model_validator(mode="after")
    def _exactly_one_principal(self):
        count = sum(1 for v in (self.user_id, self.team_id) if v is not None)
        if count != 1:
            raise ValueError("Exactly one of user_id/team_id must be set")
        return self


class GrantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None
    team_id: uuid.UUID | None
    role: GrantRole
    can_download: bool = True
    department_id: uuid.UUID | None
    project_id: uuid.UUID | None
    division_id: uuid.UUID | None
    folder_id: uuid.UUID | None = None
    wiki_page_id: uuid.UUID | None = None
    created_at: datetime


class GrantUpdate(BaseModel):
    role: GrantRole | None = None
    can_download: bool | None = None
