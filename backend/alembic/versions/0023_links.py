"""one file in many folders (links) and content-addressed file storage

Revision ID: 0023_links
Revises: 0022_tree_access
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0023_links"
down_revision = "0022_tree_access"
branch_labels = None
depends_on = None


def upgrade():
    grant_role = postgresql.ENUM(name="grant_role", create_type=False)
    op.create_table(
        "document_links",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("folder_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("folders.id", ondelete="CASCADE"), nullable=True, index=True),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("departments.id", ondelete="CASCADE"), nullable=True, index=True),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True),
        sa.Column("division_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("divisions.id", ondelete="CASCADE"), nullable=True, index=True),
        sa.Column("max_role", grant_role, nullable=False, server_default="reader"),
        sa.Column("can_download", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(department_id IS NOT NULL)::int + (project_id IS NOT NULL)::int + (division_id IS NOT NULL)::int = 1",
            name="ck_document_link_exactly_one_scope",
        ),
    )
    # One link per document per place (a place = a folder, or a unit's top level).
    op.create_index("uq_document_link_folder", "document_links", ["document_id", "folder_id"], unique=True, postgresql_where=sa.text("folder_id IS NOT NULL"))
    op.execute(
        "CREATE UNIQUE INDEX uq_document_link_root ON document_links "
        "(document_id, coalesce(department_id, project_id, division_id)) WHERE folder_id IS NULL"
    )

    # The name the file was uploaded with. It used to be recoverable only
    # from the stored path ("<version id>_<name>"); files stored by content
    # no longer carry it there.
    op.add_column("document_versions", sa.Column("filename", sa.String, nullable=True))
    op.execute(
        r"""
        UPDATE document_versions
        SET filename = regexp_replace(regexp_replace(file_path, '^.*/', ''), '^' || id::text || '_', '')
        """
    )
    op.create_index("ix_document_versions_checksum", "document_versions", ["checksum"])


def downgrade():
    op.drop_index("ix_document_versions_checksum", table_name="document_versions")
    op.drop_column("document_versions", "filename")
    op.drop_table("document_links")
