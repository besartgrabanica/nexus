import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, model_validator


class FolderCreate(BaseModel):
    name: str
    parent_folder_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    division_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _exactly_one_scope(self):
        count = sum(1 for v in (self.department_id, self.project_id, self.division_id) if v is not None)
        if count != 1:
            raise ValueError("Exactly one of department_id/project_id/division_id must be set")
        return self


class FolderUpdate(BaseModel):
    name: str | None = None
    parent_folder_id: uuid.UUID | None = None
    move_to_root: bool = False  # explicit flag so parent_folder_id=None isn't ambiguous with "don't change"


class FolderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    parent_folder_id: uuid.UUID | None
    department_id: uuid.UUID | None
    project_id: uuid.UUID | None
    division_id: uuid.UUID | None
    restricted: bool = False
    created_at: datetime
    updated_at: datetime


class FolderBreadcrumbEntry(BaseModel):
    id: uuid.UUID
    name: str
