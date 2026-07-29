"""metadata fields

Revision ID: 0006_metadata_fields
Revises: 0005_checkout
Create Date: 2026-07-28

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_metadata_fields"
down_revision: Union[str, None] = "0005_checkout"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    field_type = postgresql.ENUM("text", "number", "date", "boolean", "select", name="metadata_field_type")

    op.create_table(
        "metadata_field_definitions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "department_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("departments.id", ondelete="CASCADE"), nullable=True
        ),
        sa.Column(
            "project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=True
        ),
        sa.Column("field_key", sa.String(), nullable=False),
        sa.Column("label", sa.String(), nullable=False),
        sa.Column("field_type", field_type, nullable=False),
        sa.Column("required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("select_options", postgresql.JSONB(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "(department_id IS NOT NULL)::int + (project_id IS NOT NULL)::int = 1",
            name="ck_metadata_field_exactly_one_scope",
        ),
    )
    op.create_index("ix_metadata_field_definitions_department_id", "metadata_field_definitions", ["department_id"])
    op.create_index("ix_metadata_field_definitions_project_id", "metadata_field_definitions", ["project_id"])
    op.create_index(
        "uq_metadata_field_department_key",
        "metadata_field_definitions",
        ["department_id", "field_key"],
        unique=True,
        postgresql_where=sa.text("department_id IS NOT NULL"),
    )
    op.create_index(
        "uq_metadata_field_project_key",
        "metadata_field_definitions",
        ["project_id", "field_key"],
        unique=True,
        postgresql_where=sa.text("project_id IS NOT NULL"),
    )

    op.create_table(
        "document_metadata_values",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "field_definition_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("metadata_field_definitions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("value", postgresql.JSONB(), nullable=False),
        sa.UniqueConstraint("document_id", "field_definition_id", name="uq_document_metadata_field"),
    )
    op.create_index("ix_document_metadata_values_document_id", "document_metadata_values", ["document_id"])


def downgrade() -> None:
    op.drop_index("ix_document_metadata_values_document_id", table_name="document_metadata_values")
    op.drop_table("document_metadata_values")
    op.drop_index("uq_metadata_field_project_key", table_name="metadata_field_definitions")
    op.drop_index("uq_metadata_field_department_key", table_name="metadata_field_definitions")
    op.drop_index("ix_metadata_field_definitions_project_id", table_name="metadata_field_definitions")
    op.drop_index("ix_metadata_field_definitions_department_id", table_name="metadata_field_definitions")
    op.drop_table("metadata_field_definitions")
    postgresql.ENUM(name="metadata_field_type").drop(op.get_bind(), checkfirst=True)
