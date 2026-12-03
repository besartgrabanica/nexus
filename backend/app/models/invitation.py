import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.config import settings
from app.database import Base


def _now():
    return datetime.now(timezone.utc)


def _default_expiry():
    return datetime.now(timezone.utc) + timedelta(days=settings.INVITATION_EXPIRE_DAYS)


class Invitation(Base):
    __tablename__ = "invitations"
    __table_args__ = (
        CheckConstraint(
            "(department_id IS NOT NULL)::int + (project_id IS NOT NULL)::int + (division_id IS NOT NULL)::int <= 1",
            name="ck_invitation_zero_or_one_scope",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    token = Column(String, unique=True, nullable=False, index=True, default=lambda: uuid.uuid4().hex)
    email = Column(String, nullable=False, index=True)
    full_name = Column(String, nullable=True)

    # Role being offered. "administrator"/"auditor" are sentinels meaning: no scope, sets
    # User.platform_role on accept instead of creating a Grant row.
    role = Column(String, nullable=False)

    department_id = Column(UUID(as_uuid=True), ForeignKey("departments.id", ondelete="CASCADE"), nullable=True)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=True)
    division_id = Column(UUID(as_uuid=True), ForeignKey("divisions.id", ondelete="CASCADE"), nullable=True)

    # What the person gets on accepting. `role` and the three unit columns
    # above are kept as a summary (the tool-wide role, else the first unit
    # role) for older readers; these three are what acceptance applies.
    platform_role = Column(String, nullable=False, default="member", server_default="member")
    # [{"role": "editor", "department_id" | "project_id" | "division_id": "<uuid>"}]
    assignments = Column(JSONB, nullable=False, default=list, server_default="[]")
    team_ids = Column(JSONB, nullable=False, default=list, server_default="[]")

    invited_by_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    accepted_at = Column(DateTime(timezone=True), nullable=True)
    expires_at = Column(DateTime(timezone=True), default=_default_expiry)
    created_at = Column(DateTime(timezone=True), default=_now)

    invited_by = relationship("User")
