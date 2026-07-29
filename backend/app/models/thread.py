import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, Column, DateTime, Enum, ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class ThreadParticipantReason(str, enum.Enum):
    invited = "invited"
    auto_mention = "auto_mention"


class Thread(Base):
    """A discussion attached to one or more documents. Visibility is either
    invite_only (explicit ThreadParticipant rows only) or document_access
    (explicit participants PLUS anyone with viewer+ access to any assigned
    document) — a platform-wide toggle read from PlatformSetting, see
    app.core.permissions.has_thread_access."""

    __tablename__ = "threads"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=_now)
    updated_at = Column(DateTime(timezone=True), default=_now, onupdate=_now)

    documents = relationship("ThreadDocument", cascade="all, delete-orphan", lazy="selectin")
    participants = relationship("ThreadParticipant", cascade="all, delete-orphan", lazy="selectin")


class ThreadDocument(Base):
    __tablename__ = "thread_documents"
    __table_args__ = (UniqueConstraint("thread_id", "document_id", name="uq_thread_document"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    thread_id = Column(UUID(as_uuid=True), ForeignKey("threads.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    added_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=_now)

    document = relationship("Document")

    @property
    def document_title(self) -> str | None:
        # Denormalized onto ThreadDocumentOut, same pattern as Document.owner_email.
        return self.document.title if self.document else None


class ThreadParticipant(Base):
    """Dual-nullable-principal (user XOR team), same pattern as DocumentShare."""

    __tablename__ = "thread_participants"
    __table_args__ = (
        CheckConstraint(
            "(user_id IS NOT NULL)::int + (team_id IS NOT NULL)::int = 1",
            name="ck_thread_participant_exactly_one_principal",
        ),
        Index("uq_thread_participant_user", "thread_id", "user_id", unique=True, postgresql_where=text("user_id IS NOT NULL")),
        Index("uq_thread_participant_team", "thread_id", "team_id", unique=True, postgresql_where=text("team_id IS NOT NULL")),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    thread_id = Column(UUID(as_uuid=True), ForeignKey("threads.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    team_id = Column(UUID(as_uuid=True), ForeignKey("teams.id", ondelete="CASCADE"), nullable=True, index=True)
    added_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    added_reason = Column(
        Enum(ThreadParticipantReason, name="thread_participant_reason"),
        nullable=False,
        default=ThreadParticipantReason.invited,
    )
    created_at = Column(DateTime(timezone=True), default=_now)

    user = relationship("User", foreign_keys=[user_id])
    team = relationship("Team")

    @property
    def user_email(self) -> str | None:
        return self.user.email if self.user else None

    @property
    def team_name(self) -> str | None:
        return self.team.name if self.team else None


class ThreadMessage(Base):
    __tablename__ = "thread_messages"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    thread_id = Column(UUID(as_uuid=True), ForeignKey("threads.id", ondelete="CASCADE"), nullable=False, index=True)
    author_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    body = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_now, index=True)

    mentions = relationship("ThreadMessageMention", cascade="all, delete-orphan", lazy="selectin")


class ThreadMessageMention(Base):
    """Dual-nullable-principal, scoped to message_id — a person/team can be
    mentioned again in a later message, so uniqueness is per-message."""

    __tablename__ = "thread_message_mentions"
    __table_args__ = (
        CheckConstraint(
            "(user_id IS NOT NULL)::int + (team_id IS NOT NULL)::int = 1",
            name="ck_thread_mention_exactly_one_principal",
        ),
        Index("uq_thread_mention_user", "message_id", "user_id", unique=True, postgresql_where=text("user_id IS NOT NULL")),
        Index("uq_thread_mention_team", "message_id", "team_id", unique=True, postgresql_where=text("team_id IS NOT NULL")),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    message_id = Column(UUID(as_uuid=True), ForeignKey("thread_messages.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    team_id = Column(UUID(as_uuid=True), ForeignKey("teams.id", ondelete="CASCADE"), nullable=True, index=True)

    user = relationship("User", foreign_keys=[user_id])
    team = relationship("Team")
