import uuid

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal
from app.core.permissions import folder_access, has_document_access
from app.models import Document, Folder, GrantRole, Subscription, User
from app.services.notifications import send_subscription_email


def _folder_ancestor_ids(db: Session, folder_id: uuid.UUID | None) -> list[uuid.UUID]:
    ids: list[uuid.UUID] = []
    current_id = folder_id
    while current_id is not None:
        ids.append(current_id)
        folder = db.get(Folder, current_id)
        if folder is None:
            break
        current_id = folder.parent_folder_id
    return ids


def notify_subscribers(
    db: Session,
    *,
    event_type: str,
    summary: str,
    document: Document | None = None,
    folder: Folder | None = None,
    actor_user_id: uuid.UUID | None = None,
    background_tasks: BackgroundTasks | None = None,
) -> None:
    """Folder subscriptions are recursive — watching a folder also notifies for
    everything beneath it, resolved here by walking the target's folder chain
    up to root and matching subscriptions at every level."""
    subs: list[Subscription] = []
    title = None
    if document is not None:
        title = document.title
        subs.extend(db.query(Subscription).filter(Subscription.document_id == document.id).all())
        ancestor_ids = _folder_ancestor_ids(db, document.folder_id)
        if ancestor_ids:
            subs.extend(db.query(Subscription).filter(Subscription.folder_id.in_(ancestor_ids)).all())
    elif folder is not None:
        title = folder.name
        ancestor_ids = _folder_ancestor_ids(db, folder.id)
        subs.extend(db.query(Subscription).filter(Subscription.folder_id.in_(ancestor_ids)).all())
    else:
        return

    seen_user_ids: set[uuid.UUID] = set()
    for sub in subs:
        if sub.user_id == actor_user_id:
            continue  # never notify the actor about their own change
        if sub.user_id in seen_user_ids:
            continue  # a user may match via both a direct and an inherited folder subscription
        if sub.event_types and event_type not in sub.event_types:
            continue
        seen_user_ids.add(sub.user_id)

        user = db.get(User, sub.user_id)
        if user is None or not user.is_active:
            continue
        # Watching something is not access to it: someone who has since
        # been shut out (folder restricted, grant removed) hears nothing.
        watcher = Principal(user=user)
        if document is not None:
            if not has_document_access(db, watcher, GrantRole.reader, document):
                continue
        elif folder_access(db, watcher, folder) is None:
            continue
        subject = f'"{title}" — {event_type.replace("_", " ")}'
        if background_tasks is not None:
            background_tasks.add_task(send_subscription_email, user.email, subject, summary)
        else:
            send_subscription_email(user.email, subject, summary)
