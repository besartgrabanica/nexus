import secrets
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth_deps import get_root_admin, hash_api_key
from app.database import get_db
from app.models import ApiKey
from app.schemas.api_key import ApiKeyCreate, ApiKeyCreated, ApiKeyOut

# Router-level dependency (not per-endpoint) so it's impossible to add a new
# endpoint here without the root-admin-key guard. Not even a Superadmin's
# JWT satisfies this — only the env-var root key does, by design.
router = APIRouter(prefix="/admin/api-keys", tags=["admin"], dependencies=[Depends(get_root_admin)])


@router.post("", response_model=ApiKeyCreated)
def create_api_key(payload: ApiKeyCreate, db: Session = Depends(get_db)):
    raw_key = f"nexus_{secrets.token_urlsafe(32)}"
    api_key = ApiKey(name=payload.name, hashed_key=hash_api_key(raw_key), key_prefix=raw_key[:12])
    db.add(api_key)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An API key with this name already exists")
    db.refresh(api_key)
    return ApiKeyCreated(id=api_key.id, name=api_key.name, key=raw_key)


@router.get("", response_model=list[ApiKeyOut])
def list_api_keys(db: Session = Depends(get_db)):
    return db.query(ApiKey).order_by(ApiKey.name).all()


@router.delete("/{api_key_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_api_key(api_key_id: uuid.UUID, db: Session = Depends(get_db)):
    api_key = db.get(ApiKey, api_key_id)
    if not api_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")
    api_key.is_active = False
    api_key.revoked_at = datetime.now(timezone.utc)
    db.commit()
