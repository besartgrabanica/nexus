"""plane_integration

Revision ID: 0018_plane
Revises: 0017_planner
Create Date: 2026-07-30

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0018_plane"
down_revision: Union[str, None] = "0017_planner"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "plane_connections",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("base_url", sa.String(), nullable=False),
        sa.Column("workspace_slug", sa.String(), nullable=False),
        sa.Column("encrypted_api_token", sa.String(), nullable=False),
        sa.Column("plane_project_id", sa.String(), nullable=True),
        sa.Column("plane_project_name", sa.String(), nullable=True),
        sa.Column("plane_module_id", sa.String(), nullable=True),
        sa.Column("plane_module_name", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_plane_connections_user_id", "plane_connections", ["user_id"], unique=True)

    op.create_table(
        "planner_task_plane_links",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "task_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("planner_tasks.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("plane_issue_id", sa.String(), nullable=False),
        sa.Column("pushed_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("last_pushed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("task_id", name="uq_planner_task_plane_link_task"),
    )
    op.create_index("ix_planner_task_plane_links_task_id", "planner_task_plane_links", ["task_id"])


def downgrade() -> None:
    op.drop_index("ix_planner_task_plane_links_task_id", table_name="planner_task_plane_links")
    op.drop_table("planner_task_plane_links")

    op.drop_index("ix_plane_connections_user_id", table_name="plane_connections")
    op.drop_table("plane_connections")
