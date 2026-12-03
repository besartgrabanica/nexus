import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, Enum, ForeignKey, Index, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base
from app.models.grant import GrantRole


def _now():
    return datetime.now(timezone.utc)


class DocumentShare(Base):
    """Direct, additive-only sharing of a single Document with an individual
    user or a Team — on top of (never subtracting from) whatever access the
    document's department/project/division scope already grants. Kept as a
    table separate from Grant since the combination semantics differ
    fundamentally (additive MAX here vs. most-specific-wins-even-if-lower
    for Grant) — see app.core.permissions.resolve_document_role."""

    __tablename__ = "document_shares"
    __table_args__ = (
        CheckConstraint(
            "(user_id IS NOT NULL)::int + (team_id IS NOT NULL)::int = 1",
            name="ck_document_share_exactly_one_principal",
        ),
        Index(
            "uq_document_share_user", "document_id", "user_id", unique=True, postgresql_where=text("user_id IS NOT NULL")
        ),
        Index(
            "uq_document_share_team", "document_id", "team_id", unique=True, postgresql_where=text("team_id IS NOT NULL")
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    team_id = Column(UUID(as_uuid=True), ForeignKey("teams.id", ondelete="CASCADE"), nullable=True, index=True)
    role = Column(Enum(GrantRole, name="grant_role"), nullable=False)
    can_download = Column(Boolean, nullable=False, default=True, server_default=text("true"))
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=_now)

    document = relationship("Document")
    user = relationship("User", foreign_keys=[user_id])
    team = relationship("Team")
