"""planner

Revision ID: 0017_planner
Revises: 0016_threads
Create Date: 2026-07-30

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0017_planner"
down_revision: Union[str, None] = "0016_threads"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    status_enum = postgresql.ENUM(
        "not_started", "in_progress", "blocked", "done", "cancelled", name="planner_task_status"
    )
    status_enum.create(op.get_bind(), checkfirst=True)
    status_col = lambda: postgresql.ENUM(  # noqa: E731 — reuse the already-created type, don't re-CREATE TYPE
        "not_started", "in_progress", "blocked", "done", "cancelled", name="planner_task_status", create_type=False
    )

    raci_enum = postgresql.ENUM("responsible", "accountable", "consulted", "informed", name="raci_role")
    raci_enum.create(op.get_bind(), checkfirst=True)
    raci_col = lambda: postgresql.ENUM(  # noqa: E731
        "responsible", "accountable", "consulted", "informed", name="raci_role", create_type=False
    )

    op.create_table(
        "planner_tasks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("task_type", sa.String(), nullable=False),
        sa.Column("status", status_col(), nullable=False, server_default="not_started"),
        sa.Column(
            "parent_task_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("planner_tasks.id", ondelete="CASCADE"), nullable=True
        ),
        sa.Column(
            "department_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("departments.id", ondelete="RESTRICT"), nullable=True
        ),
        sa.Column(
            "project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=True
        ),
        sa.Column(
            "division_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("divisions.id", ondelete="RESTRICT"), nullable=True
        ),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "(department_id IS NOT NULL)::int + (project_id IS NOT NULL)::int + (division_id IS NOT NULL)::int = 1",
            name="ck_planner_task_exactly_one_scope",
        ),
    )
    op.create_index("ix_planner_tasks_task_type", "planner_tasks", ["task_type"])
    op.create_index("ix_planner_tasks_parent_task_id", "planner_tasks", ["parent_task_id"])
    op.create_index("ix_planner_tasks_department_id", "planner_tasks", ["department_id"])
    op.create_index("ix_planner_tasks_project_id", "planner_tasks", ["project_id"])
    op.create_index("ix_planner_tasks_division_id", "planner_tasks", ["division_id"])

    op.create_table(
        "planner_task_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "task_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("planner_tasks.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("added_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("task_id", "document_id", name="uq_planner_task_document"),
    )
    op.create_index("ix_planner_task_documents_task_id", "planner_task_documents", ["task_id"])
    op.create_index("ix_planner_task_documents_document_id", "planner_task_documents", ["document_id"])

    op.create_table(
        "planner_task_assignees",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "task_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("planner_tasks.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("team_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=True),
        sa.Column("raci_role", raci_col(), nullable=False, server_default="responsible"),
        sa.Column("added_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "(user_id IS NOT NULL)::int + (team_id IS NOT NULL)::int = 1", name="ck_planner_assignee_exactly_one_principal"
        ),
    )
    op.create_index("ix_planner_task_assignees_task_id", "planner_task_assignees", ["task_id"])
    op.create_index("ix_planner_task_assignees_user_id", "planner_task_assignees", ["user_id"])
    op.create_index("ix_planner_task_assignees_team_id", "planner_task_assignees", ["team_id"])
    op.create_index(
        "uq_planner_assignee_user", "planner_task_assignees", ["task_id", "user_id"], unique=True,
        postgresql_where=sa.text("user_id IS NOT NULL"),
    )
    op.create_index(
        "uq_planner_assignee_team", "planner_task_assignees", ["task_id", "team_id"], unique=True,
        postgresql_where=sa.text("team_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_planner_assignee_team", table_name="planner_task_assignees")
    op.drop_index("uq_planner_assignee_user", table_name="planner_task_assignees")
    op.drop_index("ix_planner_task_assignees_team_id", table_name="planner_task_assignees")
    op.drop_index("ix_planner_task_assignees_user_id", table_name="planner_task_assignees")
    op.drop_index("ix_planner_task_assignees_task_id", table_name="planner_task_assignees")
    op.drop_table("planner_task_assignees")

    op.drop_index("ix_planner_task_documents_document_id", table_name="planner_task_documents")
    op.drop_index("ix_planner_task_documents_task_id", table_name="planner_task_documents")
    op.drop_table("planner_task_documents")

    op.drop_index("ix_planner_tasks_division_id", table_name="planner_tasks")
    op.drop_index("ix_planner_tasks_project_id", table_name="planner_tasks")
    op.drop_index("ix_planner_tasks_department_id", table_name="planner_tasks")
    op.drop_index("ix_planner_tasks_parent_task_id", table_name="planner_tasks")
    op.drop_index("ix_planner_tasks_task_type", table_name="planner_tasks")
    op.drop_table("planner_tasks")

    postgresql.ENUM(name="raci_role").drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(name="planner_task_status").drop(op.get_bind(), checkfirst=True)
