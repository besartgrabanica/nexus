"""wiki: comments, labels, templates, watching

Revision ID: 0024_wiki_plus
Revises: 0022_tree_access
"""
import uuid
from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0024_wiki_plus"
down_revision = "0022_tree_access"
branch_labels = None
depends_on = None


def _uuid():
    return postgresql.UUID(as_uuid=True)


_MEETING_NOTES = """## Meeting details

- **Date:**
- **Attendees:**
- **Note taker:**

## Agenda

1.
2.

## Notes

Write the main points of the discussion here.

## Decisions

-

## Action items

- [ ] Task — owner — due date
- [ ] Task — owner — due date
"""

_HOW_TO = """## Purpose

One or two sentences: what this guide helps you do, and who it is for.

## Before you start

- What you need (access, tools, information)

## Steps

1. First step
2. Second step
3. Third step

## Check the result

How to tell that it worked.

## Troubleshooting

| Problem | What to do |
| --- | --- |
|  |  |

## Related pages

-
"""

_DECISION_RECORD = """## Status

Proposed | Accepted | Replaced — and the date.

## Context

What is the situation, and why does a decision have to be made now?

## Options considered

1. **Option A** — advantages, drawbacks
2. **Option B** — advantages, drawbacks

## Decision

What was decided, and by whom.

## Consequences

What changes because of this decision, what becomes easier or harder, and what has to be done next.
"""

_SEED_TEMPLATES = [
    ("Meeting notes", "Agenda, notes, decisions and action items for a meeting.", _MEETING_NOTES),
    ("How-to guide", "Step-by-step instructions for a recurring task.", _HOW_TO),
    ("Decision record", "A decision, the options that were considered, and what follows from it.", _DECISION_RECORD),
]


def upgrade():
    # --- labels ---------------------------------------------------------
    op.add_column(
        "wiki_pages",
        sa.Column("labels", postgresql.ARRAY(sa.String()), nullable=False, server_default="{}"),
    )
    op.create_index("ix_wiki_pages_labels", "wiki_pages", ["labels"], postgresql_using="gin")

    # --- comments -------------------------------------------------------
    op.create_table(
        "wiki_page_comments",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("page_id", _uuid(), sa.ForeignKey("wiki_pages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("parent_comment_id", _uuid(), sa.ForeignKey("wiki_page_comments.id", ondelete="CASCADE"), nullable=True),
        sa.Column("author_id", _uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("author_name", sa.String(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("anchor_text", sa.String(500), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by", sa.String(), nullable=True),
    )
    op.create_index("ix_wiki_page_comments_page_id", "wiki_page_comments", ["page_id"])
    op.create_index("ix_wiki_page_comments_parent_comment_id", "wiki_page_comments", ["parent_comment_id"])
    op.create_index("ix_wiki_page_comments_author_id", "wiki_page_comments", ["author_id"])

    # --- templates ------------------------------------------------------
    templates = op.create_table(
        "wiki_templates",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.String(500), nullable=False, server_default=""),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("department_id", _uuid(), sa.ForeignKey("departments.id", ondelete="CASCADE"), nullable=True),
        sa.Column("project_id", _uuid(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=True),
        sa.Column("division_id", _uuid(), sa.ForeignKey("divisions.id", ondelete="CASCADE"), nullable=True),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("updated_by", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "(department_id IS NOT NULL)::int + (project_id IS NOT NULL)::int + (division_id IS NOT NULL)::int <= 1",
            name="ck_wiki_template_at_most_one_scope",
        ),
    )
    op.create_index("ix_wiki_templates_department_id", "wiki_templates", ["department_id"])
    op.create_index("ix_wiki_templates_project_id", "wiki_templates", ["project_id"])
    op.create_index("ix_wiki_templates_division_id", "wiki_templates", ["division_id"])

    now = datetime.now(timezone.utc)
    op.bulk_insert(
        templates,
        [
            {
                "id": uuid.uuid4(),
                "name": name,
                "description": description,
                "content": content,
                "created_by": "system",
                "updated_by": "system",
                "created_at": now,
                "updated_at": now,
            }
            for name, description, content in _SEED_TEMPLATES
        ],
    )

    # --- watching -------------------------------------------------------
    op.create_table(
        "wiki_page_watches",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("user_id", _uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("page_id", _uuid(), sa.ForeignKey("wiki_pages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("include_subpages", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("user_id", "page_id", name="uq_wiki_page_watch_user_page"),
    )
    op.create_index("ix_wiki_page_watches_user_id", "wiki_page_watches", ["user_id"])
    op.create_index("ix_wiki_page_watches_page_id", "wiki_page_watches", ["page_id"])


def downgrade():
    op.drop_index("ix_wiki_page_watches_page_id", table_name="wiki_page_watches")
    op.drop_index("ix_wiki_page_watches_user_id", table_name="wiki_page_watches")
    op.drop_table("wiki_page_watches")

    op.drop_index("ix_wiki_templates_division_id", table_name="wiki_templates")
    op.drop_index("ix_wiki_templates_project_id", table_name="wiki_templates")
    op.drop_index("ix_wiki_templates_department_id", table_name="wiki_templates")
    op.drop_table("wiki_templates")

    op.drop_index("ix_wiki_page_comments_author_id", table_name="wiki_page_comments")
    op.drop_index("ix_wiki_page_comments_parent_comment_id", table_name="wiki_page_comments")
    op.drop_index("ix_wiki_page_comments_page_id", table_name="wiki_page_comments")
    op.drop_table("wiki_page_comments")

    op.drop_index("ix_wiki_pages_labels", table_name="wiki_pages")
    op.drop_column("wiki_pages", "labels")
