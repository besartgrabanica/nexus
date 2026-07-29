"""threads

Revision ID: 0016_threads
Revises: 0015_doc_ownership_sharing
Create Date: 2026-07-29

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016_threads"
down_revision: Union[str, None] = "0015_doc_ownership_sharing"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    reason_enum = postgresql.ENUM("invited", "auto_mention", name="thread_participant_reason")
    reason_enum.create(op.get_bind(), checkfirst=True)
    reason_col = lambda: postgresql.ENUM(  # noqa: E731 — reuse the already-created type, don't re-CREATE TYPE
        "invited", "auto_mention", name="thread_participant_reason", create_type=False
    )

    op.create_table(
        "threads",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
    )

    op.create_table(
        "thread_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("thread_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("threads.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("added_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("thread_id", "document_id", name="uq_thread_document"),
    )
    op.create_index("ix_thread_documents_thread_id", "thread_documents", ["thread_id"])
    op.create_index("ix_thread_documents_document_id", "thread_documents", ["document_id"])

    op.create_table(
        "thread_participants",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("thread_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("threads.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("team_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=True),
        sa.Column("added_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("added_reason", reason_col(), nullable=False, server_default="invited"),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "(user_id IS NOT NULL)::int + (team_id IS NOT NULL)::int = 1",
            name="ck_thread_participant_exactly_one_principal",
        ),
    )
    op.create_index("ix_thread_participants_thread_id", "thread_participants", ["thread_id"])
    op.create_index("ix_thread_participants_user_id", "thread_participants", ["user_id"])
    op.create_index("ix_thread_participants_team_id", "thread_participants", ["team_id"])
    op.create_index(
        "uq_thread_participant_user", "thread_participants", ["thread_id", "user_id"], unique=True,
        postgresql_where=sa.text("user_id IS NOT NULL"),
    )
    op.create_index(
        "uq_thread_participant_team", "thread_participants", ["thread_id", "team_id"], unique=True,
        postgresql_where=sa.text("team_id IS NOT NULL"),
    )

    op.create_table(
        "thread_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("thread_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("threads.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_thread_messages_thread_id", "thread_messages", ["thread_id"])
    op.create_index("ix_thread_messages_created_at", "thread_messages", ["created_at"])

    op.create_table(
        "thread_message_mentions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "message_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("thread_messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("team_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=True),
        sa.CheckConstraint(
            "(user_id IS NOT NULL)::int + (team_id IS NOT NULL)::int = 1", name="ck_thread_mention_exactly_one_principal"
        ),
    )
    op.create_index("ix_thread_message_mentions_message_id", "thread_message_mentions", ["message_id"])
    op.create_index("ix_thread_message_mentions_user_id", "thread_message_mentions", ["user_id"])
    op.create_index("ix_thread_message_mentions_team_id", "thread_message_mentions", ["team_id"])
    op.create_index(
        "uq_thread_mention_user", "thread_message_mentions", ["message_id", "user_id"], unique=True,
        postgresql_where=sa.text("user_id IS NOT NULL"),
    )
    op.create_index(
        "uq_thread_mention_team", "thread_message_mentions", ["message_id", "team_id"], unique=True,
        postgresql_where=sa.text("team_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_thread_mention_team", table_name="thread_message_mentions")
    op.drop_index("uq_thread_mention_user", table_name="thread_message_mentions")
    op.drop_index("ix_thread_message_mentions_team_id", table_name="thread_message_mentions")
    op.drop_index("ix_thread_message_mentions_user_id", table_name="thread_message_mentions")
    op.drop_index("ix_thread_message_mentions_message_id", table_name="thread_message_mentions")
    op.drop_table("thread_message_mentions")

    op.drop_index("ix_thread_messages_created_at", table_name="thread_messages")
    op.drop_index("ix_thread_messages_thread_id", table_name="thread_messages")
    op.drop_table("thread_messages")

    op.drop_index("uq_thread_participant_team", table_name="thread_participants")
    op.drop_index("uq_thread_participant_user", table_name="thread_participants")
    op.drop_index("ix_thread_participants_team_id", table_name="thread_participants")
    op.drop_index("ix_thread_participants_user_id", table_name="thread_participants")
    op.drop_index("ix_thread_participants_thread_id", table_name="thread_participants")
    op.drop_table("thread_participants")

    op.drop_index("ix_thread_documents_document_id", table_name="thread_documents")
    op.drop_index("ix_thread_documents_thread_id", table_name="thread_documents")
    op.drop_table("thread_documents")

    op.drop_table("threads")

    postgresql.ENUM(name="thread_participant_reason").drop(op.get_bind(), checkfirst=True)
