from dataclasses import dataclass
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import false, or_
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal
from app.models import (
    Division,
    Document,
    DocumentShare,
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
    if user.is_superadmin:
        return GrantRole.admin
    if team_ids is None:
        team_ids = _user_team_ids(db, user.id)
    principal_clause = or_(Grant.user_id == user.id, Grant.team_id.in_(team_ids)) if team_ids else (Grant.user_id == user.id)

    def _combined(column, value):
        grants = db.query(Grant).filter(principal_clause, column == value).all()
        return _max_role(g.role for g in grants)

    if scope.division_id is not None:
        role = _combined(Grant.division_id, scope.division_id)
        if role is not None:
            return role
        division = db.get(Division, scope.division_id)
        if division is None:
            return None
        if division.department_id:
            return resolve_effective_role(db, user, Scope(department_id=division.department_id), team_ids)
        return resolve_effective_role(db, user, Scope(project_id=division.project_id), team_ids)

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


def check_access(db: Session, principal: Principal, min_role: GrantRole, scope: Scope) -> None:
    """Raises 403 unless the principal meets min_role at the given scope.
    Superadmins and service API keys always pass (service keys are only
    ever wired into document routers to begin with)."""
    if principal.is_service or principal.is_superadmin:
        return

    role = resolve_effective_role(db, principal.user, scope)
    if role is None or ROLE_RANK[role] < ROLE_RANK[min_role]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions for this scope")


def resolve_document_role(db: Session, principal: Principal, document: Document) -> Optional[GrantRole]:
    """Effective role on one specific Document, combining three additive
    sources (MAX across whichever apply, never a downgrade):
    - Owner: always full control over their own document, regardless of
      what any grant says.
    - Scope: the normal department/project/division inheritance chain via
      resolve_effective_role.
    - Direct share: a DocumentShare naming the user or one of their teams —
      additive only, on top of (never subtracting from) the scope role.
    Deny-by-default: None if nothing applies."""
    if principal.is_service or principal.is_superadmin:
        return GrantRole.admin
    if principal.user is None:
        return None
    user = principal.user
    candidates = []

    if document.owner_id is not None and document.owner_id == user.id:
        candidates.append(GrantRole.admin)

    scope_role = resolve_effective_role(db, user, document_scope(document))
    if scope_role is not None:
        candidates.append(scope_role)

    team_ids = _user_team_ids(db, user.id)
    share_clause = (
        or_(DocumentShare.user_id == user.id, DocumentShare.team_id.in_(team_ids))
        if team_ids
        else (DocumentShare.user_id == user.id)
    )
    shares = db.query(DocumentShare).filter(DocumentShare.document_id == document.id, share_clause).all()
    share_role = _max_role(s.role for s in shares)
    if share_role is not None:
        candidates.append(share_role)

    return _max_role(candidates)


def check_document_access(db: Session, principal: Principal, min_role: GrantRole, document: Document) -> None:
    """Raises 403 unless the principal meets min_role on this specific
    document (owner, scope-inherited, or direct share — see
    resolve_document_role). Superadmins and service keys always pass."""
    if principal.is_service or principal.is_superadmin:
        return
    role = resolve_document_role(db, principal, document)
    if role is None or ROLE_RANK[role] < ROLE_RANK[min_role]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions for this document")


def has_document_access(db: Session, principal: Principal, min_role: GrantRole, document: Document) -> bool:
    """Boolean sibling of check_document_access — replaces the locally
    duplicated _has_at_least helper that used to live in routers/checkout.py."""
    if principal.is_service or principal.is_superadmin:
        return True
    role = resolve_document_role(db, principal, document)
    return role is not None and ROLE_RANK[role] >= ROLE_RANK[min_role]


def list_accessible_scope_ids(db: Session, principal: Principal, min_role: GrantRole = GrantRole.viewer):
    """Returns (department_ids, project_ids, division_ids) sets the principal
    has at least min_role on, honoring inheritance + override rules. Returns
    None (meaning "unrestricted") for Superadmins and service keys."""
    if principal.is_service or principal.is_superadmin:
        return None

    min_rank = ROLE_RANK[min_role]
    user = principal.user
    team_ids = _user_team_ids(db, user.id)
    principal_clause = or_(Grant.user_id == user.id, Grant.team_id.in_(team_ids)) if team_ids else (Grant.user_id == user.id)
    grants = db.query(Grant).filter(principal_clause).all()

    def _max_rank_by(attr):
        # A user can now have multiple applicable Grant rows at the same
        # scope (their own + one per team they belong to) — take the max
        # rank per scope id rather than assuming at most one row.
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

    department_ids = {d for d, r in dept_rank.items() if r >= min_rank}
    project_ids = {p for p, r in proj_rank.items() if r >= min_rank}

    division_ids = {d for d, r in div_rank.items() if r >= min_rank}

    if dept_rank or proj_rank:
        candidate_divisions = (
            db.query(Division)
            .filter(or_(Division.department_id.in_(dept_rank.keys()), Division.project_id.in_(proj_rank.keys())))
            .all()
        )
        for division in candidate_divisions:
            if division.id in div_rank:
                continue  # has its own direct grant — already resolved above, don't inherit
            parent_rank = dept_rank.get(division.department_id) if division.department_id else proj_rank.get(
                division.project_id
            )
            if parent_rank is not None and parent_rank >= min_rank:
                division_ids.add(division.id)

    return department_ids, project_ids, division_ids


def filter_documents_by_access(query, principal: Principal, db: Session, min_role: GrantRole = GrantRole.viewer):
    """Shared RBAC scope filter for any query selecting from Document —
    originally lived only in app/routers/documents.py as _apply_scope_filter
    (list_documents/search_documents); extracted here so the AI query
    retrieval path reuses the exact same logic rather than reimplementing
    it. Returns the query unmodified for superadmin/service principals
    (unrestricted).

    Also surfaces documents reachable only via ownership or a direct
    DocumentShare (to the user or one of their teams) — additive, on top of
    the normal scope-based OR-clauses, so this stays correct even when a
    document's home scope isn't otherwise accessible to the caller."""
    accessible = list_accessible_scope_ids(db, principal, min_role)
    if accessible is None:
        return query
    department_ids, project_ids, division_ids = accessible
    clauses = [
        Document.department_id.in_(department_ids) if department_ids else false(),
        Document.project_id.in_(project_ids) if project_ids else false(),
        Document.division_id.in_(division_ids) if division_ids else false(),
    ]
    if principal.user is not None:
        clauses.append(Document.owner_id == principal.user.id)
        team_ids = _user_team_ids(db, principal.user.id)
        share_clause = (
            or_(DocumentShare.user_id == principal.user.id, DocumentShare.team_id.in_(team_ids))
            if team_ids
            else (DocumentShare.user_id == principal.user.id)
        )
        min_rank = ROLE_RANK[min_role]
        qualifying_roles = [r for r in GrantRole if ROLE_RANK[r] >= min_rank]
        shared_document_ids = (
            db.query(DocumentShare.document_id)
            .filter(share_clause, DocumentShare.role.in_(qualifying_roles))
            .scalar_subquery()
        )
        clauses.append(Document.id.in_(shared_document_ids))
    return query.filter(or_(*clauses))


def filter_wiki_pages_by_access(query, principal: Principal, db: Session, min_role: GrantRole = GrantRole.viewer):
    """RBAC scope filter for any query selecting from WikiPage. Wiki pages
    are purely scope-governed (no per-page owner or direct share), so this
    is filter_documents_by_access minus those two additive branches."""
    accessible = list_accessible_scope_ids(db, principal, min_role)
    if accessible is None:
        return query
    department_ids, project_ids, division_ids = accessible
    return query.filter(
        or_(
            WikiPage.department_id.in_(department_ids) if department_ids else false(),
            WikiPage.project_id.in_(project_ids) if project_ids else false(),
            WikiPage.division_id.in_(division_ids) if division_ids else false(),
        )
    )


def _thread_visibility_mode(db: Session) -> str:
    """Platform-wide, Superadmin-configurable toggle (PlatformSetting key
    "threads.visibility_mode") between "invite_only" and "document_access" —
    see has_thread_access. Defaults to "invite_only" when unset or invalid."""
    from app.models import PlatformSetting

    row = db.query(PlatformSetting).filter(PlatformSetting.key == "threads.visibility_mode").first()
    if row is not None and row.value_json in ("invite_only", "document_access"):
        return row.value_json
    return "invite_only"


def has_thread_access(db: Session, principal: Principal, thread: Thread) -> bool:
    """Binary (not ranked) access to a Thread. An explicit ThreadParticipant
    row (direct or via a Team) always grants access, in either visibility
    mode. In "document_access" mode, viewer+ access to any assigned document
    also grants access — re-evaluated live on every call, so a mention's
    ThreadParticipant row (see routers/threads.py) is what makes access
    durable against later changes to document permissions or to this mode."""
    if principal.is_service or principal.is_superadmin:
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
        has_document_access(db, principal, GrantRole.viewer, td.document) for td in thread.documents if td.document is not None
    )


def check_thread_access(db: Session, principal: Principal, thread: Thread) -> None:
    """Raises 403 unless the principal has access to this thread — see
    has_thread_access. Superadmins and service keys always pass."""
    if principal.is_service or principal.is_superadmin:
        return
    if not has_thread_access(db, principal, thread):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions for this thread")


def filter_threads_by_access(query, principal: Principal, db: Session):
    """SQL-level RBAC filter for any query selecting from Thread, for
    GET /threads. Two independent subqueries (participant threads, and — in
    document_access mode — threads whose documents the principal can view),
    combined with OR — no per-thread Python loop, so this stays O(1) queries
    regardless of thread count. Reuses filter_documents_by_access wholesale
    for the document-access branch rather than re-deriving its scope-id
    logic. Returns the query unmodified for superadmin/service principals."""
    if principal.is_service or principal.is_superadmin:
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
        accessible_document_ids = filter_documents_by_access(db.query(Document.id), principal, db, GrantRole.viewer).scalar_subquery()
        doc_access_thread_ids = (
            db.query(ThreadDocument.thread_id).filter(ThreadDocument.document_id.in_(accessible_document_ids)).scalar_subquery()
        )
        clauses.append(Thread.id.in_(doc_access_thread_ids))

    return query.filter(or_(*clauses))
