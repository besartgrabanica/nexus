import uuid
from datetime import datetime, timezone

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR, UUID
from sqlalchemy.orm import relationship

from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class WikiPage(Base):
    """A wiki page: markdown content stored in the database (not a file blob),
    filed under exactly one scope node like a Folder/Document, and nested
    under an optional parent page in the same scope.

    The row always holds the *current* title/content; every save also
    appends an immutable WikiPageRevision snapshot numbered revision_number.
    revision_number doubles as the optimistic-lock token for edits."""

    __tablename__ = "wiki_pages"
    __table_args__ = (
        CheckConstraint(
            "(department_id IS NOT NULL)::int + (project_id IS NOT NULL)::int + (division_id IS NOT NULL)::int = 1",
            name="ck_wiki_page_exactly_one_scope",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String, nullable=False)
    content = Column(Text, nullable=False, default="")
    parent_page_id = Column(UUID(as_uuid=True), ForeignKey("wiki_pages.id", ondelete="RESTRICT"), nullable=True, index=True)
    # Sort order among siblings (same scope + same parent). Kept dense
    # (0..n-1) by the router whenever a page is created, moved or deleted.
    position = Column(Integer, nullable=False, default=0)

    department_id = Column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=True, index=True)
    division_id = Column(
        UUID(as_uuid=True), ForeignKey("divisions.id", ondelete="RESTRICT"), nullable=True, index=True
    )

    # Cuts off everything inherited from above: only grants placed on this
    # item itself (or, for a folder/page, on something inside it) apply.
    restricted = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    # Free-text labels: lower-cased, trimmed, at most 20 of at most 50 chars
    # (enforced by the API schema). Set outside the revision history.
    labels = Column(ARRAY(String), nullable=False, default=list, server_default=text("'{}'"))
    revision_number = Column(Integer, nullable=False, default=1)
    created_by = Column(String, nullable=False)
    created_by_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    updated_by = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_now)
    # Deliberately no onupdate= here: the indexing background task writes
    # embedding_status to this same row, and that must not make the page
    # look freshly edited. The router sets updated_at explicitly on a save.
    updated_at = Column(DateTime(timezone=True), default=_now)

    deleted_at = Column(DateTime(timezone=True), nullable=True)
    deleted_by = Column(String, nullable=True)

    # GENERATED ALWAYS column, created via raw DDL in migration 0019 — same
    # arrangement as DocumentVersion.content_tsv. Title matches rank above
    # body matches (weight A vs B).
    search_tsv = Column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
            "setweight(to_tsvector('english', coalesce(content, '')), 'B')",
            persisted=True,
        ),
        nullable=True,
    )

    # Mirrors DocumentVersion's embedding bookkeeping — see
    # app.services.wiki_indexing.
    embedding_status = Column(String(20), nullable=False, default="pending")
    embedded_provider = Column(String(50), nullable=True)
    embedded_model = Column(String(100), nullable=True)

    revisions = relationship("WikiPageRevision", back_populates="page", cascade="all, delete-orphan", passive_deletes=True)
    chunks = relationship("WikiPageChunk", back_populates="page", cascade="all, delete-orphan", passive_deletes=True)


class WikiPageRevision(Base):
    __tablename__ = "wiki_page_revisions"
    __table_args__ = (UniqueConstraint("page_id", "revision_number", name="uq_wiki_page_revision_number"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    page_id = Column(UUID(as_uuid=True), ForeignKey("wiki_pages.id", ondelete="CASCADE"), nullable=False, index=True)
    revision_number = Column(Integer, nullable=False)
    title = Column(String, nullable=False)
    content = Column(Text, nullable=False, default="")
    change_note = Column(Text, nullable=True)
    created_by = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_now)

    page = relationship("WikiPage", back_populates="revisions")


class WikiPageLink(Base):
    """One outgoing link found in a page's current content, to either
    another wiki page or a Nexus document — rebuilt from scratch on every
    save. This is what makes backlinks ("what links here") a plain query."""

    __tablename__ = "wiki_page_links"
    __table_args__ = (
        CheckConstraint(
            "(target_page_id IS NOT NULL)::int + (target_document_id IS NOT NULL)::int = 1",
            name="ck_wiki_page_link_exactly_one_target",
        ),
        Index(
            "uq_wiki_page_link_page",
            "source_page_id",
            "target_page_id",
            unique=True,
            postgresql_where="target_page_id IS NOT NULL",
        ),
        Index(
            "uq_wiki_page_link_document",
            "source_page_id",
            "target_document_id",
            unique=True,
            postgresql_where="target_document_id IS NOT NULL",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_page_id = Column(UUID(as_uuid=True), ForeignKey("wiki_pages.id", ondelete="CASCADE"), nullable=False, index=True)
    target_page_id = Column(UUID(as_uuid=True), ForeignKey("wiki_pages.id", ondelete="CASCADE"), nullable=True, index=True)
    # CASCADE, not RESTRICT: a wiki link must never be what blocks the
    # recycle-bin purge job from hard-deleting a document.
    target_document_id = Column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=True, index=True
    )


class WikiPageChunk(Base):
    """Embedded chunk of a page's current title+content, for AI retrieval.
    Exactly one active chunk set per page — replaced wholesale on re-embed,
    same as DocumentChunk."""

    __tablename__ = "wiki_page_chunks"
    __table_args__ = (UniqueConstraint("page_id", "chunk_index", name="uq_wiki_page_chunk_index"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    page_id = Column(UUID(as_uuid=True), ForeignKey("wiki_pages.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_index = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)

    embedding_provider = Column(String(50), nullable=False)
    embedding_model = Column(String(100), nullable=False)
    embedding = Column(Vector(1024), nullable=False)

    created_at = Column(DateTime(timezone=True), default=_now)

    page = relationship("WikiPage", back_populates="chunks")


class WikiPageComment(Base):
    """A comment on a page, or (parent_comment_id set) a reply to one — one
    level deep only. Deleting is soft so the replies under a removed comment
    keep their place. resolved_* is only meaningful on a top-level comment:
    it is the whole thread that is resolved or reopened."""

    __tablename__ = "wiki_page_comments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    page_id = Column(UUID(as_uuid=True), ForeignKey("wiki_pages.id", ondelete="CASCADE"), nullable=False, index=True)
    parent_comment_id = Column(
        UUID(as_uuid=True), ForeignKey("wiki_page_comments.id", ondelete="CASCADE"), nullable=True, index=True
    )
    author_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    # Kept on the row so a comment still shows who wrote it after the
    # account is gone.
    author_name = Column(String, nullable=False)
    body = Column(Text, nullable=False)
    # A short quote of the passage the comment refers to. Plain text, never
    # interpreted.
    anchor_text = Column(String(500), nullable=True)

    resolved_at = Column(DateTime(timezone=True), nullable=True)
    resolved_by = Column(String, nullable=True)

    created_at = Column(DateTime(timezone=True), default=_now)
    edited_at = Column(DateTime(timezone=True), nullable=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True)
    deleted_by = Column(String, nullable=True)


class WikiTemplate(Base):
    """A reusable page body. No unit column set = tool-wide (managed by
    Administrators); otherwise it belongs to that one unit (managed by its
    Managers)."""

    __tablename__ = "wiki_templates"
    __table_args__ = (
        CheckConstraint(
            "(department_id IS NOT NULL)::int + (project_id IS NOT NULL)::int + (division_id IS NOT NULL)::int <= 1",
            name="ck_wiki_template_at_most_one_scope",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(200), nullable=False)
    description = Column(String(500), nullable=False, default="", server_default="")
    content = Column(Text, nullable=False, default="", server_default="")
    department_id = Column(UUID(as_uuid=True), ForeignKey("departments.id", ondelete="CASCADE"), nullable=True, index=True)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True)
    division_id = Column(UUID(as_uuid=True), ForeignKey("divisions.id", ondelete="CASCADE"), nullable=True, index=True)
    created_by = Column(String, nullable=False)
    updated_by = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_now)
    updated_at = Column(DateTime(timezone=True), default=_now)

    @property
    def is_global(self) -> bool:
        return self.department_id is None and self.project_id is None and self.division_id is None


class WikiPageWatch(Base):
    """One user watching one page (optionally everything beneath it too).
    Being listed here never gives access: whether the watcher can still read
    the page is checked each time something is about to be sent."""

    __tablename__ = "wiki_page_watches"
    __table_args__ = (UniqueConstraint("user_id", "page_id", name="uq_wiki_page_watch_user_page"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    page_id = Column(UUID(as_uuid=True), ForeignKey("wiki_pages.id", ondelete="CASCADE"), nullable=False, index=True)
    include_subpages = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    created_at = Column(DateTime(timezone=True), default=_now)
