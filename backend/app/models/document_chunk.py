import uuid
from datetime import datetime, timezone

from pgvector.sqlalchemy import Vector
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class DocumentChunk(Base):
    """A chunk of a single DocumentVersion's extracted content_text, embedded
    for semantic retrieval. Exactly one active chunk set per version — a
    re-embed (new version, or a provider-switch backfill) deletes and
    reinserts rather than versioning chunks, which is what keeps ingestion
    idempotent and the backfill job trivially resumable."""

    __tablename__ = "document_chunks"
    __table_args__ = (UniqueConstraint("document_version_id", "chunk_index", name="uq_document_chunk_version_index"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_version_id = Column(
        UUID(as_uuid=True), ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chunk_index = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    char_start = Column(Integer, nullable=True)
    char_end = Column(Integer, nullable=True)
    token_count = Column(Integer, nullable=True)

    embedding_provider = Column(String(50), nullable=False)
    embedding_model = Column(String(100), nullable=False)
    # 1024-dim shared target across providers, see app/services/embeddings/.
    embedding = Column(Vector(1024), nullable=False)

    created_at = Column(DateTime(timezone=True), default=_now)

    document_version = relationship("DocumentVersion", back_populates="chunks", foreign_keys=[document_version_id])
