import uuid

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

from app.config import settings
from app.core.auth_deps import Principal
from app.core.permissions import page_access
from app.models import User, WikiPage, WikiPageWatch
from app.services.notifications import send_subscription_email


def page_ancestors(db: Session, page: WikiPage) -> list[WikiPage]:
    """The pages above `page`, nearest first."""
    chain: list[WikiPage] = []
    seen = {page.id}
    current = page
    while current.parent_page_id is not None and current.parent_page_id not in seen:
        current = db.get(WikiPage, current.parent_page_id)
        if current is None:
            break
        seen.add(current.id)
        chain.append(current)
    return chain


def notify_page_watchers(
    db: Session,
    *,
    page: WikiPage,
    event_type: str,
    summary: str,
    actor_user_id: uuid.UUID | None,
    background_tasks: BackgroundTasks | None = None,
) -> list[str]:
    """Tells everyone watching `page` — directly, or through a page above it
    watched "including sub-pages" — that something happened to it. Delivery
    is the same as for document/folder subscriptions (send_subscription_email).

    A watch never outlives the access it was made with: a watcher is told
    only if they can read the page right now (and, for a watch placed on a
    page above, can still read that one too). The person who made the change
    is never told. Returns the addresses notified."""
    ancestors = {ancestor.id: ancestor for ancestor in page_ancestors(db, page)}
    watches = db.query(WikiPageWatch).filter(WikiPageWatch.page_id.in_([page.id, *ancestors])).all()

    by_user: dict[uuid.UUID, list[WikiPageWatch]] = {}
    for watch in watches:
        if watch.user_id == actor_user_id:
            continue
        if watch.page_id != page.id and not watch.include_subpages:
            continue
        by_user.setdefault(watch.user_id, []).append(watch)

    subject = f'"{page.title}" — {event_type.replace("_", " ")}'
    body = f"{summary}\n\nOpen the page: {settings.FRONTEND_URL}/wiki/{page.id}"
    notified: list[str] = []
    for user_id, user_watches in by_user.items():
        user = db.get(User, user_id)
        if user is None or not user.is_active:
            continue
        principal = Principal(user=user)
        if page_access(db, principal, page) is None:
            continue
        if not any(w.page_id == page.id or page_access(db, principal, ancestors[w.page_id]) is not None for w in user_watches):
            continue
        notified.append(user.email)
        if background_tasks is not None:
            background_tasks.add_task(send_subscription_email, user.email, subject, body)
        else:
            send_subscription_email(user.email, subject, body)
    return notified
