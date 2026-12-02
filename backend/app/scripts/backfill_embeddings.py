"""Batched, resumable (re-)embedding of every document's current version
and every live wiki page.
Run via: docker compose exec backend python -m app.scripts.backfill_embeddings

Needed for two cases: (1) seeding embeddings for documents uploaded before
this feature existed, and (2) re-embedding the whole corpus after a
Superadmin switches ai.embedding_provider/ai.embedding_model in platform
settings (see app/services/embeddings/registry.py — a provider switch
changes the vector space, so it's a re-embed operation, not a config flip).

Manual invocation only — not auto-triggered from the platform_settings PUT
endpoint. Kicking off a long-running, cost-incurring, rate-limit-sensitive
job from inside a synchronous admin HTTP request is a footgun worth
avoiding; run this by hand (or your own cron) after changing providers.

Keyset-paginated (WHERE id > last_seen_id, not OFFSET) so the query stays
stable and cheap even while new versions are being inserted concurrently.
Each version is embedded and committed independently via
embed_and_store_chunks, so a crash mid-job just resumes cleanly on the next
invocation — no separate resume-state needed beyond the DB itself."""

import logging
import time

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import Document, DocumentVersion, WikiPage
from app.services.embedding_ingestion import embed_and_store_chunks
from app.services.wiki_indexing import embed_wiki_page
from app.services.embeddings import get_embedding_provider

logger = logging.getLogger("nexus.backfill_embeddings")


def run(db: Session | None = None, *, batch_size: int = 20, sleep_seconds: float = 0.0) -> int:
    """db is injectable for tests (pointed at the test's own transactional
    session); the real host-cron entry point below always opens its own.
    Returns the number of document versions plus wiki pages processed
    (embedded or marked failed)."""
    owns_session = db is None
    db = db or SessionLocal()
    processed = 0
    failed = 0
    try:
        provider = get_embedding_provider(db)
        target_provider, target_model = provider.provider_name, provider.model
        logger.info("Backfilling against target provider=%s model=%s", target_provider, target_model)

        last_seen_id = None
        while True:
            query = (
                db.query(DocumentVersion)
                .join(Document, Document.current_version_id == DocumentVersion.id)
                .filter(Document.deleted_at.is_(None))
                .filter(
                    or_(
                        DocumentVersion.embedding_status != "done",
                        DocumentVersion.embedded_provider != target_provider,
                        DocumentVersion.embedded_model != target_model,
                    )
                )
            )
            if last_seen_id is not None:
                query = query.filter(DocumentVersion.id > last_seen_id)
            batch = query.order_by(DocumentVersion.id).limit(batch_size).all()

            if not batch:
                break

            for version in batch:
                embed_and_store_chunks(version.id)
                processed += 1
                db.expire(version)
                if db.get(DocumentVersion, version.id).embedding_status == "failed":
                    failed += 1
                last_seen_id = version.id

            logger.info("Processed %d version(s) so far (%d failed)", processed, failed)
            if sleep_seconds:
                time.sleep(sleep_seconds)

        # Wiki pages: same keyset-paginated, one-commit-per-item shape.
        last_seen_id = None
        while True:
            query = (
                db.query(WikiPage)
                .filter(WikiPage.deleted_at.is_(None))
                .filter(WikiPage.embedding_status != "skipped")
                .filter(
                    or_(
                        WikiPage.embedding_status != "done",
                        WikiPage.embedded_provider != target_provider,
                        WikiPage.embedded_model != target_model,
                    )
                )
            )
            if last_seen_id is not None:
                query = query.filter(WikiPage.id > last_seen_id)
            batch = query.order_by(WikiPage.id).limit(batch_size).all()

            if not batch:
                break

            for page in batch:
                embed_wiki_page(page.id)
                processed += 1
                db.expire(page)
                if db.get(WikiPage, page.id).embedding_status == "failed":
                    failed += 1
                last_seen_id = page.id

            logger.info("Processed %d item(s) so far, wiki pages included (%d failed)", processed, failed)
            if sleep_seconds:
                time.sleep(sleep_seconds)
    finally:
        if owns_session:
            db.close()
    return processed


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    total = run()
    logger.info("Backfill complete: %d version(s) processed", total)
