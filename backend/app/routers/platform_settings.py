from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth_deps import get_current_user
from app.database import get_db
from app.models import PlatformSetting, User

router = APIRouter(prefix="/admin/platform-settings", tags=["admin"])


def _require_administrator(current_user: User):
    if not current_user.is_administrator:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrators only")


@router.get("")
def get_platform_settings(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Reserved landing spot for future platform-level config (e.g. the
    deferred AI document-querying feature's LLM/model settings). No behavior
    is built on top of this yet — it just persists whatever is put here."""
    _require_administrator(current_user)
    settings_rows = db.query(PlatformSetting).all()
    return {row.key: row.value_json for row in settings_rows}


@router.put("")
def put_platform_settings(payload: dict, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_administrator(current_user)
    for key, value in payload.items():
        row = db.query(PlatformSetting).filter(PlatformSetting.key == key).first()
        if row:
            row.value_json = value
        else:
            db.add(PlatformSetting(key=key, value_json=value))
    db.commit()
    return payload
