import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class WopiAccessToken(Base):
    """Short-lived, single-document-scoped bearer credential embedded in the
    Collabora iframe's WOPISrc query string. Hashed at rest like ApiKey —
    unlike DocumentCheckout.lock_token, this one *does* cross into the browser
    (as part of the iframe URL Collabora loads), so it needs the same
    never-store-the-raw-value treatment as ApiKey/share-link tokens."""

    __tablename__ = "wopi_access_tokens"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    token_hash = Column(String(64), unique=True, nullable=False, index=True)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    can_write = Column(Boolean, nullable=False, default=True)
    # False for someone without the download right: the editor then hides
    # export/print/copy and watermarks the document with their name.
    can_export = Column(Boolean, nullable=False, default=True)
    issued_at = Column(DateTime(timezone=True), default=_now)
    expires_at = Column(DateTime(timezone=True), nullable=False)
