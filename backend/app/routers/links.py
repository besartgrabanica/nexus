"""One file, many folders: showing a document in other places without
copying it. See app.models.document_link.DocumentLink for the rules."""
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, model_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_current_user
from app.core.permissions import (
    folder_access,
    Scope,
    check_container_access,
    check_document_access,
    container_access,
    document_scope,
    filter_documents_by_access,
    has_document_access,
)
from app.database import get_db
from app.models import Document, DocumentLink, DocumentVersion, Folder, GrantRole, User
from app.models.grant import ROLE_RANK
from app.routers.documents import _get_document_or_404
from app.services.access_log import describe_scope, record_access_event
from app.services.audit import record_event

router = APIRouter(prefix="/api/documents", tags=["links"])


class LinkCreate(BaseModel):
    folder_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    division_id: uuid.UUID | None = None
    max_role: GrantRole = GrantRole.reader
    can_download: bool = True

    @model_validator(mode="after")
    def _one_place(self):
        units = sum(1 for v in (self.department_id, self.project_id, self.division_id) if v is not None)
        if self.folder_id is None and units != 1:
            raise ValueError("Give a folder_id, or exactly one of department_id/project_id/division_id for a unit's top level")
        if self.folder_id is not None and units != 0:
            raise ValueError("Give either a folder_id or a unit, not both")
        if self.max_role == GrantRole.manager:
            raise ValueError("A link can pass on at most the Editor role; managing the document stays with its home")
        return self


class LinkUpdate(BaseModel):
    max_role: GrantRole | None = None
    can_download: bool | None = None

    @model_validator(mode="after")
    def _no_manager(self):
        if self.max_role == GrantRole.manager:
            raise ValueError("A link can pass on at most the Editor role; managing the document stays with its home")
        return self


class LinkOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    folder_id: uuid.UUID | None
    department_id: uuid.UUID | None
    project_id: uuid.UUID | None
    division_id: uuid.UUID | None
    place: str  # e.g. 'folder "Supplier A" in department "Purchasing"'
    max_role: GrantRole
    can_download: bool
    created_at: datetime


class DuplicateCheckIn(BaseModel):
    checksum: str  # sha256, hex


class DuplicateOut(BaseModel):
    document_id: uuid.UUID
    title: str
    version_number: int
    is_current_version: bool
    location: str
    can_link: bool  # the caller manages it, so they may place it elsewhere instead of uploading a copy


def _place(db: Session, link: DocumentLink, folder: Folder | None = None) -> str:
    unit = describe_scope(db, department_id=link.department_id, project_id=link.project_id, division_id=link.division_id)
    folder = folder or (db.get(Folder, link.folder_id) if link.folder_id is not None else None)
    return f'folder "{folder.name}" in {unit}' if folder is not None else f"top level of {unit}"


def _link_out(db: Session, link: DocumentLink) -> LinkOut:
    return LinkOut(
        id=link.id, document_id=link.document_id, folder_id=link.folder_id, department_id=link.department_id,
        project_id=link.project_id, division_id=link.division_id, place=_place(db, link), max_role=link.max_role,
        can_download=link.can_download, created_at=link.created_at,
    )


def _link_container(db: Session, link: DocumentLink) -> tuple[Scope, Folder | None]:
    scope = Scope(department_id=link.department_id, project_id=link.project_id, division_id=link.division_id)
    return scope, (db.get(Folder, link.folder_id) if link.folder_id is not None else None)


def _get_link_or_404(db: Session, document: Document, link_id: uuid.UUID) -> DocumentLink:
    link = db.get(DocumentLink, link_id)
    if link is None or link.document_id != document.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Link not found")
    return link


def _home_label(db: Session, principal: Principal, document: Document) -> str:
    """Where the document lives, naming its folder only when the caller can
    see that folder (they may know the file through a share or a link)."""
    unit = describe_scope(db, department_id=document.department_id, project_id=document.project_id, division_id=document.division_id)
    folder = db.get(Folder, document.folder_id) if document.folder_id else None
    if folder is not None and folder_access(db, principal, folder) is not None:
        return f'folder "{folder.name}" in {unit}'
    return unit


@router.post("/check-duplicate", response_model=list[DuplicateOut])
def check_duplicate(payload: DuplicateCheckIn, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Before uploading: is a file with exactly these bytes already here,
    somewhere the caller can see? (The browser hashes the file first.) Lets
    the UI offer "link to the existing one" instead of a second copy —
    without ever revealing files the caller has no access to."""
    checksum = payload.checksum.strip().lower()
    if len(checksum) != 64:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="checksum must be a sha256 hex digest")
    principal = Principal(user=current_user)
    query = (
        db.query(Document, DocumentVersion)
        .join(DocumentVersion, DocumentVersion.document_id == Document.id)
        .filter(DocumentVersion.checksum == checksum, Document.deleted_at.is_(None))
    )
    query = filter_documents_by_access(query, principal, db)
    seen, out = set(), []
    for document, version in query.order_by(DocumentVersion.created_at.desc()).limit(50).all():
        if document.id in seen:
            continue
        seen.add(document.id)
        out.append(
            DuplicateOut(
                document_id=document.id, title=document.title, version_number=version.version_number,
                is_current_version=document.current_version_id == version.id,
                location=_home_label(db, principal, document),
                can_link=has_document_access(db, principal, GrantRole.manager, document),
            )
        )
    return out


@router.post("/{document_id}/links", response_model=LinkOut)
def create_link(
    document_id: uuid.UUID, payload: LinkCreate, request: Request, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    document = _get_document_or_404(db, document_id)
    principal = Principal(user=current_user)
    # Placing a document somewhere else widens who can see it: that is the
    # document's Manager's call, and they must also be allowed to add things there.
    check_document_access(db, principal, GrantRole.manager, document)

    folder = None
    if payload.folder_id is not None:
        folder = db.get(Folder, payload.folder_id)
        if folder is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Folder not found")
        unit = dict(department_id=folder.department_id, project_id=folder.project_id, division_id=folder.division_id)
    else:
        unit = dict(department_id=payload.department_id, project_id=payload.project_id, division_id=payload.division_id)
    scope = Scope(**unit)
    check_container_access(db, principal, GrantRole.author, scope, folder)

    home = document_scope(document)
    if (payload.folder_id or None) == document.folder_id and (scope.department_id, scope.project_id, scope.division_id) == (
        home.department_id, home.project_id, home.division_id,
    ):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The document already lives there")

    link = DocumentLink(
        document_id=document.id, folder_id=payload.folder_id, max_role=payload.max_role, can_download=payload.can_download,
        created_by=current_user.id, **unit,
    )
    db.add(link)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The document is already linked there")
    place = _place(db, link, folder)
    record_access_event(
        db,
        actor=current_user,
        event_type="link_created",
        summary=(
            f'document "{document.title}" was linked into {place} — people there get at most {payload.max_role.value}'
            f"{'' if payload.can_download else ', no download'}"
        ),
        details={"document_id": str(document.id), "link_id": str(link.id), "max_role": payload.max_role.value, "can_download": payload.can_download},
    )
    db.commit()
    record_event(db, document=document, event_type="linked", principal=principal, request=request, metadata={"place": place})
    db.refresh(link)
    return _link_out(db, link)


@router.get("/{document_id}/links", response_model=list[LinkOut])
def list_links(document_id: uuid.UUID, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Where else the document appears. Its Managers see every place;
    everyone else only the places they themselves can open."""
    document = _get_document_or_404(db, document_id)
    principal = Principal(user=current_user)
    check_document_access(db, principal, GrantRole.reader, document)
    sees_all = has_document_access(db, principal, GrantRole.manager, document) or current_user.is_auditor

    out = []
    for link in db.query(DocumentLink).filter(DocumentLink.document_id == document.id).order_by(DocumentLink.created_at).all():
        scope, folder = _link_container(db, link)
        if sees_all or container_access(db, principal, scope, folder) is not None:
            out.append(_link_out(db, link))
    return out


@router.patch("/{document_id}/links/{link_id}", response_model=LinkOut)
def update_link(
    document_id: uuid.UUID, link_id: uuid.UUID, payload: LinkUpdate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    document = _get_document_or_404(db, document_id)
    check_document_access(db, Principal(user=current_user), GrantRole.manager, document)
    link = _get_link_or_404(db, document, link_id)
    before = (link.max_role.value, link.can_download)
    if payload.max_role is not None:
        link.max_role = payload.max_role
    if payload.can_download is not None:
        link.can_download = payload.can_download
    after = (link.max_role.value, link.can_download)
    if after != before:
        record_access_event(
            db,
            actor=current_user,
            event_type="link_changed",
            summary=(
                f'link of document "{document.title}" into {_place(db, link)}: at most {before[0]}{"" if before[1] else ", no download"}'
                f' → at most {after[0]}{"" if after[1] else ", no download"}'
            ),
            details={"document_id": str(document.id), "link_id": str(link.id)},
        )
    db.commit()
    db.refresh(link)
    return _link_out(db, link)


@router.delete("/{document_id}/links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_link(
    document_id: uuid.UUID, link_id: uuid.UUID, request: Request, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Removes the document from that place only — the document itself, and
    its other links, are untouched. Allowed for the document's Managers and
    for Editors of the place it was linked into (it is their folder)."""
    document = _get_document_or_404(db, document_id)
    principal = Principal(user=current_user)
    link = _get_link_or_404(db, document, link_id)
    if not has_document_access(db, principal, GrantRole.manager, document):
        scope, folder = _link_container(db, link)
        there = container_access(db, principal, scope, folder)
        if there is None or there.rank < ROLE_RANK[GrantRole.editor]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions to remove this link")
    place = _place(db, link)
    record_access_event(
        db,
        actor=current_user,
        event_type="link_removed",
        summary=f'document "{document.title}" is no longer linked into {place}',
        details={"document_id": str(document.id), "link_id": str(link.id)},
    )
    db.delete(link)
    db.commit()
    record_event(db, document=document, event_type="unlinked", principal=principal, request=request, metadata={"place": place})
