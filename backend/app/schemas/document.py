import uuid
from datetime import datetime

from app.models.grant import GrantRole
from pydantic import BaseModel, ConfigDict, model_validator

from app.models.document import DocumentStatus


class DocumentCreateMeta(BaseModel):
    title: str
    doc_type: str
    tags: list[str] = []
    department_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    division_id: uuid.UUID | None = None
    folder_id: uuid.UUID | None = None
    changelog_note: str | None = None
    acting_user: str | None = None  # required for service-key requests; audit-only

    @model_validator(mode="after")
    def _exactly_one_scope(self):
        count = sum(1 for v in (self.department_id, self.project_id, self.division_id) if v is not None)
        if count != 1:
            raise ValueError("Exactly one of department_id/project_id/division_id must be set")
        return self


class DocumentVersionMeta(BaseModel):
    expected_version_number: int
    changelog_note: str | None = None
    acting_user: str | None = None


class DocumentPatch(BaseModel):
    title: str | None = None
    tags: list[str] | None = None
    status: DocumentStatus | None = None
    folder_id: uuid.UUID | None = None
    move_to_root: bool = False  # explicit flag so folder_id=None isn't ambiguous with "don't change"
    retention_policy_id: uuid.UUID | None = None
    clear_retention_policy: bool = False
    owner_id: uuid.UUID | None = None


class DocumentLinkRef(BaseModel):
    """Set on a document listed in a place it was linked into (its home is
    elsewhere): which link, and what that link passes on."""

    id: uuid.UUID
    max_role: GrantRole
    can_download: bool


class DocumentVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    document_id: uuid.UUID
    version_number: int
    mime_type: str
    checksum: str
    size_bytes: int
    filename: str | None = None
    changelog_note: str | None
    created_by: str
    created_at: datetime


class DocumentVersionTextOut(BaseModel):
    content_text: str | None


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    doc_type: str
    tags: list[str]
    status: DocumentStatus
    department_id: uuid.UUID | None
    project_id: uuid.UUID | None
    division_id: uuid.UUID | None
    folder_id: uuid.UUID | None
    current_version_id: uuid.UUID | None
    current_version_mime_type: str | None = None
    owner_id: uuid.UUID | None = None
    owner_email: str | None = None
    deleted_at: datetime | None
    deleted_by: str | None = None
    purge_after: datetime | None = None
    legal_hold: bool = False
    restricted: bool = False
    link: DocumentLinkRef | None = None
    legal_hold_reason: str | None = None
    legal_hold_set_by: str | None = None
    legal_hold_set_at: datetime | None = None
    retention_policy_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class DocumentWithVersion(DocumentOut):
    current_version: DocumentVersionOut | None = None


class DocumentSearchResult(DocumentOut):
    snippet: str | None = None


class LegalHoldIn(BaseModel):
    reason: str
