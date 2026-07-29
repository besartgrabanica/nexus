import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_principal
from app.core.permissions import Scope, check_access
from app.database import get_db
from app.models import Document, Folder, GrantRole, Subscription
from app.schemas.subscription import SubscriptionCreate, SubscriptionOut

router = APIRouter(prefix="/api/subscriptions", tags=["subscriptions"])


@router.post("", response_model=SubscriptionOut)
def create_subscription(payload: SubscriptionCreate, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    if principal.user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Subscriptions require a human user")

    if payload.document_id is not None:
        document = db.get(Document, payload.document_id)
        if document is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        scope = Scope(department_id=document.department_id, project_id=document.project_id, division_id=document.division_id)
    else:
        folder = db.get(Folder, payload.folder_id)
        if folder is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Folder not found")
        scope = Scope(department_id=folder.department_id, project_id=folder.project_id, division_id=folder.division_id)
    check_access(db, principal, GrantRole.viewer, scope)

    subscription = Subscription(
        user_id=principal.user.id, document_id=payload.document_id, folder_id=payload.folder_id, event_types=payload.event_types
    )
    db.add(subscription)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Already subscribed")
    db.refresh(subscription)
    return subscription


@router.get("/mine", response_model=list[SubscriptionOut])
def list_my_subscriptions(principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    if principal.user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Subscriptions require a human user")
    return db.query(Subscription).filter(Subscription.user_id == principal.user.id).all()


@router.delete("/{subscription_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_subscription(subscription_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    subscription = db.get(Subscription, subscription_id)
    if subscription is None:
        return
    if principal.user is None or subscription.user_id != principal.user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only remove your own subscriptions")
    db.delete(subscription)
    db.commit()
