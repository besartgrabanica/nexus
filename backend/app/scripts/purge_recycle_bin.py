"""Host-cron script — permanently purges recycle-bin documents past their
retention window. Run via: docker compose exec backend python -m app.scripts.purge_recycle_bin

Not a background service/scheduler (deliberate — see the plan's "no Celery/
Redis" rationale for this modest-scale internal tool); invoke this on a
schedule from the host's own cron."""

import logging
import shutil
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.storage import document_dir, is_blob, remove_unreferenced_files
from app.database import SessionLocal
from app.models import Document, DocumentVersion

logger = logging.getLogger("nexus.purge_recycle_bin")


def run(db: Session | None = None) -> int:
    """db is injectable for tests (pointed at the test's own transactional
    session); the real host-cron entry point below always opens its own."""
    owns_session = db is None
    db = db or SessionLocal()
    purged = 0
    try:
        now = datetime.now(timezone.utc)
        candidates = (
            db.query(Document)
            .filter(Document.deleted_at.isnot(None), Document.legal_hold.is_(False), Document.purge_after < now)
            .all()
        )
        for document in candidates:
            file_paths = [row[0] for row in db.query(DocumentVersion.file_path).filter(DocumentVersion.document_id == document.id).all()]
            shutil.rmtree(document_dir(document.id), ignore_errors=True)  # files from before storage-by-content
            db.delete(document)  # cascades to versions/audit_events/checkouts/etc. — the document is gone for good
            db.flush()
            # Files stored by content may also belong to other documents'
            # versions; each goes only when its last user is gone.
            remove_unreferenced_files(db, [p for p in file_paths if is_blob(p)])
            purged += 1
            logger.info("Purged document %s (deleted_by=%s)", document.id, document.deleted_by)
        db.commit()
    finally:
        if owns_session:
            db.close()
    return purged


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    count = run()
    logger.info("Purge complete: %d document(s) removed", count)
