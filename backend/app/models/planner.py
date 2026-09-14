import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import backref, relationship

from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class PlannerTaskStatus(str, enum.Enum):
    not_started = "not_started"
    in_progress = "in_progress"
    blocked = "blocked"
    done = "done"
    cancelled = "cancelled"


class RaciRole(str, enum.Enum):
    responsible = "responsible"
    accountable = "accountable"
    consulted = "consulted"
    informed = "informed"


class PlannerTask(Base):
    """A scoped to-do item (upload/create/review/revise/update/etc — task_type
    is deliberately free text, not a rigid enum, mirroring Document.doc_type)
    optionally linked to one or more documents and optionally scheduled.
    Subtasks are just PlannerTask rows with a parent_task_id — nesting is
    arbitrary depth, same shape as Folder."""

    __tablename__ = "planner_tasks"
    __table_args__ = (
        CheckConstraint(
            "(department_id IS NOT NULL)::int + (project_id IS NOT NULL)::int + (division_id IS NOT NULL)::int = 1",
            name="ck_planner_task_exactly_one_scope",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    task_type = Column(String, nullable=False, index=True)
    status = Column(Enum(PlannerTaskStatus, name="planner_task_status"), nullable=False, default=PlannerTaskStatus.not_started)
    # ondelete CASCADE (unlike Folder's RESTRICT) — a subtask has no
    # independent existence without its parent, so deleting a task should
    # recursively delete its whole subtask tree at the DB level in one
    # statement rather than needing Folder's move-contents-or-409 dance.
    parent_task_id = Column(UUID(as_uuid=True), ForeignKey("planner_tasks.id", ondelete="CASCADE"), nullable=True, index=True)

    department_id = Column(UUID(as_uuid=True), ForeignKey("departments.id", ondelete="RESTRICT"), nullable=True, index=True)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=True, index=True)
    division_id = Column(UUID(as_uuid=True), ForeignKey("divisions.id", ondelete="RESTRICT"), nullable=True, index=True)

    start_date = Column(Date, nullable=True)
    due_date = Column(Date, nullable=True)

    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=_now)
    updated_at = Column(DateTime(timezone=True), default=_now, onupdate=_now)

    # passive_deletes=True: don't let SQLAlchemy null-out children's
    # parent_task_id on flush before the DB's own ON DELETE CASCADE fires —
    # let the database cascade handle it.
    parent = relationship("PlannerTask", remote_side=[id], backref=backref("subtasks", passive_deletes=True))
    documents = relationship("PlannerTaskDocument", cascade="all, delete-orphan", lazy="selectin")
    assignees = relationship("PlannerTaskAssignee", cascade="all, delete-orphan", lazy="selectin")


class PlannerTaskDocument(Base):
    """Optional M2M link to a Document — unlike ThreadDocument, there is no
    "must have at least one" rule; a planner task can be purely organizational
    with no document attached at all."""

    __tablename__ = "planner_task_documents"
    __table_args__ = (UniqueConstraint("task_id", "document_id", name="uq_planner_task_document"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id = Column(UUID(as_uuid=True), ForeignKey("planner_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    added_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=_now)

    document = relationship("Document")

    @property
    def document_title(self) -> str | None:
        return self.document.title if self.document else None


class PlannerTaskAssignee(Base):
    """Dual-nullable-principal (user XOR team), same verified-NULL-safe
    pattern as Grant.team_id / DocumentShare / ThreadParticipant. "Assigned
    to" and "RACI" are the same concept here, not two — the plain "assign
    this task to X" flow just creates a row with raci_role=responsible (the
    default); the RACI panel is the same table letting you add more people
    with the other three roles. One row per principal per task (not per
    role) — a person holds exactly one RACI role on a given task."""

    __tablename__ = "planner_task_assignees"
    __table_args__ = (
        CheckConstraint(
            "(user_id IS NOT NULL)::int + (team_id IS NOT NULL)::int = 1",
            name="ck_planner_assignee_exactly_one_principal",
        ),
        Index("uq_planner_assignee_user", "task_id", "user_id", unique=True, postgresql_where=text("user_id IS NOT NULL")),
        Index("uq_planner_assignee_team", "task_id", "team_id", unique=True, postgresql_where=text("team_id IS NOT NULL")),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id = Column(UUID(as_uuid=True), ForeignKey("planner_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    team_id = Column(UUID(as_uuid=True), ForeignKey("teams.id", ondelete="CASCADE"), nullable=True, index=True)
    raci_role = Column(Enum(RaciRole, name="raci_role"), nullable=False, default=RaciRole.responsible)
    added_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=_now)

    user = relationship("User", foreign_keys=[user_id])
    team = relationship("Team")

    @property
    def user_email(self) -> str | None:
        return self.user.email if self.user else None

    @property
    def team_name(self) -> str | None:
        return self.team.name if self.team else None
