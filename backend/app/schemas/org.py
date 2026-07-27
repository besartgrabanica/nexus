import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, model_validator


class DepartmentCreate(BaseModel):
    name: str
    description: str | None = None


class DepartmentUpdate(BaseModel):
    name: str | None = None
    description: str | None = None


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    description: str | None
    created_at: datetime
    updated_at: datetime


class ProjectCreate(BaseModel):
    name: str
    description: str | None = None
    department_ids: list[uuid.UUID] | None = None  # if omitted, auto-links to "Operations"


class ProjectUpdate(BaseModel):
    name: str | None = None
    description: str | None = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    description: str | None
    department_ids: list[uuid.UUID]
    created_at: datetime
    updated_at: datetime


class DivisionCreate(BaseModel):
    name: str
    description: str | None = None
    department_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _exactly_one_parent(self):
        count = sum(1 for v in (self.department_id, self.project_id) if v is not None)
        if count != 1:
            raise ValueError("Exactly one of department_id/project_id must be set")
        return self


class DivisionUpdate(BaseModel):
    name: str | None = None
    description: str | None = None


class DivisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    description: str | None
    department_id: uuid.UUID | None
    project_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
