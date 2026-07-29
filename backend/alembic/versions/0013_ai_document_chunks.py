"""AI document chunks (embeddings)

Revision ID: 0013_ai_document_chunks
Revises: 0012_username
Create Date: 2026-07-29

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "0013_ai_document_chunks"
down_revision: Union[str, None] = "0012_username"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.add_column(
        "document_versions",
        sa.Column("embedding_status", sa.String(length=20), nullable=False, server_default="pending"),
    )
    op.add_column("document_versions", sa.Column("embedded_provider", sa.String(length=50), nullable=True))
    op.add_column("document_versions", sa.Column("embedded_model", sa.String(length=100), nullable=True))

    op.create_table(
        "document_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "document_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("document_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("char_start", sa.Integer(), nullable=True),
        sa.Column("char_end", sa.Integer(), nullable=True),
        sa.Column("token_count", sa.Integer(), nullable=True),
        sa.Column("embedding_provider", sa.String(length=50), nullable=False),
        sa.Column("embedding_model", sa.String(length=100), nullable=False),
        # 1024-dim shared target across providers — see backend/app/services/embeddings/
        # for the provider-specific truncation/output-dimension handling that makes
        # this a stable column shape across provider swaps.
        sa.Column("embedding", Vector(1024), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("document_version_id", "chunk_index", name="uq_document_chunk_version_index"),
    )
    op.create_index("ix_document_chunks_document_version_id", "document_chunks", ["document_version_id"])
    op.create_index(
        "ix_document_chunks_embedding_hnsw",
        "document_chunks",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade() -> None:
    op.drop_index("ix_document_chunks_embedding_hnsw", table_name="document_chunks")
    op.drop_index("ix_document_chunks_document_version_id", table_name="document_chunks")
    op.drop_table("document_chunks")
    op.drop_column("document_versions", "embedded_model")
    op.drop_column("document_versions", "embedded_provider")
    op.drop_column("document_versions", "embedding_status")
    # Deliberately not dropping the `vector` extension itself — cluster-wide,
    # cheap to leave installed, other objects may come to depend on it.
