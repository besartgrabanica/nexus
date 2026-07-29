"""retention policies, legal hold, recycle-bin fields

Revision ID: 0008_retention_and_legal_hold
Revises: 0007_wopi_tokens
Create Date: 2026-07-28

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008_retention_and_legal_hold"
down_revision: Union[str, None] = "0007_wopi_tokens"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "retention_policies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column(
            "department_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("departments.id", ondelete="CASCADE"), nullable=True
        ),
        sa.Column(
            "project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=True
        ),
        sa.Column("retire_after_days", sa.Integer(), nullable=True),
        sa.Column("delete_after_days", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "(department_id IS NOT NULL)::int + (project_id IS NOT NULL)::int <= 1",
            name="ck_retention_policy_at_most_one_scope",
        ),
    )
    op.create_index("ix_retention_policies_department_id", "retention_policies", ["department_id"])
    op.create_index("ix_retention_policies_project_id", "retention_policies", ["project_id"])

    op.add_column("documents", sa.Column("deleted_by", sa.String(), nullable=True))
    op.add_column("documents", sa.Column("purge_after", sa.DateTime(timezone=True), nullable=True))
    op.add_column("documents", sa.Column("legal_hold", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("documents", sa.Column("legal_hold_reason", sa.Text(), nullable=True))
    op.add_column("documents", sa.Column("legal_hold_set_by", sa.String(), nullable=True))
    op.add_column("documents", sa.Column("legal_hold_set_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "documents",
        sa.Column(
            "retention_policy_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("retention_policies.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_documents_retention_policy_id", "documents", ["retention_policy_id"])


def downgrade() -> None:
    op.drop_index("ix_documents_retention_policy_id", table_name="documents")
    op.drop_column("documents", "retention_policy_id")
    op.drop_column("documents", "legal_hold_set_at")
    op.drop_column("documents", "legal_hold_set_by")
    op.drop_column("documents", "legal_hold_reason")
    op.drop_column("documents", "legal_hold")
    op.drop_column("documents", "purge_after")
    op.drop_column("documents", "deleted_by")
    op.drop_index("ix_retention_policies_project_id", table_name="retention_policies")
    op.drop_index("ix_retention_policies_department_id", table_name="retention_policies")
    op.drop_table("retention_policies")
