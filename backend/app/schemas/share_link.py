import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ShareLinkCreate(BaseModel):
    expires_in_days: int | None = None  # None -> default from PlatformSettings, capped at the configured max
    max_views: int | None = None
    password: str | None = None


class ShareLinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    document_id: uuid.UUID
    permissions: str
    expires_at: datetime
    max_views: int | None
    view_count: int
    revoked_at: datetime | None
    has_password: bool
    created_at: datetime


class ShareLinkCreated(ShareLinkOut):
    token: str  # only ever present in the creation response


class PublicShareMeta(BaseModel):
    title: str
    doc_type: str
    mime_type: str
    requires_password: bool


class VerifyPasswordIn(BaseModel):
    password: str
