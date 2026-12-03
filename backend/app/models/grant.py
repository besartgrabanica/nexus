import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, Enum, ForeignKey, Index, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


class GrantRole(str, enum.Enum):
    """What someone can do inside one unit (department / project / division):
    - reader:  see and read
    - author:  + add files and pages, and change or remove the ones they added
    - editor:  + change, move and remove anyone's
    - manager: + decide who has access, share outside the unit, delete for good
    """

    reader = "reader"
    author = "author"
    editor = "editor"
    manager = "manager"

    @classmethod
    def _missing_(cls, value):
        # Names used before the role model was renamed — still accepted on
        # input so existing API consumers and old links keep working.
        return {"viewer": cls.reader, "uploader": cls.author, "admin": cls.manager}.get(value)


ROLE_RANK = {
    GrantRole.reader: 1,
    GrantRole.author: 2,
    GrantRole.editor: 3,
    GrantRole.manager: 4,
}


class Grant(Base):
    __tablename__ = "grants"
    __table_args__ = (
        CheckConstraint(
            "(department_id IS NOT NULL)::int + (project_id IS NOT NULL)::int + (division_id IS NOT NULL)::int"
            " + (folder_id IS NOT NULL)::int + (wiki_page_id IS NOT NULL)::int = 1",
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
        # Grants placed on one folder or one wiki page (and everything under
        # it). A document's own grants live in document_shares.
        Index("uq_grant_user_folder", "user_id", "folder_id", unique=True, postgresql_where=text("folder_id IS NOT NULL")),
        Index("uq_grant_team_folder", "team_id", "folder_id", unique=True, postgresql_where=text("team_id IS NOT NULL AND folder_id IS NOT NULL")),
        Index("uq_grant_user_wiki_page", "user_id", "wiki_page_id", unique=True, postgresql_where=text("wiki_page_id IS NOT NULL")),
        Index("uq_grant_team_wiki_page", "team_id", "wiki_page_id", unique=True, postgresql_where=text("team_id IS NOT NULL AND wiki_page_id IS NOT NULL")),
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
    folder_id = Column(UUID(as_uuid=True), ForeignKey("folders.id", ondelete="CASCADE"), nullable=True, index=True)
    wiki_page_id = Column(UUID(as_uuid=True), ForeignKey("wiki_pages.id", ondelete="CASCADE"), nullable=True, index=True)
    # Separate from the role: whether this grant lets its holder take a copy
    # (download / export / print) of what it gives access to.
    can_download = Column(Boolean, nullable=False, default=True, server_default=text("true"))
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    user = relationship("User", foreign_keys=[user_id])
    team = relationship("Team")
