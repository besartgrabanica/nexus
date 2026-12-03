"""access on folders, files and wiki pages: grants, restriction, download right

Revision ID: 0022_tree_access
Revises: 0021_roles
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0022_tree_access"
down_revision = "0021_roles"
branch_labels = None
depends_on = None

_OLD_SCOPE = "(department_id IS NOT NULL)::int + (project_id IS NOT NULL)::int + (division_id IS NOT NULL)::int = 1"
_NEW_SCOPE = (
    "(department_id IS NOT NULL)::int + (project_id IS NOT NULL)::int + (division_id IS NOT NULL)::int"
    " + (folder_id IS NOT NULL)::int + (wiki_page_id IS NOT NULL)::int = 1"
)


def upgrade():
    op.add_column("grants", sa.Column("folder_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("folders.id", ondelete="CASCADE"), nullable=True))
    op.add_column("grants", sa.Column("wiki_page_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("wiki_pages.id", ondelete="CASCADE"), nullable=True))
    op.add_column("grants", sa.Column("can_download", sa.Boolean, nullable=False, server_default=sa.true()))
    op.add_column("grants", sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.drop_constraint("ck_grant_exactly_one_scope", "grants", type_="check")
    op.create_check_constraint("ck_grant_exactly_one_scope", "grants", _NEW_SCOPE)
    for column in ("folder_id", "wiki_page_id"):
        short = column.removesuffix("_id")
        op.create_index(f"ix_grants_{column}", "grants", [column])
        op.create_index(f"uq_grant_user_{short}", "grants", ["user_id", column], unique=True, postgresql_where=sa.text(f"{column} IS NOT NULL"))
        op.create_index(
            f"uq_grant_team_{short}", "grants", ["team_id", column], unique=True,
            postgresql_where=sa.text(f"team_id IS NOT NULL AND {column} IS NOT NULL"),
        )

    op.add_column("document_shares", sa.Column("can_download", sa.Boolean, nullable=False, server_default=sa.true()))
    for table in ("folders", "documents", "wiki_pages"):
        op.add_column(table, sa.Column("restricted", sa.Boolean, nullable=False, server_default=sa.false()))
    op.add_column("wopi_access_tokens", sa.Column("can_export", sa.Boolean, nullable=False, server_default=sa.true()))


def downgrade():
    op.drop_column("wopi_access_tokens", "can_export")
    for table in ("folders", "documents", "wiki_pages"):
        op.drop_column(table, "restricted")
    op.drop_column("document_shares", "can_download")

    op.execute("DELETE FROM grants WHERE folder_id IS NOT NULL OR wiki_page_id IS NOT NULL")
    for column in ("folder_id", "wiki_page_id"):
        short = column.removesuffix("_id")
        op.drop_index(f"uq_grant_team_{short}", table_name="grants")
        op.drop_index(f"uq_grant_user_{short}", table_name="grants")
        op.drop_index(f"ix_grants_{column}", table_name="grants")
    op.drop_constraint("ck_grant_exactly_one_scope", "grants", type_="check")
    op.drop_column("grants", "created_by")
    op.drop_column("grants", "can_download")
    op.drop_column("grants", "wiki_page_id")
    op.drop_column("grants", "folder_id")
    op.create_check_constraint("ck_grant_exactly_one_scope", "grants", _OLD_SCOPE)
