import logging
import uuid

from app.services.chunking import chunk_text
from app.services.embeddings import get_embedding_provider

logger = logging.getLogger("nexus.embedding_ingestion")

_EMBED_BATCH_SIZE = 64


def embed_and_store_chunks(version_id: uuid.UUID) -> None:
    """Entry point for a FastAPI BackgroundTask. Opens its own DB session —
    the request-scoped session is already closed by the time this runs.
    Mirrors app.services.text_extraction.extract_and_store's pattern: never
    raises out of the task, and treats "nothing to embed" as a normal,
    non-error outcome (embedding_status='skipped')."""
    from app.database import SessionLocal
    from app.models import DocumentVersion

    db = SessionLocal()
    try:
        version = db.get(DocumentVersion, version_id)
        if version is None:
            return
        if not version.content_text or version.extraction_status != "done":
            version.embedding_status = "skipped"
            db.commit()
            return

        try:
            _embed_version(db, version)
        except Exception:
            logger.exception("Embedding failed for version %s", version_id)
            db.rollback()
            version = db.get(DocumentVersion, version_id)
            if version is not None:
                version.embedding_status = "failed"
                db.commit()
    finally:
        db.close()


def _embed_version(db, version) -> None:
    from app.models import DocumentChunk

    chunks = chunk_text(version.content_text)
    if not chunks:
        version.embedding_status = "skipped"
        db.commit()
        return

    provider = get_embedding_provider(db)
    vectors: list[list[float]] = []
    for i in range(0, len(chunks), _EMBED_BATCH_SIZE):
        batch = chunks[i : i + _EMBED_BATCH_SIZE]
        result = provider.embed([c.content for c in batch], input_type="document")
        vectors.extend(result.vectors)

    # Replace-not-append: exactly one active chunk set per version. This is
    # what makes both the upload-time hook and the provider-switch backfill
    # idempotent/resumable — see app/scripts/backfill_embeddings.py.
    db.query(DocumentChunk).filter(DocumentChunk.document_version_id == version.id).delete()
    for chunk, vector in zip(chunks, vectors):
        db.add(
            DocumentChunk(
                document_version_id=version.id,
                chunk_index=chunk.index,
                content=chunk.content,
                char_start=chunk.char_start,
                char_end=chunk.char_end,
                embedding_provider=provider.provider_name,
                embedding_model=provider.model,
                embedding=vector,
            )
        )

    version.embedding_status = "done"
    version.embedded_provider = provider.provider_name
    version.embedded_model = provider.model
    db.commit()
