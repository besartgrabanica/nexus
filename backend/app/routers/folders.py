import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import false, or_
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_principal
from app.core.permissions import Scope, check_access, list_accessible_scope_ids
from app.database import get_db
from app.models import Document, Folder, GrantRole
from app.schemas.folder import FolderBreadcrumbEntry, FolderCreate, FolderOut, FolderUpdate

router = APIRouter(prefix="/api/folders", tags=["folders"])


def _folder_scope(folder: Folder) -> Scope:
    return Scope(department_id=folder.department_id, project_id=folder.project_id, division_id=folder.division_id)


def _get_folder_or_404(db: Session, folder_id: uuid.UUID) -> Folder:
    folder = db.get(Folder, folder_id)
    if not folder:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Folder not found")
    return folder


def _ancestor_ids(db: Session, folder: Folder) -> set[uuid.UUID]:
    ids: set[uuid.UUID] = set()
    current = folder
    while current.parent_folder_id is not None:
        ids.add(current.parent_folder_id)
        current = db.get(Folder, current.parent_folder_id)
        if current is None:
            break
    return ids


@router.post("", response_model=FolderOut)
def create_folder(payload: FolderCreate, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    scope = Scope(department_id=payload.department_id, project_id=payload.project_id, division_id=payload.division_id)
    check_access(db, principal, GrantRole.uploader, scope)

    parent = None
    if payload.parent_folder_id is not None:
        parent = _get_folder_or_404(db, payload.parent_folder_id)
        if (parent.department_id, parent.project_id, parent.division_id) != (
            payload.department_id,
            payload.project_id,
            payload.division_id,
        ):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Parent folder must be in the same scope")

    sibling = (
        db.query(Folder)
        .filter(
            Folder.parent_folder_id == payload.parent_folder_id,
            Folder.department_id == payload.department_id,
            Folder.project_id == payload.project_id,
            Folder.division_id == payload.division_id,
            Folder.name == payload.name,
        )
        .first()
    )
    if sibling:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A folder with this name already exists here")

    folder = Folder(
        name=payload.name,
        parent_folder_id=payload.parent_folder_id,
        department_id=payload.department_id,
        project_id=payload.project_id,
        division_id=payload.division_id,
    )
    db.add(folder)
    db.commit()
    db.refresh(folder)
    return folder


@router.get("", response_model=list[FolderOut])
def list_folders(
    department_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    division_id: uuid.UUID | None = None,
    parent_folder_id: uuid.UUID | None = None,
    root_only: bool = False,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    query = db.query(Folder)
    if root_only:
        query = query.filter(Folder.parent_folder_id.is_(None))
    elif parent_folder_id is not None:
        query = query.filter(Folder.parent_folder_id == parent_folder_id)
    if department_id:
        query = query.filter(Folder.department_id == department_id)
    if project_id:
        query = query.filter(Folder.project_id == project_id)
    if division_id:
        query = query.filter(Folder.division_id == division_id)

    accessible = list_accessible_scope_ids(db, principal, GrantRole.viewer)
    if accessible is not None:
        department_ids, project_ids, division_ids = accessible
        query = query.filter(
            or_(
                Folder.department_id.in_(department_ids) if department_ids else false(),
                Folder.project_id.in_(project_ids) if project_ids else false(),
                Folder.division_id.in_(division_ids) if division_ids else false(),
            )
        )

    return query.order_by(Folder.name).all()


@router.get("/{folder_id}", response_model=FolderOut)
def get_folder(folder_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    folder = _get_folder_or_404(db, folder_id)
    check_access(db, principal, GrantRole.viewer, _folder_scope(folder))
    return folder


@router.get("/{folder_id}/breadcrumb", response_model=list[FolderBreadcrumbEntry])
def get_breadcrumb(folder_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    folder = _get_folder_or_404(db, folder_id)
    check_access(db, principal, GrantRole.viewer, _folder_scope(folder))

    trail = [FolderBreadcrumbEntry(id=folder.id, name=folder.name)]
    current = folder
    while current.parent_folder_id is not None:
        current = db.get(Folder, current.parent_folder_id)
        if current is None:
            break
        trail.append(FolderBreadcrumbEntry(id=current.id, name=current.name))
    trail.reverse()
    return trail


@router.patch("/{folder_id}", response_model=FolderOut)
def update_folder(
    folder_id: uuid.UUID, payload: FolderUpdate, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    folder = _get_folder_or_404(db, folder_id)
    check_access(db, principal, GrantRole.editor, _folder_scope(folder))

    if payload.name is not None:
        folder.name = payload.name

    if payload.move_to_root:
        folder.parent_folder_id = None
    elif payload.parent_folder_id is not None:
        if payload.parent_folder_id == folder.id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A folder cannot be its own parent")
        new_parent = _get_folder_or_404(db, payload.parent_folder_id)
        if (new_parent.department_id, new_parent.project_id, new_parent.division_id) != (
            folder.department_id,
            folder.project_id,
            folder.division_id,
        ):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot move a folder to a different scope")
        if folder.id in _ancestor_ids(db, new_parent) or new_parent.id == folder.id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot move a folder into its own descendant")
        folder.parent_folder_id = new_parent.id

    db.commit()
    db.refresh(folder)
    return folder


@router.delete("/{folder_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_folder(
    folder_id: uuid.UUID,
    move_contents_to: uuid.UUID | None = Query(None),
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    folder = _get_folder_or_404(db, folder_id)
    check_access(db, principal, GrantRole.editor, _folder_scope(folder))

    child_folders = db.query(Folder).filter(Folder.parent_folder_id == folder.id).all()
    child_documents = db.query(Document).filter(Document.folder_id == folder.id).all()

    if child_folders or child_documents:
        if move_contents_to is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Folder is not empty; pass move_contents_to=<folder id> (the folder's own parent, e.g. from its breadcrumb, to move contents up one level) to relocate its contents first",
            )
        new_target = _get_folder_or_404(db, move_contents_to)
        if (new_target.department_id, new_target.project_id, new_target.division_id) != (
            folder.department_id,
            folder.project_id,
            folder.division_id,
        ):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="move_contents_to must be in the same scope")
        for f in child_folders:
            f.parent_folder_id = new_target.id
        for d in child_documents:
            d.folder_id = new_target.id

    db.delete(folder)
    db.commit()
