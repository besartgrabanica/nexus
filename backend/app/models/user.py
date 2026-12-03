import uuid
from datetime import datetime, timezone

import enum

from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, String
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class PlatformRole(str, enum.Enum):
    """Tool-wide role, independent of any unit.
    - member:        nothing by itself — only what unit roles give.
    - auditor:       reads everything, including the audit and access logs;
                     changes nothing (other than placing legal holds).
    - administrator: manages users, units, teams, access and settings, but
                     does NOT read content unless a unit gives them a role.
    """

    member = "member"
    auditor = "auditor"
    administrator = "administrator"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("platform_role IN ('member', 'auditor', 'administrator')", name="ck_users_platform_role"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String, unique=True, nullable=False, index=True)
    username = Column(String, unique=True, nullable=True, index=True)  # optional — login accepts either
    hashed_password = Column(String, nullable=False)
    # The identity provider's stable subject id ("sub"), bound on the first
    # SSO sign-in. Later sign-ins match on this rather than on email, so an
    # email change (or reuse) at the provider can't land in someone else's account.
    oidc_subject = Column(String, unique=True, nullable=True, index=True)
    full_name = Column(String, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    platform_role = Column(String(20), nullable=False, default=PlatformRole.member.value, server_default="member")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    @property
    def is_administrator(self) -> bool:
        return self.platform_role == PlatformRole.administrator.value

    @property
    def is_auditor(self) -> bool:
        return self.platform_role == PlatformRole.auditor.value
