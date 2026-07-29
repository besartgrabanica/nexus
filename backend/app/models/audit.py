import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    version_id = Column(UUID(as_uuid=True), ForeignKey("document_versions.id", ondelete="SET NULL"), nullable=True)

    # Free-text, not a Postgres ENUM — this vocabulary grows with every feature
    # added on top of documents (viewed/downloaded/checked_out/approved/...), and
    # ALTER TYPE ... ADD VALUE is awkward mid-migration for a set this size.
    event_type = Column(String(50), nullable=False, index=True)

    actor_kind = Column(String(20), nullable=False, default="user")  # user | service_key | share_link
    actor_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_label = Column(String, nullable=True)  # mirrors DocumentVersion.created_by for service-key/share-link actors
    share_link_id = Column(UUID(as_uuid=True), nullable=True)  # FK intentionally omitted; share_links doesn't exist yet

    ip_address = Column(String(45), nullable=True)
    user_agent = Column(Text, nullable=True)
    event_metadata = Column("metadata", JSONB, nullable=True)

    created_at = Column(DateTime(timezone=True), default=_now)
