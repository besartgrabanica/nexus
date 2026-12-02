import logging
import re
import uuid

from app.services.chunking import chunk_text
from app.services.embeddings import get_embedding_provider

logger = logging.getLogger("nexus.wiki_indexing")

_EMBED_BATCH_SIZE = 64

_UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
# A markdown link target — "](...)" — pointing at a wiki page or a document,
# either app-relative ("/wiki/<id>") or absolute ("https://host/wiki/<id>").
_LINK_RE = re.compile(r"\]\(\s*<?(?:https?://[^\s)/]+)?/(wiki|documents)/(" + _UUID + r")(?=[\s)>#?/])")


def extract_link_targets(content: str) -> tuple[set[uuid.UUID], set[uuid.UUID]]:
    """Returns (page_ids, document_ids) linked from a page's markdown."""
    page_ids: set[uuid.UUID] = set()
    document_ids: set[uuid.UUID] = set()
    for kind, raw_id in _LINK_RE.findall(content or ""):
        (page_ids if kind == "wiki" else document_ids).add(uuid.UUID(raw_id))
    return page_ids, document_ids


def sync_page_links(db, page) -> None:
    """Rebuilds the page's outgoing WikiPageLink rows from its current
    content. Targets that don't exist (typo'd or hard-deleted ids) and
    self-links are skipped. Caller commits."""
    from app.models import Document, WikiPage, WikiPageLink

    page_ids, document_ids = extract_link_targets(page.content)
    page_ids.discard(page.id)

    db.query(WikiPageLink).filter(WikiPageLink.source_page_id == page.id).delete(synchronize_session=False)

    if page_ids:
        existing = {row[0] for row in db.query(WikiPage.id).filter(WikiPage.id.in_(page_ids)).all()}
        for target_id in existing:
            db.add(WikiPageLink(source_page_id=page.id, target_page_id=target_id))
    if document_ids:
        existing = {row[0] for row in db.query(Document.id).filter(Document.id.in_(document_ids)).all()}
        for target_id in existing:
            db.add(WikiPageLink(source_page_id=page.id, target_document_id=target_id))


def page_embedding_text(page) -> str:
    return f"{page.title}\n\n{page.content or ''}".strip()


def embed_wiki_page(page_id: uuid.UUID) -> None:
    """Entry point for a FastAPI BackgroundTask (and the backfill script).
    Same contract as embedding_ingestion.embed_and_store_chunks: opens its
    own session, never raises, and records the outcome on the row."""
    from app.database import SessionLocal
    from app.models import WikiPage

    db = SessionLocal()
    try:
        page = db.get(WikiPage, page_id)
        if page is None:
            return
        try:
            _embed_page(db, page)
        except Exception:
            logger.exception("Embedding failed for wiki page %s", page_id)
            db.rollback()
            page = db.get(WikiPage, page_id)
            if page is not None:
                page.embedding_status = "failed"
                db.commit()
    finally:
        db.close()


def _embed_page(db, page) -> None:
    from app.models import WikiPageChunk

    chunks = chunk_text(page_embedding_text(page))
    if not chunks:
        db.query(WikiPageChunk).filter(WikiPageChunk.page_id == page.id).delete()
        page.embedding_status = "skipped"
        db.commit()
        return

    provider = get_embedding_provider(db)
    vectors: list[list[float]] = []
    for i in range(0, len(chunks), _EMBED_BATCH_SIZE):
        batch = chunks[i : i + _EMBED_BATCH_SIZE]
        result = provider.embed([c.content for c in batch], input_type="document")
        vectors.extend(result.vectors)

    db.query(WikiPageChunk).filter(WikiPageChunk.page_id == page.id).delete()
    for chunk, vector in zip(chunks, vectors):
        db.add(
            WikiPageChunk(
                page_id=page.id,
                chunk_index=chunk.index,
                content=chunk.content,
                embedding_provider=provider.provider_name,
                embedding_model=provider.model,
                embedding=vector,
            )
        )

    page.embedding_status = "done"
    page.embedded_provider = provider.provider_name
    page.embedded_model = provider.model
    db.commit()
