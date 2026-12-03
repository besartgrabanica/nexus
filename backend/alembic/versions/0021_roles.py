"""role model: reader/author/editor/manager unit roles, platform roles, creator tracking, access log

Revision ID: 0021_roles
Revises: 0020_sso
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0021_roles"
down_revision = "0020_sso"
branch_labels = None
depends_on = None

_RENAMES = (("viewer", "reader"), ("uploader", "author"), ("admin", "manager"))


def upgrade():
    for old, new in _RENAMES:
        op.execute(f"ALTER TYPE grant_role RENAME VALUE '{old}' TO '{new}'")
        op.execute(f"UPDATE invitations SET role = '{new}' WHERE role = '{old}'")
    op.execute("UPDATE invitations SET role = 'administrator' WHERE role = 'superadmin'")

    op.add_column("users", sa.Column("platform_role", sa.String(20), nullable=False, server_default="member"))
    op.execute("UPDATE users SET platform_role = 'administrator' WHERE is_superadmin")
    op.create_check_constraint(
        "ck_users_platform_role", "users", "platform_role IN ('member', 'auditor', 'administrator')"
    )
    op.drop_column("users", "is_superadmin")

    for table in ("documents", "wiki_pages"):
        op.add_column(
            table,
            sa.Column("created_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        )
        op.create_index(f"ix_{table}_created_by_id", table, ["created_by_id"])
    # Creators were only ever recorded as an email label; resolve the ones
    # that still match an account so "Authors can change their own" applies
    # to existing content too.
    op.execute(
        """
        UPDATE documents d SET created_by_id = u.id
        FROM document_versions v JOIN users u ON lower(u.email) = lower(v.created_by)
        WHERE v.document_id = d.id AND v.version_number = 1
        """
    )
    op.execute("UPDATE wiki_pages p SET created_by_id = u.id FROM users u WHERE lower(u.email) = lower(p.created_by)")

    op.create_table(
        "access_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("event_type", sa.String(50), nullable=False, index=True),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("actor_label", sa.String, nullable=False),
        sa.Column("summary", sa.Text, nullable=False),
        sa.Column("details", postgresql.JSONB, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
    )


def downgrade():
    op.drop_table("access_events")
    for table in ("documents", "wiki_pages"):
        op.drop_index(f"ix_{table}_created_by_id", table_name=table)
        op.drop_column(table, "created_by_id")

    op.add_column("users", sa.Column("is_superadmin", sa.Boolean, nullable=False, server_default=sa.false()))
    op.execute("UPDATE users SET is_superadmin = true WHERE platform_role = 'administrator'")
    op.drop_constraint("ck_users_platform_role", "users")
    op.drop_column("users", "platform_role")

    op.execute("UPDATE invitations SET role = 'superadmin' WHERE role = 'administrator'")
    op.execute("DELETE FROM invitations WHERE role = 'auditor'")
    for old, new in _RENAMES:
        op.execute(f"ALTER TYPE grant_role RENAME VALUE '{new}' TO '{old}'")
        op.execute(f"UPDATE invitations SET role = '{old}' WHERE role = '{new}'")
