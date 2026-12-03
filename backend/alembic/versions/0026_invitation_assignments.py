"""invitations can carry a tool-wide role, several unit roles and teams

Revision ID: 0026_invite_multi
Revises: 0025_merge
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0026_invite_multi"
down_revision = "0025_merge"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("invitations", sa.Column("platform_role", sa.String(), nullable=False, server_default="member"))
    op.add_column("invitations", sa.Column("assignments", postgresql.JSONB(), nullable=False, server_default="[]"))
    op.add_column("invitations", sa.Column("team_ids", postgresql.JSONB(), nullable=False, server_default="[]"))
    op.execute("UPDATE invitations SET platform_role = role WHERE role IN ('administrator', 'auditor')")
    op.execute(
        """
        UPDATE invitations SET assignments = jsonb_build_array(jsonb_strip_nulls(jsonb_build_object(
            'role', role, 'department_id', department_id, 'project_id', project_id, 'division_id', division_id)))
        WHERE role NOT IN ('administrator', 'auditor')
          AND (department_id IS NOT NULL OR project_id IS NOT NULL OR division_id IS NOT NULL)
        """
    )


def downgrade() -> None:
    op.drop_column("invitations", "team_ids")
    op.drop_column("invitations", "assignments")
    op.drop_column("invitations", "platform_role")
