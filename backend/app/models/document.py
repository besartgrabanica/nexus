import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Computed,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import TSVECTOR, UUID
from sqlalchemy.orm import relationship

from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class DocumentStatus(str, enum.Enum):
    draft = "draft"
    in_review = "in_review"
    approved = "approved"
    archived = "archived"


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "(department_id IS NOT NULL)::int + (project_id IS NOT NULL)::int + (division_id IS NOT NULL)::int = 1",
            name="ck_document_exactly_one_scope",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String, nullable=False, index=True)
    doc_type = Column(String, nullable=False, index=True)
    tags = Column(ARRAY(String), nullable=False, default=list)
    status = Column(Enum(DocumentStatus, name="document_status"), nullable=False, default=DocumentStatus.draft)

    department_id = Column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    project_id = Column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    division_id = Column(
        UUID(as_uuid=True), ForeignKey("divisions.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    folder_id = Column(UUID(as_uuid=True), ForeignKey("folders.id", ondelete="RESTRICT"), nullable=True, index=True)

    # Nullable — existing/legacy documents have no reliable owner to backfill
    # (DocumentVersion.created_by is a free-text email string, not an FK, and
    # may be an unmatched service-key acting_user value). Not auto-set on
    # upload either, by design — an Uploader-only grant must stay weaker than
    # Editor for documents they create, so ownership is opt-in: only set
    # explicitly via PATCH by a document admin or Superadmin. The owner
    # always has full control over the document regardless of scope grants
    # or shares — see app.core.permissions.resolve_document_role.
    # Who added the document. Not ownership (see owner_id): it is what lets
    # an Author keep working on what they themselves added.
    # Cuts off everything inherited from above: only grants placed on this
    # item itself (or, for a folder/page, on something inside it) apply.
    restricted = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    created_by_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    owner_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True, index=True)

    current_version_id = Column(
        UUID(as_uuid=True),
        ForeignKey("document_versions.id", use_alter=True, name="fk_documents_current_version"),
        nullable=True,
    )

    deleted_at = Column(DateTime(timezone=True), nullable=True)
    deleted_by = Column(String, nullable=True)
    purge_after = Column(DateTime(timezone=True), nullable=True)

    legal_hold = Column(Boolean, nullable=False, default=False)
    legal_hold_reason = Column(Text, nullable=True)
    legal_hold_set_by = Column(String, nullable=True)
    legal_hold_set_at = Column(DateTime(timezone=True), nullable=True)
    retention_policy_id = Column(UUID(as_uuid=True), ForeignKey("retention_policies.id", ondelete="SET NULL"), nullable=True)

    created_at = Column(DateTime(timezone=True), default=_now)
    updated_at = Column(DateTime(timezone=True), default=_now, onupdate=_now)

    versions = relationship(
        "DocumentVersion",
        back_populates="document",
        cascade="all, delete-orphan",
        foreign_keys="DocumentVersion.document_id",
    )
    # selectin (not the default lazy="select") so listing many documents at
    # once — list_documents/search_documents/recycle-bin — batches a single
    # extra query for every current_version instead of one per row.
    current_version = relationship(
        "DocumentVersion", foreign_keys=[current_version_id], post_update=True, lazy="selectin"
    )
    owner = relationship("User", foreign_keys=[owner_id])

    @property
    def owner_email(self) -> str | None:
        # Denormalized onto DocumentOut (from_attributes picks this up like any
        # other attribute) so the frontend doesn't need a second round-trip to
        # display the owner — mirrors CheckoutStatusOut.checked_out_by_email.
        return self.owner.email if self.owner else None

    @property
    def current_version_mime_type(self) -> str | None:
        # Denormalized onto DocumentOut so the document list can show a
        # file-type icon without an N+1 fetch per row — same reasoning as
        # owner_email above.
        return self.current_version.mime_type if self.current_version else None


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    __table_args__ = (UniqueConstraint("document_id", "version_number", name="uq_document_version_number"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False)
    file_path = Column(String, nullable=False)
    # The name it was uploaded with (file_path is where the bytes are, and
    # for content-addressed files says nothing about the name).
    filename = Column(String, nullable=True)
    mime_type = Column(String, nullable=False)
    checksum = Column(String(64), nullable=False)
    size_bytes = Column(BigInteger, nullable=False)
    changelog_note = Column(Text, nullable=True)
    created_by = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_now)

    # Populated by app.services.text_extraction in a BackgroundTask after upload.
    content_text = Column(Text, nullable=True)
    extraction_status = Column(String(20), nullable=False, default="pending")
    # GENERATED ALWAYS column, created via raw DDL in migration 0003. Computed()
    # here doesn't re-describe the DDL (no create_all in this project) — it just
    # tells the ORM this column is server-owned and must never appear in INSERT/UPDATE.
    content_tsv = Column(
        TSVECTOR, Computed("to_tsvector('english', coalesce(content_text, ''))", persisted=True), nullable=True
    )

    # Populated by app.services.embedding_ingestion in a BackgroundTask, after
    # text extraction completes. Mirrors extraction_status's pending/done/failed
    # shape, plus "skipped" for versions with nothing extractable to embed.
    embedding_status = Column(String(20), nullable=False, default="pending")
    embedded_provider = Column(String(50), nullable=True)
    embedded_model = Column(String(100), nullable=True)

    document = relationship("Document", back_populates="versions", foreign_keys=[document_id])
    chunks = relationship(
        "DocumentChunk", back_populates="document_version", cascade="all, delete-orphan", passive_deletes=True
    )
