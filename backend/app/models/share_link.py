import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class ShareLink(Base):
    __tablename__ = "share_links"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # sha256 of secrets.token_urlsafe(32) — raw token shown once at creation,
    # never stored, exact mirror of ApiKey.hashed_key.
    token_hash = Column(String(64), unique=True, nullable=False, index=True)
    version_id = Column(UUID(as_uuid=True), ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=True)
    permissions = Column(String(20), nullable=False, default="view")
    expires_at = Column(DateTime(timezone=True), nullable=False)  # mandatory — no infinite links
    max_views = Column(Integer, nullable=True)
    view_count = Column(Integer, nullable=False, default=0)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    password_hash = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), default=_now)
