"""wiki pages

Revision ID: 0019_wiki
Revises: 0018_plane
Create Date: 2026-12-02

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "0019_wiki"
down_revision: Union[str, None] = "0018_plane"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _uuid():
    return postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "wiki_pages",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("parent_page_id", _uuid(), sa.ForeignKey("wiki_pages.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("department_id", _uuid(), sa.ForeignKey("departments.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("project_id", _uuid(), sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("division_id", _uuid(), sa.ForeignKey("divisions.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("revision_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("updated_by", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by", sa.String(), nullable=True),
        sa.Column("embedding_status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("embedded_provider", sa.String(length=50), nullable=True),
        sa.Column("embedded_model", sa.String(length=100), nullable=True),
        sa.CheckConstraint(
            "(department_id IS NOT NULL)::int + (project_id IS NOT NULL)::int + (division_id IS NOT NULL)::int = 1",
            name="ck_wiki_page_exactly_one_scope",
        ),
    )
    # Generated column — raw DDL, same reason as document_versions.content_tsv
    # in migration 0003.
    op.execute(
        "ALTER TABLE wiki_pages ADD COLUMN search_tsv tsvector GENERATED ALWAYS AS ("
        "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
        "setweight(to_tsvector('english', coalesce(content, '')), 'B')"
        ") STORED"
    )
    op.create_index("ix_wiki_pages_search_tsv", "wiki_pages", ["search_tsv"], postgresql_using="gin")
    op.create_index("ix_wiki_pages_parent_page_id", "wiki_pages", ["parent_page_id"])
    op.create_index("ix_wiki_pages_department_id", "wiki_pages", ["department_id"])
    op.create_index("ix_wiki_pages_project_id", "wiki_pages", ["project_id"])
    op.create_index("ix_wiki_pages_division_id", "wiki_pages", ["division_id"])

    op.create_table(
        "wiki_page_revisions",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("page_id", _uuid(), sa.ForeignKey("wiki_pages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("change_note", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("page_id", "revision_number", name="uq_wiki_page_revision_number"),
    )
    op.create_index("ix_wiki_page_revisions_page_id", "wiki_page_revisions", ["page_id"])

    op.create_table(
        "wiki_page_links",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("source_page_id", _uuid(), sa.ForeignKey("wiki_pages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_page_id", _uuid(), sa.ForeignKey("wiki_pages.id", ondelete="CASCADE"), nullable=True),
        sa.Column("target_document_id", _uuid(), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=True),
        sa.CheckConstraint(
            "(target_page_id IS NOT NULL)::int + (target_document_id IS NOT NULL)::int = 1",
            name="ck_wiki_page_link_exactly_one_target",
        ),
    )
    op.create_index("ix_wiki_page_links_source_page_id", "wiki_page_links", ["source_page_id"])
    op.create_index("ix_wiki_page_links_target_page_id", "wiki_page_links", ["target_page_id"])
    op.create_index("ix_wiki_page_links_target_document_id", "wiki_page_links", ["target_document_id"])
    op.create_index(
        "uq_wiki_page_link_page",
        "wiki_page_links",
        ["source_page_id", "target_page_id"],
        unique=True,
        postgresql_where=sa.text("target_page_id IS NOT NULL"),
    )
    op.create_index(
        "uq_wiki_page_link_document",
        "wiki_page_links",
        ["source_page_id", "target_document_id"],
        unique=True,
        postgresql_where=sa.text("target_document_id IS NOT NULL"),
    )

    op.create_table(
        "wiki_page_chunks",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("page_id", _uuid(), sa.ForeignKey("wiki_pages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding_provider", sa.String(length=50), nullable=False),
        sa.Column("embedding_model", sa.String(length=100), nullable=False),
        sa.Column("embedding", Vector(1024), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("page_id", "chunk_index", name="uq_wiki_page_chunk_index"),
    )
    op.create_index("ix_wiki_page_chunks_page_id", "wiki_page_chunks", ["page_id"])
    op.create_index(
        "ix_wiki_page_chunks_embedding_hnsw",
        "wiki_page_chunks",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade() -> None:
    op.drop_table("wiki_page_chunks")
    op.drop_table("wiki_page_links")
    op.drop_table("wiki_page_revisions")
    op.drop_table("wiki_pages")
