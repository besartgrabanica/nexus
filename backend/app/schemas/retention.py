import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class RetentionPolicyCreate(BaseModel):
    name: str
    department_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    retire_after_days: int | None = None
    delete_after_days: int | None = None


class RetentionPolicyUpdate(BaseModel):
    name: str | None = None
    retire_after_days: int | None = None
    delete_after_days: int | None = None


class RetentionPolicyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    department_id: uuid.UUID | None
    project_id: uuid.UUID | None
    retire_after_days: int | None
    delete_after_days: int | None
    created_at: datetime
    updated_at: datetime
