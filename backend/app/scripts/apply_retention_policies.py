"""Host-cron script — applies retention_policies auto-transitions (retire to
archived, then move to the recycle bin) to documents that haven't had a
manual status change. Run via:
docker compose exec backend python -m app.scripts.apply_retention_policies

Skips anything under legal hold, unconditionally (see app.core.retention).
"""

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.retention import recycle_bin_retention_days
from app.database import SessionLocal
from app.models import Document, DocumentStatus, RetentionPolicy

logger = logging.getLogger("nexus.apply_retention_policies")


def _resolve_policy(policies_by_id, policies_by_dept, policies_by_project, global_policy, document: Document):
    if document.retention_policy_id:
        return policies_by_id.get(document.retention_policy_id)
    if document.department_id and document.department_id in policies_by_dept:
        return policies_by_dept[document.department_id]
    if document.project_id and document.project_id in policies_by_project:
        return policies_by_project[document.project_id]
    return global_policy


def run(db: Session | None = None) -> tuple[int, int]:
    """db is injectable for tests; the real host-cron entry point below
    always opens its own (see purge_recycle_bin.run for the same pattern)."""
    owns_session = db is None
    db = db or SessionLocal()
    retired = 0
    recycled = 0
    try:
        policies = db.query(RetentionPolicy).all()
        policies_by_id = {p.id: p for p in policies}
        policies_by_dept = {p.department_id: p for p in policies if p.department_id}
        policies_by_project = {p.project_id: p for p in policies if p.project_id}
        global_policy = next((p for p in policies if p.department_id is None and p.project_id is None), None)

        now = datetime.now(timezone.utc)
        documents = db.query(Document).filter(Document.deleted_at.is_(None), Document.legal_hold.is_(False)).all()

        for document in documents:
            policy = _resolve_policy(policies_by_id, policies_by_dept, policies_by_project, global_policy, document)
            if policy is None:
                continue

            if (
                policy.retire_after_days is not None
                and document.status != DocumentStatus.archived
                and now - document.created_at >= timedelta(days=policy.retire_after_days)
            ):
                document.status = DocumentStatus.archived
                retired += 1
                logger.info("Retention: retired document %s per policy %s", document.id, policy.id)

            if (
                policy.delete_after_days is not None
                and document.status == DocumentStatus.archived
                and now - document.updated_at >= timedelta(days=policy.delete_after_days)
            ):
                document.deleted_at = now
                document.deleted_by = f"retention-policy:{policy.id}"
                document.purge_after = now + timedelta(days=recycle_bin_retention_days(db))
                recycled += 1
                logger.info("Retention: moved document %s to recycle bin per policy %s", document.id, policy.id)

        db.commit()
    finally:
        if owns_session:
            db.close()
    return retired, recycled


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    retired_count, recycled_count = run()
    logger.info("Retention sweep complete: %d retired, %d moved to recycle bin", retired_count, recycled_count)
