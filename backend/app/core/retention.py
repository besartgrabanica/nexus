from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Document, PlatformSetting

DEFAULT_RECYCLE_BIN_RETENTION_DAYS = 30


def assert_not_on_legal_hold(document: Document) -> None:
    """The ONE place in the system where the standard 'superadmin/service
    always bypasses checks' rule does not apply. Legal hold must block
    deletion unconditionally — call this before any RBAC bypass logic runs,
    for every deletion path (manual delete_document, the purge_recycle_bin
    script, and the retention auto-archival script)."""
    if document.legal_hold:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Document is under legal hold and cannot be deleted or purged, regardless of role.",
        )


def recycle_bin_retention_days(db: Session) -> int:
    setting = db.query(PlatformSetting).filter(PlatformSetting.key == "recycle_bin_retention_days").first()
    if setting and isinstance(setting.value_json, (int, float)):
        return int(setting.value_json)
    return DEFAULT_RECYCLE_BIN_RETENTION_DAYS
