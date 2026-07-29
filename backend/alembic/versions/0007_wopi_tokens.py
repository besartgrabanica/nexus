"""wopi access tokens

Revision ID: 0007_wopi_tokens
Revises: 0006_metadata_fields
Create Date: 2026-07-28

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_wopi_tokens"
down_revision: Union[str, None] = "0006_metadata_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "wopi_access_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column(
            "document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("can_write", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("issued_at", sa.DateTime(timezone=True)),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_wopi_access_tokens_token_hash", "wopi_access_tokens", ["token_hash"])
    op.create_index("ix_wopi_access_tokens_document_id", "wopi_access_tokens", ["document_id"])


def downgrade() -> None:
    op.drop_index("ix_wopi_access_tokens_document_id", table_name="wopi_access_tokens")
    op.drop_index("ix_wopi_access_tokens_token_hash", table_name="wopi_access_tokens")
    op.drop_table("wopi_access_tokens")
