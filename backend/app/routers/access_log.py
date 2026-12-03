from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.auth_deps import require_administrator_or_auditor
from app.database import get_db
from app.models import AccessEvent
from app.schemas.access_event import AccessEventOut

router = APIRouter(prefix="/api/access-log", tags=["access-log"])


@router.get("", response_model=list[AccessEventOut], dependencies=[Depends(require_administrator_or_auditor)])
def list_access_events(
    event_type: str | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    query = db.query(AccessEvent)
    if event_type:
        query = query.filter(AccessEvent.event_type == event_type)
    return query.order_by(AccessEvent.created_at.desc(), AccessEvent.id).offset(offset).limit(limit).all()
