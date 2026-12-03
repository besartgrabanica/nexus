import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.database import Base


class AccessEvent(Base):
    """Tool-wide log of who changed who-can-do-what: unit grants, tool-wide
    roles, account activation. This is what keeps "Administrators manage
    access but don't read content" honest — an Administrator can still give
    themselves a role in a unit, and this is where that shows up."""

    __tablename__ = "access_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_type = Column(String(50), nullable=False, index=True)
    actor_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_label = Column(String, nullable=False)  # email at the time; survives account deletion
    summary = Column(Text, nullable=False)
    details = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
