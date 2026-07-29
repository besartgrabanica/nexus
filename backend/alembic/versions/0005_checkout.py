"""checkout locking

Revision ID: 0005_checkout
Revises: 0004_audit_log
Create Date: 2026-07-28

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_checkout"
down_revision: Union[str, None] = "0004_audit_log"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "document_checkouts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "checked_out_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("checked_out_at", sa.DateTime(timezone=True)),
        sa.Column("lock_token", sa.String(), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False, server_default="manual"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_document_checkouts_document_id", "document_checkouts", ["document_id"])
    op.create_index(
        "uq_checkout_one_active_per_document",
        "document_checkouts",
        ["document_id"],
        unique=True,
        postgresql_where=sa.text("released_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_checkout_one_active_per_document", table_name="document_checkouts")
    op.drop_index("ix_document_checkouts_document_id", table_name="document_checkouts")
    op.drop_table("document_checkouts")
