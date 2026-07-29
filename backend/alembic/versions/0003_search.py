"""full-text search

Revision ID: 0003_search
Revises: 0002_folders
Create Date: 2026-07-28

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_search"
down_revision: Union[str, None] = "0002_folders"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("document_versions", sa.Column("content_text", sa.Text(), nullable=True))
    op.add_column(
        "document_versions",
        sa.Column("extraction_status", sa.String(length=20), nullable=False, server_default="pending"),
    )
    # Generated column — SQLAlchemy has no portable Column type for this, so it's
    # raw DDL. Never written to from the ORM; Postgres recomputes it from content_text.
    op.execute(
        "ALTER TABLE document_versions "
        "ADD COLUMN content_tsv tsvector "
        "GENERATED ALWAYS AS (to_tsvector('english', coalesce(content_text, ''))) STORED"
    )
    op.create_index(
        "ix_document_versions_content_tsv", "document_versions", ["content_tsv"], postgresql_using="gin"
    )


def downgrade() -> None:
    op.drop_index("ix_document_versions_content_tsv", table_name="document_versions")
    op.execute("ALTER TABLE document_versions DROP COLUMN content_tsv")
    op.drop_column("document_versions", "extraction_status")
    op.drop_column("document_versions", "content_text")
