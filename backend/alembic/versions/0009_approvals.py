"""approval workflow

Revision ID: 0009_approvals
Revises: 0008_retention_and_legal_hold
Create Date: 2026-07-28

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009_approvals"
down_revision: Union[str, None] = "0008_retention_and_legal_hold"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    approval_status = postgresql.ENUM("pending", "approved", "rejected", "cancelled", name="approval_status")
    approval_status.create(op.get_bind(), checkfirst=True)
    status_col = lambda: postgresql.ENUM(  # noqa: E731 — reuse the already-created type, don't re-CREATE TYPE
        "pending", "approved", "rejected", "cancelled", name="approval_status", create_type=False
    )

    op.create_table(
        "approval_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("document_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "requested_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("requested_at", sa.DateTime(timezone=True)),
        sa.Column("status", status_col(), nullable=False, server_default="pending"),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_approval_requests_document_id", "approval_requests", ["document_id"])

    op.create_table(
        "approval_assignments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "approval_request_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("approval_requests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "approver_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("decision", status_col(), nullable=False, server_default="pending"),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
    )
    op.create_index("ix_approval_assignments_approval_request_id", "approval_assignments", ["approval_request_id"])


def downgrade() -> None:
    op.drop_index("ix_approval_assignments_approval_request_id", table_name="approval_assignments")
    op.drop_table("approval_assignments")
    op.drop_index("ix_approval_requests_document_id", table_name="approval_requests")
    op.drop_table("approval_requests")
    postgresql.ENUM(name="approval_status").drop(op.get_bind(), checkfirst=True)
