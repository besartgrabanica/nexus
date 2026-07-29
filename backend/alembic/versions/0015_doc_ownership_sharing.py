"""document ownership and direct sharing

Revision ID: 0015_doc_ownership_sharing
Revises: 0014_teams
Create Date: 2026-07-29

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0015_doc_ownership_sharing"
down_revision: Union[str, None] = "0014_teams"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- documents.owner_id ------------------------------------------------
    op.add_column(
        "documents",
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
    )
    op.create_index("ix_documents_owner_id", "documents", ["owner_id"])

    # Best-effort backfill: match each document's v1 DocumentVersion.created_by
    # (a free-text email string, not an FK) against users.email. Rows with no
    # match (service-key uploads, or emails that no longer resolve to a real
    # user) are deliberately left NULL rather than fabricating an owner.
    op.execute(
        """
        UPDATE documents AS d
        SET owner_id = u.id
        FROM document_versions AS v
        JOIN users AS u ON u.email = v.created_by
        WHERE v.document_id = d.id AND v.version_number = 1
        """
    )

    # --- grants: team_id + nullable user_id ---------------------------------
    op.add_column(
        "grants",
        sa.Column("team_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=True),
    )
    op.create_index("ix_grants_team_id", "grants", ["team_id"])
    op.alter_column("grants", "user_id", nullable=True)
    op.create_check_constraint(
        "ck_grant_exactly_one_principal", "grants", "(user_id IS NOT NULL)::int + (team_id IS NOT NULL)::int = 1"
    )
    op.create_index(
        "uq_grant_team_department", "grants", ["team_id", "department_id"], unique=True,
        postgresql_where=sa.text("team_id IS NOT NULL AND department_id IS NOT NULL"),
    )
    op.create_index(
        "uq_grant_team_project", "grants", ["team_id", "project_id"], unique=True,
        postgresql_where=sa.text("team_id IS NOT NULL AND project_id IS NOT NULL"),
    )
    op.create_index(
        "uq_grant_team_division", "grants", ["team_id", "division_id"], unique=True,
        postgresql_where=sa.text("team_id IS NOT NULL AND division_id IS NOT NULL"),
    )

    # --- document_shares ------------------------------------------------
    op.create_table(
        "document_shares",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("team_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=True),
        # Reuses the existing grant_role Postgres enum type (created in
        # 0001_initial_schema.py) — create_type=False, or this would try (and
        # fail) to CREATE TYPE grant_role a second time.
        sa.Column("role", postgresql.ENUM("viewer", "uploader", "editor", "admin", name="grant_role", create_type=False), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "(user_id IS NOT NULL)::int + (team_id IS NOT NULL)::int = 1", name="ck_document_share_exactly_one_principal"
        ),
    )
    op.create_index("ix_document_shares_document_id", "document_shares", ["document_id"])
    op.create_index("ix_document_shares_user_id", "document_shares", ["user_id"])
    op.create_index("ix_document_shares_team_id", "document_shares", ["team_id"])
    op.create_index(
        "uq_document_share_user", "document_shares", ["document_id", "user_id"], unique=True,
        postgresql_where=sa.text("user_id IS NOT NULL"),
    )
    op.create_index(
        "uq_document_share_team", "document_shares", ["document_id", "team_id"], unique=True,
        postgresql_where=sa.text("team_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_document_share_team", table_name="document_shares")
    op.drop_index("uq_document_share_user", table_name="document_shares")
    op.drop_index("ix_document_shares_team_id", table_name="document_shares")
    op.drop_index("ix_document_shares_user_id", table_name="document_shares")
    op.drop_index("ix_document_shares_document_id", table_name="document_shares")
    op.drop_table("document_shares")

    op.drop_index("uq_grant_team_division", table_name="grants")
    op.drop_index("uq_grant_team_project", table_name="grants")
    op.drop_index("uq_grant_team_department", table_name="grants")
    op.drop_constraint("ck_grant_exactly_one_principal", "grants", type_="check")
    # NOTE: fails if any team-only (user_id NULL) Grant rows exist — expected
    # for a destructive downgrade of this feature; delete/reassign them first.
    op.alter_column("grants", "user_id", nullable=False)
    op.drop_index("ix_grants_team_id", table_name="grants")
    op.drop_column("grants", "team_id")

    op.drop_index("ix_documents_owner_id", table_name="documents")
    op.drop_column("documents", "owner_id")
