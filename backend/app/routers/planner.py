import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import false, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_principal
from app.core.permissions import Scope, check_access, check_document_access, list_accessible_scope_ids
from app.database import get_db
from app.models import Document, GrantRole, PlannerTask, PlannerTaskAssignee, PlannerTaskDocument, Team, User
from app.schemas.planner import (
    PlannerTaskAssigneeCreate,
    PlannerTaskAssigneeOut,
    PlannerTaskAssigneeUpdate,
    PlannerTaskCreate,
    PlannerTaskDocumentCreate,
    PlannerTaskDocumentOut,
    PlannerTaskOut,
    PlannerTaskUpdate,
)

router = APIRouter(prefix="/api/planner", tags=["planner"])


def _task_scope(task: PlannerTask) -> Scope:
    return Scope(department_id=task.department_id, project_id=task.project_id, division_id=task.division_id)


def _get_task_or_404(db: Session, task_id: uuid.UUID) -> PlannerTask:
    task = db.get(PlannerTask, task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    return task


def _get_document_or_404(db: Session, document_id: uuid.UUID) -> Document:
    document = db.get(Document, document_id)
    if not document:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return document


def _ancestor_ids(db: Session, task: PlannerTask) -> set[uuid.UUID]:
    ids: set[uuid.UUID] = set()
    current = task
    while current.parent_task_id is not None:
        ids.add(current.parent_task_id)
        current = db.get(PlannerTask, current.parent_task_id)
        if current is None:
            break
    return ids


@router.post("/tasks", response_model=PlannerTaskOut)
def create_task(payload: PlannerTaskCreate, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    scope = Scope(department_id=payload.department_id, project_id=payload.project_id, division_id=payload.division_id)
    check_access(db, principal, GrantRole.uploader, scope)

    if payload.parent_task_id is not None:
        parent = _get_task_or_404(db, payload.parent_task_id)
        if (parent.department_id, parent.project_id, parent.division_id) != (
            payload.department_id,
            payload.project_id,
            payload.division_id,
        ):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Parent task must be in the same scope")

    documents = []
    for document_id in payload.document_ids:
        document = _get_document_or_404(db, document_id)
        check_document_access(db, principal, GrantRole.viewer, document)
        documents.append(document)

    for assignee in payload.assignees:
        if assignee.user_id is not None and not db.get(User, assignee.user_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        if assignee.team_id is not None and not db.get(Team, assignee.team_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found")

    creator_id = principal.user.id if principal.user is not None else None
    if creator_id is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Planner tasks require a human user")

    task = PlannerTask(
        title=payload.title,
        description=payload.description,
        task_type=payload.task_type,
        status=payload.status,
        parent_task_id=payload.parent_task_id,
        department_id=payload.department_id,
        project_id=payload.project_id,
        division_id=payload.division_id,
        start_date=payload.start_date,
        due_date=payload.due_date,
        created_by=creator_id,
    )
    db.add(task)
    db.flush()

    for document in documents:
        db.add(PlannerTaskDocument(task_id=task.id, document_id=document.id, added_by=creator_id))
    for assignee in payload.assignees:
        db.add(
            PlannerTaskAssignee(
                task_id=task.id,
                user_id=assignee.user_id,
                team_id=assignee.team_id,
                raci_role=assignee.raci_role,
                added_by=creator_id,
            )
        )

    db.commit()
    db.refresh(task)
    return task


@router.get("/tasks", response_model=list[PlannerTaskOut])
def list_tasks(
    department_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    division_id: uuid.UUID | None = None,
    parent_task_id: uuid.UUID | None = None,
    root_only: bool = False,
    status_filter: str | None = Query(None, alias="status"),
    assignee_user_id: uuid.UUID | None = None,
    document_id: uuid.UUID | None = None,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    query = db.query(PlannerTask)
    if root_only:
        query = query.filter(PlannerTask.parent_task_id.is_(None))
    elif parent_task_id is not None:
        query = query.filter(PlannerTask.parent_task_id == parent_task_id)
    if department_id:
        query = query.filter(PlannerTask.department_id == department_id)
    if project_id:
        query = query.filter(PlannerTask.project_id == project_id)
    if division_id:
        query = query.filter(PlannerTask.division_id == division_id)
    if status_filter:
        query = query.filter(PlannerTask.status == status_filter)
    if assignee_user_id:
        query = query.join(PlannerTaskAssignee).filter(PlannerTaskAssignee.user_id == assignee_user_id)
    if document_id:
        query = query.join(PlannerTaskDocument).filter(PlannerTaskDocument.document_id == document_id)

    accessible = list_accessible_scope_ids(db, principal, GrantRole.viewer)
    if accessible is not None:
        department_ids, project_ids, division_ids = accessible
        query = query.filter(
            or_(
                PlannerTask.department_id.in_(department_ids) if department_ids else false(),
                PlannerTask.project_id.in_(project_ids) if project_ids else false(),
                PlannerTask.division_id.in_(division_ids) if division_ids else false(),
            )
        )

    return query.order_by(PlannerTask.created_at).all()


@router.get("/tasks/{task_id}", response_model=PlannerTaskOut)
def get_task(task_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    task = _get_task_or_404(db, task_id)
    check_access(db, principal, GrantRole.viewer, _task_scope(task))
    return task


@router.patch("/tasks/{task_id}", response_model=PlannerTaskOut)
def update_task(
    task_id: uuid.UUID, payload: PlannerTaskUpdate, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    task = _get_task_or_404(db, task_id)
    check_access(db, principal, GrantRole.editor, _task_scope(task))

    if payload.title is not None:
        task.title = payload.title
    if payload.description is not None:
        task.description = payload.description
    if payload.task_type is not None:
        task.task_type = payload.task_type
    if payload.status is not None:
        task.status = payload.status

    if payload.clear_start_date:
        task.start_date = None
    elif payload.start_date is not None:
        task.start_date = payload.start_date
    if payload.clear_due_date:
        task.due_date = None
    elif payload.due_date is not None:
        task.due_date = payload.due_date

    if payload.move_to_root:
        task.parent_task_id = None
    elif payload.parent_task_id is not None:
        if payload.parent_task_id == task.id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A task cannot be its own parent")
        new_parent = _get_task_or_404(db, payload.parent_task_id)
        if (new_parent.department_id, new_parent.project_id, new_parent.division_id) != (
            task.department_id,
            task.project_id,
            task.division_id,
        ):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot move a task to a different scope")
        if task.id in _ancestor_ids(db, new_parent) or new_parent.id == task.id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot move a task into its own descendant")
        task.parent_task_id = new_parent.id

    db.commit()
    db.refresh(task)
    return task


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    task = _get_task_or_404(db, task_id)
    check_access(db, principal, GrantRole.editor, _task_scope(task))
    db.delete(task)
    db.commit()


@router.get("/tasks/{task_id}/documents", response_model=list[PlannerTaskDocumentOut])
def list_task_documents(task_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    task = _get_task_or_404(db, task_id)
    check_access(db, principal, GrantRole.viewer, _task_scope(task))
    return db.query(PlannerTaskDocument).filter(PlannerTaskDocument.task_id == task_id).order_by(PlannerTaskDocument.created_at).all()


@router.post("/tasks/{task_id}/documents", response_model=PlannerTaskDocumentOut)
def add_task_document(
    task_id: uuid.UUID,
    payload: PlannerTaskDocumentCreate,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    task = _get_task_or_404(db, task_id)
    check_access(db, principal, GrantRole.editor, _task_scope(task))
    document = _get_document_or_404(db, payload.document_id)
    check_document_access(db, principal, GrantRole.viewer, document)

    added_by = principal.user.id if principal.user is not None else None
    if added_by is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Linking documents requires a human user")

    task_document = PlannerTaskDocument(task_id=task_id, document_id=document.id, added_by=added_by)
    db.add(task_document)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This document is already attached to the task")
    db.refresh(task_document)
    return task_document


@router.delete("/tasks/{task_id}/documents/{task_document_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_task_document(
    task_id: uuid.UUID, task_document_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    task = _get_task_or_404(db, task_id)
    check_access(db, principal, GrantRole.editor, _task_scope(task))
    task_document = db.get(PlannerTaskDocument, task_document_id)
    if task_document is None or task_document.task_id != task_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task document not found")
    db.delete(task_document)
    db.commit()


@router.get("/tasks/{task_id}/assignees", response_model=list[PlannerTaskAssigneeOut])
def list_task_assignees(task_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    task = _get_task_or_404(db, task_id)
    check_access(db, principal, GrantRole.viewer, _task_scope(task))
    return (
        db.query(PlannerTaskAssignee)
        .filter(PlannerTaskAssignee.task_id == task_id)
        .order_by(PlannerTaskAssignee.created_at)
        .all()
    )


@router.post("/tasks/{task_id}/assignees", response_model=PlannerTaskAssigneeOut)
def add_task_assignee(
    task_id: uuid.UUID,
    payload: PlannerTaskAssigneeCreate,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    task = _get_task_or_404(db, task_id)
    check_access(db, principal, GrantRole.editor, _task_scope(task))

    if payload.user_id is not None and not db.get(User, payload.user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if payload.team_id is not None and not db.get(Team, payload.team_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found")

    added_by = principal.user.id if principal.user is not None else None
    if added_by is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Adding assignees requires a human user")

    assignee = PlannerTaskAssignee(
        task_id=task_id, user_id=payload.user_id, team_id=payload.team_id, raci_role=payload.raci_role, added_by=added_by
    )
    db.add(assignee)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Already assigned to this task")
    db.refresh(assignee)
    return assignee


@router.patch("/tasks/{task_id}/assignees/{assignee_id}", response_model=PlannerTaskAssigneeOut)
def update_task_assignee(
    task_id: uuid.UUID,
    assignee_id: uuid.UUID,
    payload: PlannerTaskAssigneeUpdate,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    task = _get_task_or_404(db, task_id)
    check_access(db, principal, GrantRole.editor, _task_scope(task))
    assignee = db.get(PlannerTaskAssignee, assignee_id)
    if assignee is None or assignee.task_id != task_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task assignee not found")
    assignee.raci_role = payload.raci_role
    db.commit()
    db.refresh(assignee)
    return assignee


@router.delete("/tasks/{task_id}/assignees/{assignee_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_task_assignee(
    task_id: uuid.UUID, assignee_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    task = _get_task_or_404(db, task_id)
    check_access(db, principal, GrantRole.editor, _task_scope(task))
    assignee = db.get(PlannerTaskAssignee, assignee_id)
    if assignee is None or assignee.task_id != task_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task assignee not found")
    db.delete(assignee)
    db.commit()
