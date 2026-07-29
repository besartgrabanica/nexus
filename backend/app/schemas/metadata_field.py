import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, model_validator

from app.models.metadata_field import MetadataFieldType


class MetadataFieldDefinitionCreate(BaseModel):
    department_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    field_key: str
    label: str
    field_type: MetadataFieldType
    required: bool = False
    select_options: list[str] | None = None
    sort_order: int = 0

    @model_validator(mode="after")
    def _exactly_one_scope(self):
        count = sum(1 for v in (self.department_id, self.project_id) if v is not None)
        if count != 1:
            raise ValueError("Exactly one of department_id/project_id must be set")
        return self


class MetadataFieldDefinitionUpdate(BaseModel):
    label: str | None = None
    required: bool | None = None
    select_options: list[str] | None = None
    sort_order: int | None = None


class MetadataFieldDefinitionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    department_id: uuid.UUID | None
    project_id: uuid.UUID | None
    field_key: str
    label: str
    field_type: MetadataFieldType
    required: bool
    select_options: list[str] | None
    sort_order: int


class DocumentMetadataValueIn(BaseModel):
    field_definition_id: uuid.UUID
    value: Any


class DocumentMetadataValueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    field_definition_id: uuid.UUID
    value: Any
