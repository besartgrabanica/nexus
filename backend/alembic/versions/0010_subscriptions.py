"""subscriptions

Revision ID: 0010_subscriptions
Revises: 0009_approvals
Create Date: 2026-07-28

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010_subscriptions"
down_revision: Union[str, None] = "0009_approvals"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=True
        ),
        sa.Column("folder_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("folders.id", ondelete="CASCADE"), nullable=True),
        sa.Column("event_types", postgresql.ARRAY(sa.String()), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "(document_id IS NOT NULL)::int + (folder_id IS NOT NULL)::int = 1", name="ck_subscription_exactly_one_target"
        ),
    )
    op.create_index("ix_subscriptions_user_id", "subscriptions", ["user_id"])
    op.create_index("ix_subscriptions_document_id", "subscriptions", ["document_id"])
    op.create_index("ix_subscriptions_folder_id", "subscriptions", ["folder_id"])
    op.create_index(
        "uq_subscription_user_document",
        "subscriptions",
        ["user_id", "document_id"],
        unique=True,
        postgresql_where=sa.text("document_id IS NOT NULL"),
    )
    op.create_index(
        "uq_subscription_user_folder",
        "subscriptions",
        ["user_id", "folder_id"],
        unique=True,
        postgresql_where=sa.text("folder_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_subscription_user_folder", table_name="subscriptions")
    op.drop_index("uq_subscription_user_document", table_name="subscriptions")
    op.drop_index("ix_subscriptions_folder_id", table_name="subscriptions")
    op.drop_index("ix_subscriptions_document_id", table_name="subscriptions")
    op.drop_index("ix_subscriptions_user_id", table_name="subscriptions")
    op.drop_table("subscriptions")
