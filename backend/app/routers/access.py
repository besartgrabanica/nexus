"""Who can do what with one folder, document or wiki page.

One API for all three kinds, because one rule governs all three (see
app.core.permissions._climb): access comes down from the unit through
parent folders/pages, grants placed on an item add to it, and restricting
an item cuts off everything that would have come from above.
"""
import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, model_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_current_user
from app.core.permissions import (
    Access,
    _principal_clause,
    _user_team_ids,
    document_access,
    folder_access,
    page_access,
)
from app.database import get_db
from app.models import Document, DocumentShare, Folder, Grant, GrantRole, Team, User, WikiPage
from app.models.grant import ROLE_RANK
from app.services.access_log import describe_principal, describe_scope, record_access_event

router = APIRouter(prefix="/api/access", tags=["access"])

Kind = Literal["folder", "document", "page"]


class NodeGrantOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID | None
    team_id: uuid.UUID | None
    principal_name: str
    principal_detail: str | None
    role: GrantRole
    can_download: bool
    created_at: datetime | None


class NodeAccessOut(BaseModel):
    kind: Kind
    id: uuid.UUID
    name: str
    restricted: bool
    # Where access comes from when not restricted, e.g. 'folder "Contracts"'.
    inherits_from: str
    my_role: GrantRole | None
    my_can_download: bool
    can_manage: bool
    grants: list[NodeGrantOut]


class NodeGrantCreate(BaseModel):
    user_id: uuid.UUID | None = None
    team_id: uuid.UUID | None = None
    role: GrantRole
    can_download: bool = True

    @model_validator(mode="after")
    def _exactly_one_principal(self):
        if sum(1 for v in (self.user_id, self.team_id) if v is not None) != 1:
            raise ValueError("Exactly one of user_id/team_id must be set")
        return self


class NodeGrantUpdate(BaseModel):
    role: GrantRole | None = None
    can_download: bool | None = None


class RestrictionIn(BaseModel):
    restricted: bool


class SharedItemOut(BaseModel):
    kind: Kind
    id: uuid.UUID
    name: str
    role: GrantRole
    can_download: bool
    location: str
    shared_at: datetime | None


class _Node:
    """A folder, document or wiki page behind one small interface."""

    def __init__(self, db: Session, kind: str, node_id: uuid.UUID):
        model = {"folder": Folder, "document": Document, "page": WikiPage}[kind]
        row = db.get(model, node_id)
        if row is None or getattr(row, "deleted_at", None) is not None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{kind.capitalize()} not found")
        self.db, self.kind, self.row = db, kind, row

    @property
    def name(self) -> str:
        return self.row.name if self.kind == "folder" else self.row.title

    @property
    def label(self) -> str:
        return f'{self.kind} "{self.name}"'

    def access(self, principal: Principal) -> Access | None:
        resolver = {"folder": folder_access, "document": document_access, "page": page_access}[self.kind]
        return resolver(self.db, principal, self.row)

    def inherits_from(self) -> str:
        row, db = self.row, self.db
        parent_id = {"folder": "parent_folder_id", "document": "folder_id", "page": "parent_page_id"}[self.kind]
        parent_id = getattr(row, parent_id)
        if parent_id is not None:
            parent = db.get(WikiPage if self.kind == "page" else Folder, parent_id)
            if parent is not None:
                return f'{"page" if self.kind == "page" else "folder"} "{parent.title if self.kind == "page" else parent.name}"'
        return describe_scope(db, department_id=row.department_id, project_id=row.project_id, division_id=row.division_id)

    # Grants on a document live in document_shares, the rest in grants.
    def grants(self) -> list:
        if self.kind == "document":
            return self.db.query(DocumentShare).filter(DocumentShare.document_id == self.row.id).order_by(DocumentShare.created_at).all()
        column = Grant.folder_id if self.kind == "folder" else Grant.wiki_page_id
        return self.db.query(Grant).filter(column == self.row.id).order_by(Grant.created_at).all()

    def grant_or_404(self, grant_id: uuid.UUID):
        for grant in self.grants():
            if grant.id == grant_id:
                return grant
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grant not found")

    def new_grant(self, *, user_id, team_id, role, can_download, created_by):
        if self.kind == "document":
            return DocumentShare(
                document_id=self.row.id, user_id=user_id, team_id=team_id, role=role, can_download=can_download, created_by=created_by
            )
        target = {"folder_id": self.row.id} if self.kind == "folder" else {"wiki_page_id": self.row.id}
        return Grant(user_id=user_id, team_id=team_id, role=role, can_download=can_download, created_by=created_by, **target)


def _can_manage(node: _Node, user: User) -> bool:
    """A Manager of the item — or an Administrator, who manages access
    everywhere without thereby being able to open anything."""
    if user.is_administrator:
        return True
    access = node.access(Principal(user=user))
    return access is not None and access.rank >= ROLE_RANK[GrantRole.manager]


def _require_manage(node: _Node, user: User) -> None:
    if not _can_manage(node, user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only a Manager of this item can change who has access to it")


def _grant_out(db: Session, grant) -> NodeGrantOut:
    if grant.user_id is not None:
        user = db.get(User, grant.user_id)
        name, detail = (user.full_name, user.email) if user else ("Removed user", None)
    else:
        team = db.get(Team, grant.team_id)
        name, detail = (team.name, "Team") if team else ("Removed team", None)
    return NodeGrantOut(
        id=grant.id, user_id=grant.user_id, team_id=grant.team_id, principal_name=name, principal_detail=detail,
        role=grant.role, can_download=grant.can_download, created_at=grant.created_at,
    )


def _node_out(node: _Node, user: User) -> NodeAccessOut:
    access = node.access(Principal(user=user))
    return NodeAccessOut(
        kind=node.kind,
        id=node.row.id,
        name=node.name,
        restricted=node.row.restricted,
        inherits_from=node.inherits_from(),
        my_role=access.role if access else None,
        my_can_download=bool(access and access.can_download),
        can_manage=_can_manage(node, user),
        grants=[_grant_out(node.db, g) for g in node.grants()],
    )


@router.get("/shared-with-me", response_model=list[SharedItemOut])
def shared_with_me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Everything given to the caller (or a team of theirs) directly —
    the way in to items that sit inside units they otherwise can't browse."""
    team_ids = _user_team_ids(db, current_user.id)
    best: dict = {}

    def _add(kind, row, name, grant):
        if row is None or getattr(row, "deleted_at", None) is not None:
            return
        key = (kind, row.id)
        current = best.get(key)
        if current is None or ROLE_RANK[grant.role] > ROLE_RANK[current.role]:
            best[key] = SharedItemOut(
                kind=kind, id=row.id, name=name, role=grant.role,
                can_download=grant.can_download or bool(current and current.can_download),
                location=describe_scope(db, department_id=row.department_id, project_id=row.project_id, division_id=row.division_id),
                shared_at=grant.created_at,
            )
        elif grant.can_download and not current.can_download:
            best[key] = current.model_copy(update={"can_download": True})

    node_grants = (
        db.query(Grant)
        .filter(_principal_clause(Grant, current_user, team_ids), (Grant.folder_id.isnot(None)) | (Grant.wiki_page_id.isnot(None)))
        .all()
    )
    for grant in node_grants:
        if grant.folder_id is not None:
            folder = db.get(Folder, grant.folder_id)
            _add("folder", folder, folder.name if folder else "", grant)
        else:
            page = db.get(WikiPage, grant.wiki_page_id)
            _add("page", page, page.title if page else "", grant)
    for share in db.query(DocumentShare).filter(_principal_clause(DocumentShare, current_user, team_ids)).all():
        document = db.get(Document, share.document_id)
        _add("document", document, document.title if document else "", share)

    return sorted(best.values(), key=lambda item: (item.shared_at is None, item.shared_at), reverse=True)


class DirectoryEntry(BaseModel):
    kind: Kind
    id: uuid.UUID
    name: str
    restricted: bool
    has_children: bool = False


@router.get("/directory", response_model=list[DirectoryEntry])
def access_directory(
    department_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    division_id: uuid.UUID | None = None,
    folder_id: uuid.UUID | None = None,
    page_id: uuid.UUID | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Names only, for Administrators: they manage who gets into every
    folder, file and page, so they must be able to find them — without
    being able to open any of them. Give a unit for its top level, or a
    folder / page for what is directly inside it."""
    if not current_user.is_administrator:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only Administrators can use the access directory")
    out: list[DirectoryEntry] = []
    if page_id is not None:
        pages = db.query(WikiPage).filter(WikiPage.parent_page_id == page_id, WikiPage.deleted_at.is_(None))
        folders = documents = None
    elif folder_id is not None:
        folders = db.query(Folder).filter(Folder.parent_folder_id == folder_id)
        documents = db.query(Document).filter(Document.folder_id == folder_id, Document.deleted_at.is_(None))
        pages = None
    else:
        unit = {"department_id": department_id, "project_id": project_id, "division_id": division_id}
        unit = {key: value for key, value in unit.items() if value is not None}
        if len(unit) != 1:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Give one unit, a folder or a page")
        folders = db.query(Folder).filter_by(parent_folder_id=None, **unit)
        documents = db.query(Document).filter_by(folder_id=None, **unit).filter(Document.deleted_at.is_(None))
        pages = db.query(WikiPage).filter_by(parent_page_id=None, **unit).filter(WikiPage.deleted_at.is_(None))
    if folders is not None:
        for row in folders.order_by(Folder.name).all():
            inside = (
                db.query(Folder.id).filter(Folder.parent_folder_id == row.id).first()
                or db.query(Document.id).filter(Document.folder_id == row.id, Document.deleted_at.is_(None)).first()
            )
            out.append(DirectoryEntry(kind="folder", id=row.id, name=row.name, restricted=row.restricted, has_children=inside is not None))
    if documents is not None:
        for row in documents.order_by(Document.title).all():
            out.append(DirectoryEntry(kind="document", id=row.id, name=row.title, restricted=row.restricted))
    if pages is not None:
        for row in pages.order_by(WikiPage.position, WikiPage.title).all():
            inside = db.query(WikiPage.id).filter(WikiPage.parent_page_id == row.id, WikiPage.deleted_at.is_(None)).first()
            out.append(DirectoryEntry(kind="page", id=row.id, name=row.title, restricted=row.restricted, has_children=inside is not None))
    return out


@router.get("/{kind}/{node_id}", response_model=NodeAccessOut)
def get_node_access(kind: Kind, node_id: uuid.UUID, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    node = _Node(db, kind, node_id)
    if node.access(Principal(user=current_user)) is None and not current_user.is_administrator:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Insufficient permissions for this {kind}")
    return _node_out(node, current_user)


@router.put("/{kind}/{node_id}/restricted", response_model=NodeAccessOut)
def set_restricted(
    kind: Kind, node_id: uuid.UUID, payload: RestrictionIn, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    node = _Node(db, kind, node_id)
    _require_manage(node, current_user)

    if payload.restricted != node.row.restricted:
        before = node.access(Principal(user=current_user))
        node.row.restricted = payload.restricted
        db.flush()
        kept_own_access = False
        if payload.restricted and before is not None and before.rank >= ROLE_RANK[GrantRole.manager]:
            # Whoever restricts something they manage through inheritance
            # would lock themselves out with the same click — keep them in.
            after = node.access(Principal(user=current_user))
            if after is None or after.rank < ROLE_RANK[GrantRole.manager]:
                existing = [g for g in node.grants() if g.user_id == current_user.id]
                if existing:
                    existing[0].role, existing[0].can_download = GrantRole.manager, True
                else:
                    db.add(node.new_grant(user_id=current_user.id, team_id=None, role=GrantRole.manager, can_download=True, created_by=current_user.id))
                kept_own_access = True
        record_access_event(
            db,
            actor=current_user,
            event_type="item_restricted" if payload.restricted else "item_unrestricted",
            summary=(
                f"{node.label} was restricted to the people listed on it"
                if payload.restricted
                else f"{node.label} is no longer restricted; it takes its access from {node.inherits_from()} again"
            ),
            details={"kind": kind, "id": str(node_id), "kept_own_access": kept_own_access},
        )
        db.commit()
    return _node_out(node, current_user)


@router.post("/{kind}/{node_id}/grants", response_model=NodeAccessOut)
def add_node_grant(
    kind: Kind, node_id: uuid.UUID, payload: NodeGrantCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    node = _Node(db, kind, node_id)
    _require_manage(node, current_user)
    if payload.user_id is not None and not db.get(User, payload.user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if payload.team_id is not None and not db.get(Team, payload.team_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found")

    db.add(
        node.new_grant(
            user_id=payload.user_id, team_id=payload.team_id, role=payload.role, can_download=payload.can_download,
            created_by=current_user.id,
        )
    )
    who = describe_principal(db, user_id=payload.user_id, team_id=payload.team_id)
    record_access_event(
        db,
        actor=current_user,
        event_type="grant_created",
        summary=f"{who} was made {payload.role.value} of {node.label}{'' if payload.can_download else ' (no download)'}",
        details={
            "kind": kind, "id": str(node_id), "role": payload.role.value, "can_download": payload.can_download,
            "user_id": str(payload.user_id) if payload.user_id else None,
            "team_id": str(payload.team_id) if payload.team_id else None,
            "self_granted": payload.user_id == current_user.id,
        },
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="They already have access here — change that entry instead")
    return _node_out(node, current_user)


@router.patch("/{kind}/{node_id}/grants/{grant_id}", response_model=NodeAccessOut)
def update_node_grant(
    kind: Kind,
    node_id: uuid.UUID,
    grant_id: uuid.UUID,
    payload: NodeGrantUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    node = _Node(db, kind, node_id)
    _require_manage(node, current_user)
    grant = node.grant_or_404(grant_id)

    before = (grant.role.value, grant.can_download)
    if payload.role is not None:
        grant.role = payload.role
    if payload.can_download is not None:
        grant.can_download = payload.can_download
    after = (grant.role.value, grant.can_download)
    if after != before:
        who = describe_principal(db, user_id=grant.user_id, team_id=grant.team_id)
        record_access_event(
            db,
            actor=current_user,
            event_type="grant_changed",
            summary=(
                f"{who} on {node.label}: {before[0]}{'' if before[1] else ' (no download)'}"
                f" → {after[0]}{'' if after[1] else ' (no download)'}"
            ),
            details={"kind": kind, "id": str(node_id), "self_granted": grant.user_id == current_user.id},
        )
    db.commit()
    return _node_out(node, current_user)


@router.delete("/{kind}/{node_id}/grants/{grant_id}", response_model=NodeAccessOut)
def remove_node_grant(
    kind: Kind, node_id: uuid.UUID, grant_id: uuid.UUID, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    node = _Node(db, kind, node_id)
    _require_manage(node, current_user)
    grant = node.grant_or_404(grant_id)
    who = describe_principal(db, user_id=grant.user_id, team_id=grant.team_id)
    record_access_event(
        db,
        actor=current_user,
        event_type="grant_removed",
        summary=f"{who} is no longer {grant.role.value} of {node.label}",
        details={"kind": kind, "id": str(node_id)},
    )
    db.delete(grant)
    db.commit()
    return _node_out(node, current_user)
