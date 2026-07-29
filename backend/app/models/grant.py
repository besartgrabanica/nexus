import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, Column, DateTime, Enum, ForeignKey, Index, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


class GrantRole(str, enum.Enum):
    viewer = "viewer"
    uploader = "uploader"
    editor = "editor"
    admin = "admin"


ROLE_RANK = {
    GrantRole.viewer: 1,
    GrantRole.uploader: 2,
    GrantRole.editor: 3,
    GrantRole.admin: 4,
}


class Grant(Base):
    __tablename__ = "grants"
    __table_args__ = (
        CheckConstraint(
            "(department_id IS NOT NULL)::int + (project_id IS NOT NULL)::int + (division_id IS NOT NULL)::int = 1",
            name="ck_grant_exactly_one_scope",
        ),
        CheckConstraint(
            "(user_id IS NOT NULL)::int + (team_id IS NOT NULL)::int = 1",
            name="ck_grant_exactly_one_principal",
        ),
        Index(
            "uq_grant_user_department",
            "user_id",
            "department_id",
            unique=True,
            postgresql_where=text("department_id IS NOT NULL"),
        ),
        Index(
            "uq_grant_user_project",
            "user_id",
            "project_id",
            unique=True,
            postgresql_where=text("project_id IS NOT NULL"),
        ),
        Index(
            "uq_grant_user_division",
            "user_id",
            "division_id",
            unique=True,
            postgresql_where=text("division_id IS NOT NULL"),
        ),
        # Independent index family for team-principal rows — NULLs in the
        # user-keyed indexes above never collide with each other, so those
        # indexes provide zero uniqueness protection for team rows (user_id
        # is NULL there). These three do the equivalent job keyed on team_id.
        Index(
            "uq_grant_team_department",
            "team_id",
            "department_id",
            unique=True,
            postgresql_where=text("team_id IS NOT NULL AND department_id IS NOT NULL"),
        ),
        Index(
            "uq_grant_team_project",
            "team_id",
            "project_id",
            unique=True,
            postgresql_where=text("team_id IS NOT NULL AND project_id IS NOT NULL"),
        ),
        Index(
            "uq_grant_team_division",
            "team_id",
            "division_id",
            unique=True,
            postgresql_where=text("team_id IS NOT NULL AND division_id IS NOT NULL"),
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    team_id = Column(UUID(as_uuid=True), ForeignKey("teams.id", ondelete="CASCADE"), nullable=True, index=True)
    role = Column(Enum(GrantRole, name="grant_role"), nullable=False)
    department_id = Column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="CASCADE"), nullable=True, index=True
    )
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True)
    division_id = Column(
        UUID(as_uuid=True), ForeignKey("divisions.id", ondelete="CASCADE"), nullable=True, index=True
    )
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    user = relationship("User")
    team = relationship("Team")
