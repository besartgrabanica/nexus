import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_principal
from app.core.permissions import check_document_access, check_thread_access, filter_threads_by_access
from app.database import get_db
from app.models import (
    Document,
    GrantRole,
    Team,
    TeamMembership,
    Thread,
    ThreadDocument,
    ThreadMessage,
    ThreadMessageMention,
    ThreadParticipant,
    ThreadParticipantReason,
    User,
)
from app.schemas.thread import (
    ThreadCreate,
    ThreadDocumentCreate,
    ThreadDocumentOut,
    ThreadMessageCreate,
    ThreadMessageOut,
    ThreadOut,
    ThreadParticipantCreate,
    ThreadParticipantOut,
    ThreadUpdate,
)
from app.services.audit import record_event
from app.services.notifications import send_thread_mention_email

router = APIRouter(prefix="/api/threads", tags=["threads"])


def _get_thread_or_404(db: Session, thread_id: uuid.UUID) -> Thread:
    thread = db.get(Thread, thread_id)
    if not thread:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Thread not found")
    return thread


def _get_document_or_404(db: Session, document_id: uuid.UUID) -> Document:
    document = db.get(Document, document_id)
    if not document:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return document


def _can_manage_thread(principal: Principal, thread: Thread) -> bool:
    return principal.user is not None and thread.created_by == principal.user.id


def _require_manage(principal: Principal, thread: Thread) -> None:
    if not _can_manage_thread(principal, thread):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Only the thread's creator can do this"
        )


def _ensure_participant(
    db: Session, thread_id: uuid.UUID, *, user_id=None, team_id=None, added_by, reason: ThreadParticipantReason
) -> None:
    """Pre-check-then-insert — avoids relying on the partial unique index's
    IntegrityError for the common "already a participant" case, which is
    expected rather than exceptional when auto-adding mentioned people."""
    query = db.query(ThreadParticipant.id).filter(ThreadParticipant.thread_id == thread_id)
    query = query.filter(ThreadParticipant.user_id == user_id) if user_id is not None else query.filter(
        ThreadParticipant.team_id == team_id
    )
    if query.first() is not None:
        return
    db.add(ThreadParticipant(thread_id=thread_id, user_id=user_id, team_id=team_id, added_by=added_by, added_reason=reason))


@router.post("", response_model=ThreadOut)
def create_thread(
    payload: ThreadCreate, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    if principal.user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Threads require a human user")

    documents = []
    for document_id in payload.document_ids:
        document = _get_document_or_404(db, document_id)
        check_document_access(db, principal, GrantRole.reader, document)
        documents.append(document)

    for user_id in payload.participant_user_ids:
        if not db.get(User, user_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    for team_id in payload.participant_team_ids:
        if not db.get(Team, team_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found")

    thread = Thread(title=payload.title, description=payload.description, created_by=principal.user.id)
    db.add(thread)
    db.flush()

    for document in documents:
        db.add(ThreadDocument(thread_id=thread.id, document_id=document.id, added_by=principal.user.id))

    # The creator is always an explicit participant — otherwise, in
    # invite_only mode, they could lose access to a thread they just made.
    _ensure_participant(
        db, thread.id, user_id=principal.user.id, added_by=principal.user.id, reason=ThreadParticipantReason.invited
    )
    for user_id in payload.participant_user_ids:
        _ensure_participant(db, thread.id, user_id=user_id, added_by=principal.user.id, reason=ThreadParticipantReason.invited)
    for team_id in payload.participant_team_ids:
        _ensure_participant(db, thread.id, team_id=team_id, added_by=principal.user.id, reason=ThreadParticipantReason.invited)

    db.commit()
    db.refresh(thread)
    return thread


@router.get("", response_model=list[ThreadOut])
def list_threads(principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    query = filter_threads_by_access(db.query(Thread), principal, db)
    return query.order_by(Thread.created_at.desc()).all()


@router.get("/{thread_id}", response_model=ThreadOut)
def get_thread(thread_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    thread = _get_thread_or_404(db, thread_id)
    check_thread_access(db, principal, thread)
    return thread


@router.patch("/{thread_id}", response_model=ThreadOut)
def update_thread(
    thread_id: uuid.UUID, payload: ThreadUpdate, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    thread = _get_thread_or_404(db, thread_id)
    check_thread_access(db, principal, thread, write=True)
    _require_manage(principal, thread)
    if payload.title is not None:
        thread.title = payload.title
    if payload.description is not None:
        thread.description = payload.description
    db.commit()
    db.refresh(thread)
    return thread


@router.post("/{thread_id}/documents", response_model=ThreadDocumentOut)
def add_thread_document(
    thread_id: uuid.UUID,
    payload: ThreadDocumentCreate,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    thread = _get_thread_or_404(db, thread_id)
    check_thread_access(db, principal, thread, write=True)
    _require_manage(principal, thread)
    document = _get_document_or_404(db, payload.document_id)
    check_document_access(db, principal, GrantRole.reader, document)

    thread_document = ThreadDocument(thread_id=thread_id, document_id=document.id, added_by=principal.user.id)
    db.add(thread_document)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This document is already attached to the thread")
    db.refresh(thread_document)
    return thread_document


@router.delete("/{thread_id}/documents/{thread_document_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_thread_document(
    thread_id: uuid.UUID, thread_document_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    thread = _get_thread_or_404(db, thread_id)
    check_thread_access(db, principal, thread, write=True)
    _require_manage(principal, thread)
    thread_document = db.get(ThreadDocument, thread_document_id)
    if thread_document is None or thread_document.thread_id != thread_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Thread document not found")
    if len(thread.documents) <= 1:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A thread must have at least one document")
    db.delete(thread_document)
    db.commit()


@router.get("/{thread_id}/participants", response_model=list[ThreadParticipantOut])
def list_thread_participants(thread_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    thread = _get_thread_or_404(db, thread_id)
    check_thread_access(db, principal, thread)
    return db.query(ThreadParticipant).filter(ThreadParticipant.thread_id == thread_id).order_by(ThreadParticipant.created_at).all()


@router.post("/{thread_id}/participants", response_model=ThreadParticipantOut)
def add_thread_participant(
    thread_id: uuid.UUID,
    payload: ThreadParticipantCreate,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    thread = _get_thread_or_404(db, thread_id)
    check_thread_access(db, principal, thread, write=True)
    if principal.user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Adding participants requires a human user")

    if payload.user_id is not None and not db.get(User, payload.user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if payload.team_id is not None and not db.get(Team, payload.team_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found")

    participant = ThreadParticipant(
        thread_id=thread_id, user_id=payload.user_id, team_id=payload.team_id, added_by=principal.user.id,
        added_reason=ThreadParticipantReason.invited,
    )
    db.add(participant)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Already a participant of this thread")
    db.refresh(participant)
    return participant


@router.delete("/{thread_id}/participants/{participant_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_thread_participant(
    thread_id: uuid.UUID, participant_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    thread = _get_thread_or_404(db, thread_id)
    check_thread_access(db, principal, thread, write=True)
    _require_manage(principal, thread)
    participant = db.get(ThreadParticipant, participant_id)
    if participant is None or participant.thread_id != thread_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Thread participant not found")
    db.delete(participant)
    db.commit()


@router.get("/{thread_id}/messages", response_model=list[ThreadMessageOut])
def list_thread_messages(
    thread_id: uuid.UUID,
    limit: int = Query(50, le=200),
    offset: int = 0,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    thread = _get_thread_or_404(db, thread_id)
    check_thread_access(db, principal, thread)
    return (
        db.query(ThreadMessage)
        .filter(ThreadMessage.thread_id == thread_id)
        .order_by(ThreadMessage.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


@router.post("/{thread_id}/messages", response_model=ThreadMessageOut)
def create_thread_message(
    thread_id: uuid.UUID,
    payload: ThreadMessageCreate,
    background_tasks: BackgroundTasks,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    thread = _get_thread_or_404(db, thread_id)
    check_thread_access(db, principal, thread, write=True)
    if principal.user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Posting messages requires a human user")

    mentioned_users = []
    for user_id in payload.mentioned_user_ids:
        user = db.get(User, user_id)
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mentioned user not found")
        mentioned_users.append(user)
    mentioned_teams = []
    for team_id in payload.mentioned_team_ids:
        team = db.get(Team, team_id)
        if not team:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mentioned team not found")
        mentioned_teams.append(team)

    message = ThreadMessage(thread_id=thread_id, author_id=principal.user.id, body=payload.body)
    db.add(message)
    db.flush()

    for user in mentioned_users:
        db.add(ThreadMessageMention(message_id=message.id, user_id=user.id))
        _ensure_participant(
            db, thread_id, user_id=user.id, added_by=principal.user.id, reason=ThreadParticipantReason.auto_mention
        )
    for team in mentioned_teams:
        db.add(ThreadMessageMention(message_id=message.id, team_id=team.id))
        _ensure_participant(
            db, thread_id, team_id=team.id, added_by=principal.user.id, reason=ThreadParticipantReason.auto_mention
        )

    db.commit()
    db.refresh(message)

    notify_emails = {user.email for user in mentioned_users}
    for team in mentioned_teams:
        member_emails = (
            db.query(User.email).join(TeamMembership, TeamMembership.user_id == User.id).filter(TeamMembership.team_id == team.id).all()
        )
        notify_emails.update(email for (email,) in member_emails)
    for email in notify_emails:
        background_tasks.add_task(send_thread_mention_email, email, thread.title, thread.id, principal.user.email)

    for thread_document in thread.documents:
        if thread_document.document is not None:
            record_event(
                db, document=thread_document.document, event_type="thread_message_posted", principal=principal,
                metadata={"thread_id": str(thread_id), "message_id": str(message.id)},
            )

    return message
