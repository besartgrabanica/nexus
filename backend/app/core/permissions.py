from dataclasses import dataclass
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import and_, false, or_
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal
from app.models import (
    Division,
    Document,
    DocumentLink,
    DocumentShare,
    Folder,
    Grant,
    GrantRole,
    MetadataFieldDefinition,
    TeamMembership,
    Thread,
    ThreadDocument,
    ThreadParticipant,
    WikiPage,
)
from app.models.grant import ROLE_RANK


@dataclass(frozen=True)
class Scope:
    department_id: Optional[object] = None
    project_id: Optional[object] = None
    division_id: Optional[object] = None

    def __post_init__(self):
        set_count = sum(1 for v in (self.department_id, self.project_id, self.division_id) if v is not None)
        if set_count != 1:
            raise ValueError("Scope must have exactly one of department_id/project_id/division_id set")


def document_scope(document: Document) -> Scope:
    """Relocated from app/routers/documents.py's private _document_scope —
    permissions.py needs this internally for resolve_document_role, and
    routers/documents.py can't be imported from here (circular)."""
    return Scope(department_id=document.department_id, project_id=document.project_id, division_id=document.division_id)


def _user_team_ids(db: Session, user_id) -> set:
    return {row[0] for row in db.query(TeamMembership.team_id).filter(TeamMembership.user_id == user_id).all()}


@dataclass(frozen=True)
class Access:
    """What a principal can do with one thing: the role, and — separately —
    whether they may take a copy of it (download, export, print)."""

    role: GrantRole
    can_download: bool = True

    @property
    def rank(self) -> int:
        return ROLE_RANK[self.role]


FULL_ACCESS = Access(GrantRole.manager, True)


def _combine(accesses) -> Optional[Access]:
    """Grants only ever add: the highest role among those that apply, and
    the download right if any of them carries it."""
    accesses = [a for a in accesses if a is not None]
    if not accesses:
        return None
    return Access(max((a.role for a in accesses), key=lambda r: ROLE_RANK[r]), any(a.can_download for a in accesses))


def _grant_access(rows) -> Optional[Access]:
    return _combine(Access(row.role, row.can_download) for row in rows)


def _principal_clause(model, user, team_ids):
    return or_(model.user_id == user.id, model.team_id.in_(team_ids)) if team_ids else (model.user_id == user.id)


def _max_role(roles) -> Optional[GrantRole]:
    roles = list(roles)
    if not roles:
        return None
    return max(roles, key=lambda r: ROLE_RANK[r])


def resolve_effective_role(db: Session, user, scope: Scope, team_ids: Optional[set] = None) -> Optional[GrantRole]:
    """Implements the finalized permission-resolution algorithm:
    deny-by-default, department<->project M2M linkage is never a permission
    path, a Division inherits only from its own single direct parent, and
    the most specific applicable grant always wins (even if lower than what
    would otherwise be inherited).

    A user can now hold both a direct grant AND inherited grants via any
    number of Teams at the same exact scope — these are peers (not a
    hierarchy), so the "grant at this level" used by the override rule above
    is the MAX role across all applicable rows (direct or via a team), never
    a most-specific-principal-wins choice within the same scope level."""
    access = unit_access(db, user, scope, team_ids)
    return access.role if access else None


def unit_access(db: Session, user, scope: Scope, team_ids: Optional[set] = None) -> Optional[Access]:
    """resolve_effective_role plus the download right of the grants that
    decided it."""
    if team_ids is None:
        team_ids = _user_team_ids(db, user.id)
    principal_clause = _principal_clause(Grant, user, team_ids)

    def _combined(column, value):
        return _grant_access(db.query(Grant).filter(principal_clause, column == value).all())

    if scope.division_id is not None:
        access = _combined(Grant.division_id, scope.division_id)
        if access is not None:
            return access
        division = db.get(Division, scope.division_id)
        if division is None:
            return None
        if division.department_id:
            return unit_access(db, user, Scope(department_id=division.department_id), team_ids)
        return unit_access(db, user, Scope(project_id=division.project_id), team_ids)

    if scope.department_id is not None:
        return _combined(Grant.department_id, scope.department_id)

    if scope.project_id is not None:
        return _combined(Grant.project_id, scope.project_id)

    return None


def resolve_metadata_fields_for_scope(db: Session, scope: Scope) -> list[MetadataFieldDefinition]:
    """Custom metadata fields are defined at Department/Project level only.
    A Division-scoped document inherits its single direct parent's field
    definitions — same recursion shape as resolve_effective_role, minus the
    override-at-every-level behavior (fields have no per-division override)."""
    if scope.division_id is not None:
        division = db.get(Division, scope.division_id)
        if division is None:
            return []
        parent_scope = Scope(department_id=division.department_id) if division.department_id else Scope(project_id=division.project_id)
        return resolve_metadata_fields_for_scope(db, parent_scope)

    query = db.query(MetadataFieldDefinition)
    if scope.department_id is not None:
        query = query.filter(MetadataFieldDefinition.department_id == scope.department_id)
    elif scope.project_id is not None:
        query = query.filter(MetadataFieldDefinition.project_id == scope.project_id)
    else:
        return []
    return query.order_by(MetadataFieldDefinition.sort_order).all()


def _with_auditor_floor(principal: Principal, access: Optional[Access]) -> Optional[Access]:
    """An Auditor reads everything (restricted items included) and may take
    copies: Reader-with-download is the least they have anywhere. It is a
    floor, not a role of its own — it never lets them change anything, and
    a unit can still give them more like anyone else."""
    if not principal.is_auditor:
        return access
    if access is None:
        return Access(GrantRole.reader, True)
    return Access(access.role, True)


def scope_access(db: Session, principal: Principal, scope: Scope) -> Optional[Access]:
    if principal.is_service:
        return FULL_ACCESS
    if principal.user is None:
        return None
    return _with_auditor_floor(principal, unit_access(db, principal.user, scope))


def scope_role(db: Session, principal: Principal, scope: Scope) -> Optional[GrantRole]:
    """The principal's role for content in a unit. Tool-wide roles feed in
    here and nowhere else: Administrators get nothing (they manage the tool,
    they don't read what's in it), Auditors get at least Reader."""
    access = scope_access(db, principal, scope)
    return access.role if access else None


def has_access(db: Session, principal: Principal, min_role: GrantRole, scope: Scope) -> bool:
    role = scope_role(db, principal, scope)
    return role is not None and ROLE_RANK[role] >= ROLE_RANK[min_role]


def check_access(db: Session, principal: Principal, min_role: GrantRole, scope: Scope) -> None:
    """Raises 403 unless the principal meets min_role for content in the
    given unit. Service API keys always pass (they are only ever wired into
    document routers to begin with). Administrators do NOT pass by virtue of
    being Administrators — see check_unit_admin for managing a unit."""
    if not has_access(db, principal, min_role, scope):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions for this scope")


def check_unit_admin(db: Session, principal: Principal, scope: Scope) -> None:
    """Raises 403 unless the principal may administer the unit itself: who
    has access to it, its divisions, metadata fields and retention rules.
    That is the unit's Managers, plus tool-wide Administrators — which is
    all an Administrator gets: none of this reads or changes content."""
    if principal.is_administrator:
        return
    check_access(db, principal, GrantRole.manager, scope)


def _own_grants(db: Session, user, team_ids, column, value) -> Optional[Access]:
    return _grant_access(db.query(Grant).filter(_principal_clause(Grant, user, team_ids), column == value).all())


def _climb(db: Session, user, team_ids, node, *, parent_attr: str, grant_column, model) -> Optional[Access]:
    """Access to a folder or wiki page, WITHOUT tool-wide roles applied.

    One rule for the whole tree: start at the item and walk up through its
    parents to the unit it lives in, adding up every grant that names the
    user or one of their teams. A restricted item ends the walk — nothing
    above it counts, so only what was granted on it or below it remains."""
    found = []
    current = node
    seen = set()
    while current is not None and current.id not in seen:
        seen.add(current.id)
        found.append(_own_grants(db, user, team_ids, grant_column, current.id))
        if current.restricted:
            return _combine(found)
        parent_id = getattr(current, parent_attr)
        current = db.get(model, parent_id) if parent_id is not None else None
    scope = Scope(department_id=node.department_id, project_id=node.project_id, division_id=node.division_id)
    found.append(unit_access(db, user, scope, team_ids))
    return _combine(found)


def _folder_climb(db, user, team_ids, folder) -> Optional[Access]:
    return _climb(db, user, team_ids, folder, parent_attr="parent_folder_id", grant_column=Grant.folder_id, model=Folder)


def folder_access(db: Session, principal: Principal, folder: Folder) -> Optional[Access]:
    if principal.is_service:
        return FULL_ACCESS
    if principal.user is None:
        return None
    user = principal.user
    return _with_auditor_floor(principal, _folder_climb(db, user, _user_team_ids(db, user.id), folder))


def page_access(db: Session, principal: Principal, page: WikiPage) -> Optional[Access]:
    """Wiki pages are human-only (see get_wiki_principal), so no service branch."""
    if principal.user is None:
        return None
    user = principal.user
    access = _climb(
        db, user, _user_team_ids(db, user.id), page, parent_attr="parent_page_id", grant_column=Grant.wiki_page_id, model=WikiPage
    )
    if access is not None and access.role == GrantRole.author and page.created_by_id is not None and page.created_by_id == user.id:
        access = Access(GrantRole.editor, access.can_download)
    return _with_auditor_floor(principal, access)


def container_access(db: Session, principal: Principal, scope: Scope, folder: Optional[Folder]) -> Optional[Access]:
    """Access to the place a new document or folder would go: the folder if
    there is one, the unit's top level otherwise."""
    return folder_access(db, principal, folder) if folder is not None else scope_access(db, principal, scope)


def document_access(db: Session, principal: Principal, document: Document) -> Optional[Access]:
    """Effective access to one Document. Sources add up (never a downgrade):
    - Its own shares (DocumentShare naming the user or one of their teams).
    - Where it lives — its folder chain up to the unit — unless the
      document, or a folder on the way up, is restricted.
    - Owner: always full control over their own document.
    - Author of it: someone who added the document and has the Author role
      on it can change and remove it like an Editor could.
    Deny-by-default: None if nothing applies. Administrators get nothing
    here from being Administrators; Auditors get at least Reader."""
    if principal.is_service:
        return FULL_ACCESS
    if principal.user is None:
        return None
    user = principal.user
    team_ids = _user_team_ids(db, user.id)

    shares = db.query(DocumentShare).filter(DocumentShare.document_id == document.id, _principal_clause(DocumentShare, user, team_ids)).all()
    found = [_grant_access(shares)]
    if not document.restricted:
        folder = db.get(Folder, document.folder_id) if document.folder_id is not None else None
        if folder is not None:
            found.append(_folder_climb(db, user, team_ids, folder))
        else:
            found.append(unit_access(db, user, document_scope(document), team_ids))
    if document.owner_id is not None and document.owner_id == user.id:
        found.append(FULL_ACCESS)
    # Other places it has been linked into: what the user holds there,
    # capped by what the link was set up to pass on. A link is something a
    # Manager of the document placed deliberately, so it applies even when
    # the document is restricted at home.
    for link in db.query(DocumentLink).filter(DocumentLink.document_id == document.id).all():
        found.append(_link_access(db, user, team_ids, link))

    access = _combine(found)
    if access is not None and access.role == GrantRole.author and document.created_by_id is not None and document.created_by_id == user.id:
        access = Access(GrantRole.editor, access.can_download)
    return _with_auditor_floor(principal, access)


def _link_access(db: Session, user, team_ids, link: DocumentLink) -> Optional[Access]:
    folder = db.get(Folder, link.folder_id) if link.folder_id is not None else None
    if folder is not None:
        there = _folder_climb(db, user, team_ids, folder)
    else:
        there = unit_access(db, user, Scope(department_id=link.department_id, project_id=link.project_id, division_id=link.division_id), team_ids)
    if there is None:
        return None
    role = there.role if there.rank <= ROLE_RANK[link.max_role] else link.max_role
    return Access(role, there.can_download and link.can_download)


def resolve_document_role(db: Session, principal: Principal, document: Document) -> Optional[GrantRole]:
    access = document_access(db, principal, document)
    return access.role if access else None


def _require(access: Optional[Access], min_role: GrantRole, what: str) -> Access:
    if access is None or access.rank < ROLE_RANK[min_role]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Insufficient permissions for this {what}")
    return access


def check_folder_access(db: Session, principal: Principal, min_role: GrantRole, folder: Folder) -> Access:
    return _require(folder_access(db, principal, folder), min_role, "folder")


def check_page_access(db: Session, principal: Principal, min_role: GrantRole, page: WikiPage) -> Access:
    return _require(page_access(db, principal, page), min_role, "page")


def check_container_access(db: Session, principal: Principal, min_role: GrantRole, scope: Scope, folder: Optional[Folder]) -> Access:
    return _require(container_access(db, principal, scope, folder), min_role, "folder" if folder is not None else "scope")


def check_can_download(db: Session, principal: Principal, document: Document) -> None:
    """Reading is not the same as taking a copy: raises 403 unless the
    principal's access to the document carries the download right."""
    access = _require(document_access(db, principal, document), GrantRole.reader, "document")
    if not access.can_download:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "download_not_allowed", "message": "You can read this document, but downloading it is not allowed for you."},
        )


def check_document_access(db: Session, principal: Principal, min_role: GrantRole, document: Document) -> None:
    """Raises 403 unless the principal meets min_role on this specific
    document (owner, scope-inherited, or direct share — see
    resolve_document_role)."""
    role = resolve_document_role(db, principal, document)
    if role is None or ROLE_RANK[role] < ROLE_RANK[min_role]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions for this document")


def has_document_access(db: Session, principal: Principal, min_role: GrantRole, document: Document) -> bool:
    """Boolean sibling of check_document_access — replaces the locally
    duplicated _has_at_least helper that used to live in routers/checkout.py."""
    role = resolve_document_role(db, principal, document)
    return role is not None and ROLE_RANK[role] >= ROLE_RANK[min_role]


def _unit_rank_maps(db: Session, user, team_ids) -> tuple[dict, dict, dict]:
    """(department, project, division) -> rank the user holds there,
    honoring inheritance + the division override rule. Divisions with no
    grant of their own appear with their parent's rank."""
    grants = db.query(Grant).filter(_principal_clause(Grant, user, team_ids)).all()

    def _max_rank_by(attr):
        # A user can have several applicable Grant rows at the same scope
        # (their own + one per team they belong to) — take the max.
        out = {}
        for g in grants:
            key = getattr(g, attr)
            if key is None:
                continue
            out[key] = max(out.get(key, 0), ROLE_RANK[g.role])
        return out

    dept_rank = _max_rank_by("department_id")
    proj_rank = _max_rank_by("project_id")
    div_rank = _max_rank_by("division_id")

    if dept_rank or proj_rank:
        candidate_divisions = (
            db.query(Division)
            .filter(or_(Division.department_id.in_(dept_rank.keys()), Division.project_id.in_(proj_rank.keys())))
            .all()
        )
        for division in candidate_divisions:
            if division.id in div_rank:
                continue  # has its own direct grant — don't inherit
            parent_rank = dept_rank.get(division.department_id) if division.department_id else proj_rank.get(division.project_id)
            if parent_rank is not None:
                div_rank[division.id] = parent_rank
    return dept_rank, proj_rank, div_rank


def list_accessible_scope_ids(db: Session, principal: Principal, min_role: GrantRole = GrantRole.reader):
    """Returns (department_ids, project_ids, division_ids) sets the principal
    has at least min_role on, honoring inheritance + override rules. Returns
    None (meaning "unrestricted") for service keys, and for Auditors when
    only read access is asked for. Administrators are resolved like anyone
    else: by the roles units have given them."""
    if principal.is_service or (principal.is_auditor and min_role == GrantRole.reader):
        return None
    if principal.user is None:
        return set(), set(), set()

    min_rank = ROLE_RANK[min_role]
    user = principal.user
    maps = _unit_rank_maps(db, user, _user_team_ids(db, user.id))
    return tuple({key for key, rank in ranks.items() if rank >= min_rank} for ranks in maps)


def _tree_exceptions(db: Session, user, team_ids, unit_maps, model, parent_column, grant_column, min_rank: int):
    """Where a folder/page tree differs from "whatever the unit says".

    Returns (denied_ids, extra_ids): items in a unit the user can reach
    that they nonetheless can't (a restriction cut them off), and items
    they can reach although the unit alone wouldn't allow it (a grant on
    the item or a parent). Both are empty for the common case of a tree
    with no restrictions and no grants of its own — decided without
    loading the tree."""
    own: dict = {}
    for row in db.query(grant_column, Grant.role).filter(_principal_clause(Grant, user, team_ids), grant_column.isnot(None)).all():
        own[row[0]] = max(own.get(row[0], 0), ROLE_RANK[row[1]])
    has_restricted = db.query(model.id).filter(model.restricted.is_(True)).first() is not None
    if not own and not has_restricted:
        return set(), set()

    dept_rank, proj_rank, div_rank = unit_maps
    rows = {
        row.id: row
        for row in db.query(
            model.id, parent_column.label("parent_id"), model.department_id, model.project_id, model.division_id, model.restricted
        ).all()
    }

    def _unit_rank(row) -> int:
        if row.department_id is not None:
            return dept_rank.get(row.department_id, 0)
        if row.project_id is not None:
            return proj_rank.get(row.project_id, 0)
        return div_rank.get(row.division_id, 0)

    memo: dict = {}

    def _rank(node_id) -> int:
        chain = []
        current = node_id
        while current is not None and current not in memo and current not in chain and current in rows:
            chain.append(current)
            if rows[current].restricted:
                break
            current = rows[current].parent_id
        for item in reversed(chain):
            row = rows[item]
            if row.restricted:
                inherited = 0
            elif row.parent_id is not None and row.parent_id in rows:
                inherited = memo.get(row.parent_id, 0)
            else:
                inherited = _unit_rank(row)
            memo[item] = max(own.get(item, 0), inherited)
        return memo.get(node_id, 0)

    denied, extra = set(), set()
    for node_id, row in rows.items():
        via_tree = _rank(node_id) >= min_rank
        via_unit = _unit_rank(row) >= min_rank
        if via_unit and not via_tree:
            denied.add(node_id)
        elif via_tree and not via_unit:
            extra.add(node_id)
    return denied, extra


def _unit_clause(model, unit_maps, min_rank: int):
    department_ids, project_ids, division_ids = ({key for key, rank in ranks.items() if rank >= min_rank} for ranks in unit_maps)
    return or_(
        model.department_id.in_(department_ids) if department_ids else false(),
        model.project_id.in_(project_ids) if project_ids else false(),
        model.division_id.in_(division_ids) if division_ids else false(),
    )


def _tree_clause(db, user, team_ids, unit_maps, min_rank, *, scope_model, node_id_column, tree_model, parent_column, grant_column):
    """SQL condition: "the folder/page this row is (or sits in) is one the
    user has at least min_rank on". scope_model carries the unit columns;
    node_id_column is the tree id on it (nullable when rows can sit at the
    unit's top level, as documents do)."""
    denied, extra = _tree_exceptions(db, user, team_ids, unit_maps, tree_model, parent_column, grant_column, min_rank)
    clause = _unit_clause(scope_model, unit_maps, min_rank)
    if denied:
        clause = and_(clause, or_(node_id_column.is_(None), node_id_column.notin_(denied)))
    if extra:
        clause = or_(clause, node_id_column.in_(extra))
    return clause


def filter_folders_by_access(query, principal: Principal, db: Session, min_role: GrantRole = GrantRole.reader):
    if principal.is_service or (principal.is_auditor and min_role == GrantRole.reader):
        return query
    if principal.user is None:
        return query.filter(false())
    user = principal.user
    team_ids = _user_team_ids(db, user.id)
    return query.filter(
        _tree_clause(
            db, user, team_ids, _unit_rank_maps(db, user, team_ids), ROLE_RANK[min_role],
            scope_model=Folder, node_id_column=Folder.id, tree_model=Folder, parent_column=Folder.parent_folder_id, grant_column=Grant.folder_id,
        )
    )


def filter_documents_by_access(query, principal: Principal, db: Session, min_role: GrantRole = GrantRole.reader):
    """The one RBAC filter for any query selecting from Document — lists,
    search, the recycle bin, AI retrieval and thread visibility all go
    through it, so none of them can disagree with document_access about
    what a principal may see. Returns the query unmodified for service
    keys, and for Auditors reading (unrestricted).

    A document is included when the principal owns it, when one of its own
    shares names them (or a team of theirs) with a high enough role, when
    it is linked into a place that gives them that role (and the link
    passes it on), or — unless the document is restricted — when the place
    it lives in (its folder, else its unit) gives them that role."""
    if principal.is_service or (principal.is_auditor and min_role == GrantRole.reader):
        return query
    if principal.user is None:
        return query.filter(false())
    user = principal.user
    team_ids = _user_team_ids(db, user.id)
    min_rank = ROLE_RANK[min_role]

    unit_maps = _unit_rank_maps(db, user, team_ids)
    lives_in = _tree_clause(
        db, user, team_ids, unit_maps, min_rank,
        scope_model=Document, node_id_column=Document.folder_id, tree_model=Folder, parent_column=Folder.parent_folder_id,
        grant_column=Grant.folder_id,
    )
    qualifying_roles = [r for r in GrantRole if ROLE_RANK[r] >= min_rank]
    shared_document_ids = (
        db.query(DocumentShare.document_id)
        .filter(_principal_clause(DocumentShare, user, team_ids), DocumentShare.role.in_(qualifying_roles))
        .scalar_subquery()
    )
    # Linked into a place the user has the role in — as far as the link passes it on.
    linked_into = _tree_clause(
        db, user, team_ids, unit_maps, min_rank,
        scope_model=DocumentLink, node_id_column=DocumentLink.folder_id, tree_model=Folder, parent_column=Folder.parent_folder_id,
        grant_column=Grant.folder_id,
    )
    linked_document_ids = (
        db.query(DocumentLink.document_id).filter(DocumentLink.max_role.in_(qualifying_roles), linked_into).scalar_subquery()
    )
    return query.filter(
        or_(
            Document.owner_id == user.id,
            Document.id.in_(shared_document_ids),
            Document.id.in_(linked_document_ids),
            and_(Document.restricted.is_(False), lives_in),
        )
    )


def filter_wiki_pages_by_access(query, principal: Principal, db: Session, min_role: GrantRole = GrantRole.reader):
    """RBAC filter for any query selecting from WikiPage: the page's unit,
    adjusted for restrictions and grants anywhere up its parent chain."""
    if principal.is_auditor and min_role == GrantRole.reader:
        return query
    if principal.user is None:
        return query.filter(false())
    user = principal.user
    team_ids = _user_team_ids(db, user.id)
    return query.filter(
        _tree_clause(
            db, user, team_ids, _unit_rank_maps(db, user, team_ids), ROLE_RANK[min_role],
            scope_model=WikiPage, node_id_column=WikiPage.id, tree_model=WikiPage, parent_column=WikiPage.parent_page_id,
            grant_column=Grant.wiki_page_id,
        )
    )


def _thread_visibility_mode(db: Session) -> str:
    """Platform-wide, Administrator-configurable toggle (PlatformSetting key
    "threads.visibility_mode") between "invite_only" and "document_access" —
    see has_thread_access. Defaults to "invite_only" when unset or invalid."""
    from app.models import PlatformSetting

    row = db.query(PlatformSetting).filter(PlatformSetting.key == "threads.visibility_mode").first()
    if row is not None and row.value_json in ("invite_only", "document_access"):
        return row.value_json
    return "invite_only"


def has_thread_access(db: Session, principal: Principal, thread: Thread, *, write: bool = False) -> bool:
    """Binary (not ranked) access to a Thread. An explicit ThreadParticipant
    row (direct or via a Team) always grants access, in either visibility
    mode. In "document_access" mode, viewer+ access to any assigned document
    also grants access — re-evaluated live on every call, so a mention's
    ThreadParticipant row (see routers/threads.py) is what makes access
    durable against later changes to document permissions or to this mode.

    Auditors can read any thread but, unless they are a participant like
    anyone else, not take part in it (write=True)."""
    if principal.is_service or (principal.is_auditor and not write):
        return True
    if principal.user is None:
        return False
    user = principal.user
    team_ids = _user_team_ids(db, user.id)
    participant_clause = (
        or_(ThreadParticipant.user_id == user.id, ThreadParticipant.team_id.in_(team_ids))
        if team_ids
        else (ThreadParticipant.user_id == user.id)
    )
    is_participant = (
        db.query(ThreadParticipant.id).filter(ThreadParticipant.thread_id == thread.id, participant_clause).first()
        is not None
    )
    if is_participant:
        return True
    if _thread_visibility_mode(db) != "document_access":
        return False
    return any(
        has_document_access(db, principal, GrantRole.reader, td.document) for td in thread.documents if td.document is not None
    )


def check_thread_access(db: Session, principal: Principal, thread: Thread, *, write: bool = False) -> None:
    """Raises 403 unless the principal has access to this thread — see
    has_thread_access."""
    if not has_thread_access(db, principal, thread, write=write):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions for this thread")


def filter_threads_by_access(query, principal: Principal, db: Session):
    """SQL-level RBAC filter for any query selecting from Thread, for
    GET /threads. Two independent subqueries (participant threads, and — in
    document_access mode — threads whose documents the principal can view),
    combined with OR — no per-thread Python loop, so this stays O(1) queries
    regardless of thread count. Reuses filter_documents_by_access wholesale
    for the document-access branch rather than re-deriving its scope-id
    logic. Returns the query unmodified for service keys and Auditors."""
    if principal.is_service or principal.is_auditor:
        return query
    if principal.user is None:
        return query.filter(false())
    user = principal.user
    team_ids = _user_team_ids(db, user.id)

    participant_clause = (
        or_(ThreadParticipant.user_id == user.id, ThreadParticipant.team_id.in_(team_ids))
        if team_ids
        else (ThreadParticipant.user_id == user.id)
    )
    participant_thread_ids = db.query(ThreadParticipant.thread_id).filter(participant_clause).scalar_subquery()
    clauses = [Thread.id.in_(participant_thread_ids)]

    if _thread_visibility_mode(db) == "document_access":
        accessible_document_ids = filter_documents_by_access(db.query(Document.id), principal, db, GrantRole.reader).scalar_subquery()
        doc_access_thread_ids = (
            db.query(ThreadDocument.thread_id).filter(ThreadDocument.document_id.in_(accessible_document_ids)).scalar_subquery()
        )
        clauses.append(Thread.id.in_(doc_access_thread_ids))

    return query.filter(or_(*clauses))
