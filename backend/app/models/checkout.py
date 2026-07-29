import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class DocumentCheckout(Base):
    __tablename__ = "document_checkouts"
    __table_args__ = (
        Index(
            "uq_checkout_one_active_per_document",
            "document_id",
            unique=True,
            postgresql_where=text("released_at IS NULL"),
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    checked_out_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    checked_out_at = Column(DateTime(timezone=True), default=_now)
    lock_token = Column(String, nullable=False)
    source = Column(String(20), nullable=False, default="manual")  # manual | collabora
    expires_at = Column(DateTime(timezone=True), nullable=True)
    released_at = Column(DateTime(timezone=True), nullable=True)

    checked_out_by_user = relationship("User")
