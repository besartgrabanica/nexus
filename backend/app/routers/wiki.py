import difflib
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_current_user
from app.core.permissions import (
    Scope,
    check_access,
    check_page_access,
    page_access,
    filter_wiki_pages_by_access,
    list_accessible_scope_ids,
)
from app.database import get_db
from app.models import (
    Department,
    Division,
    GrantRole,
    Project,
    User,
    WikiPage,
    WikiPageLink,
    WikiPageRevision,
    WikiTemplate,
)
from app.models.grant import ROLE_RANK
from app.schemas.wiki import (
    WikiBreadcrumbEntry,
    WikiDiffLine,
    WikiDiffOut,
    WikiPageCreate,
    WikiPageMove,
    WikiPageNode,
    WikiPageOut,
    WikiPageUpdate,
    WikiRevisionDetail,
    WikiRevisionOut,
    WikiRevisionRestore,
    WikiSearchResult,
    WikiSpaceOut,
    normalize_label,
)
from app.services.wiki_indexing import embed_wiki_page, sync_page_links
from app.services.wiki_watch import notify_page_watchers

# Access model: reading needs Viewer on the page's scope; every write
# (create, edit, move, delete, restore) needs Editor. Uploader is
# deliberately not enough to create a page — unlike a file upload, a page
# you can create but never correct afterwards is not a useful capability.
#
# Human users only (JWT). Service API keys are not accepted here: every
# write is attributed to a real person in the revision history.
router = APIRouter(prefix="/api/wiki", tags=["wiki"])


def get_wiki_principal(user: User = Depends(get_current_user)) -> Principal:
    return Principal(user=user)


def _now():
    return datetime.now(timezone.utc)


def _page_scope(page: WikiPage) -> Scope:
    return Scope(department_id=page.department_id, project_id=page.project_id, division_id=page.division_id)


def _scope_tuple(obj) -> tuple:
    return (obj.department_id, obj.project_id, obj.division_id)


def _can_edit_page(db: Session, principal: Principal, page: WikiPage) -> bool:
    """Editors can change any page; Authors the pages they created."""
    access = page_access(db, principal, page)  # already lifts an Author to Editor on their own page
    return access is not None and access.rank >= ROLE_RANK[GrantRole.editor]


def _check_can_edit_page(db: Session, principal: Principal, page: WikiPage) -> None:
    if not _can_edit_page(db, principal, page):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions for this page")


def _get_page_or_404(db: Session, page_id: uuid.UUID, *, for_update: bool = False) -> WikiPage:
    query = db.query(WikiPage).filter(WikiPage.id == page_id)
    if for_update:
        # Serializes concurrent writers on the same page so the
        # base_revision check below can't be passed by two saves at once.
        query = query.with_for_update()
    page = query.first()
    if not page:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Page not found")
    return page


def _get_readable_page(db: Session, principal: Principal, page_id: uuid.UUID) -> WikiPage:
    """Viewer access to a live page; a deleted page is visible only to
    those who could restore it (Editor), and is a 404 to everyone else."""
    page = _get_page_or_404(db, page_id)
    check_page_access(db, principal, GrantRole.reader, page)
    if page.deleted_at is not None and not _can_edit_page(db, principal, page):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Page not found")
    return page


def _get_writable_page(db: Session, principal: Principal, page_id: uuid.UUID) -> WikiPage:
    page = _get_page_or_404(db, page_id, for_update=True)
    _check_can_edit_page(db, principal, page)
    if page.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This page has been deleted; restore it first")
    return page


def _siblings(db: Session, scope_tuple: tuple, parent_page_id, exclude_id=None) -> list[WikiPage]:
    department_id, project_id, division_id = scope_tuple
    query = db.query(WikiPage).filter(
        WikiPage.deleted_at.is_(None),
        WikiPage.department_id == department_id,
        WikiPage.project_id == project_id,
        WikiPage.division_id == division_id,
        WikiPage.parent_page_id == parent_page_id,
    )
    if exclude_id is not None:
        query = query.filter(WikiPage.id != exclude_id)
    return query.order_by(WikiPage.position, WikiPage.created_at).all()


def _renumber(pages: list[WikiPage]) -> None:
    for index, sibling in enumerate(pages):
        if sibling.position != index:
            sibling.position = index


def _validate_parent(db: Session, parent_page_id: uuid.UUID, scope_tuple: tuple) -> WikiPage:
    parent = db.get(WikiPage, parent_page_id)
    if parent is None or parent.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent page not found")
    if _scope_tuple(parent) != scope_tuple:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Parent page must be in the same space")
    return parent


def _breadcrumb(db: Session, page: WikiPage, principal: Principal | None = None) -> list[WikiBreadcrumbEntry]:
    """The page's ancestors, top first. With a principal, the trail stops
    at the first parent they can't read — someone given one page deep in a
    space is not shown the titles of what lies above it."""
    trail = [WikiBreadcrumbEntry(id=page.id, title=page.title)]
    seen = {page.id}
    current = page
    while current.parent_page_id is not None and current.parent_page_id not in seen:
        current = db.get(WikiPage, current.parent_page_id)
        if current is None:
            break
        if principal is not None and page_access(db, principal, current) is None:
            break
        seen.add(current.id)
        trail.append(WikiBreadcrumbEntry(id=current.id, title=current.title))
    trail.reverse()
    return trail


def _page_out(db: Session, principal: Principal, page: WikiPage) -> WikiPageOut:
    return WikiPageOut(
        **WikiPageNode.model_validate(page).model_dump(),
        content=page.content,
        created_by=page.created_by,
        created_at=page.created_at,
        can_edit=_can_edit_page(db, principal, page),
        breadcrumb=_breadcrumb(db, page, principal),
        restricted=page.restricted,
    )


def _write_revision(db: Session, page: WikiPage, *, title: str, content: str, actor: str, change_note: str | None) -> None:
    """Applies new title/content to the page as its next revision, rebuilds
    its outgoing links, and marks it for re-embedding. Caller commits."""
    page.title = title
    page.content = content
    page.revision_number = (page.revision_number or 0) + 1
    page.updated_by = actor
    page.updated_at = _now()
    page.embedding_status = "pending"
    db.add(
        WikiPageRevision(
            page_id=page.id,
            revision_number=page.revision_number,
            title=title,
            content=content,
            change_note=change_note,
            created_by=actor,
        )
    )
    db.flush()
    sync_page_links(db, page)


def _notify_page_updated(
    db: Session, principal: Principal, page: WikiPage, background_tasks: BackgroundTasks, change_note: str | None
) -> None:
    summary = f'{principal.user.email} edited the page "{page.title}" (revision {page.revision_number}).'
    if change_note:
        summary += f"\nNote: {change_note}"
    notify_page_watchers(
        db,
        page=page,
        event_type="page_updated",
        summary=summary,
        actor_user_id=principal.user.id,
        background_tasks=background_tasks,
    )


def _check_base_revision(page: WikiPage, base_revision: int) -> None:
    if base_revision != page.revision_number:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"This page was changed by {page.updated_by} since you opened it "
                f"(you have revision {base_revision}, current is {page.revision_number})"
            ),
        )


# --- spaces -----------------------------------------------------------------


@router.get("/spaces", response_model=list[WikiSpaceOut])
def list_spaces(principal: Principal = Depends(get_wiki_principal), db: Session = Depends(get_db)):
    """Every department/project/division the caller can read wiki pages in."""
    viewable = list_accessible_scope_ids(db, principal, GrantRole.reader)
    # "can_edit" on a space means: may add pages to it (Author and up).
    editable = list_accessible_scope_ids(db, principal, GrantRole.author)

    def _visible(model, index):
        query = db.query(model)
        if viewable is not None:
            ids = viewable[index]
            if not ids:
                return []
            query = query.filter(model.id.in_(ids))
        return query.order_by(model.name).all()

    def _editable(index, node_id) -> bool:
        return editable is None or node_id in editable[index]

    def _counts(column):
        rows = (
            db.query(column, func.count(WikiPage.id))
            .filter(WikiPage.deleted_at.is_(None), column.isnot(None))
            .group_by(column)
            .all()
        )
        return dict(rows)

    department_counts = _counts(WikiPage.department_id)
    project_counts = _counts(WikiPage.project_id)
    division_counts = _counts(WikiPage.division_id)

    spaces: list[WikiSpaceOut] = []
    for department in _visible(Department, 0):
        spaces.append(
            WikiSpaceOut(
                type="department",
                id=department.id,
                name=department.name,
                can_edit=_editable(0, department.id),
                page_count=department_counts.get(department.id, 0),
            )
        )
    for project in _visible(Project, 1):
        spaces.append(
            WikiSpaceOut(
                type="project",
                id=project.id,
                name=project.name,
                can_edit=_editable(1, project.id),
                page_count=project_counts.get(project.id, 0),
            )
        )

    divisions = _visible(Division, 2)
    if divisions:
        department_names = dict(db.query(Department.id, Department.name).all())
        project_names = dict(db.query(Project.id, Project.name).all())
        for division in divisions:
            in_department = division.department_id is not None
            parent_id = division.department_id if in_department else division.project_id
            spaces.append(
                WikiSpaceOut(
                    type="division",
                    id=division.id,
                    name=division.name,
                    parent_type="department" if in_department else "project",
                    parent_id=parent_id,
                    parent_name=(department_names if in_department else project_names).get(parent_id),
                    can_edit=_editable(2, division.id),
                    page_count=division_counts.get(division.id, 0),
                )
            )
    return spaces


# --- collection reads (declared before /pages/{page_id}) --------------------


@router.get("/pages", response_model=list[WikiPageNode])
def list_pages(
    department_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    division_id: uuid.UUID | None = None,
    label: str | None = Query(None, max_length=200, description="Only pages carrying this label"),
    principal: Principal = Depends(get_wiki_principal),
    db: Session = Depends(get_db),
):
    """Flat, content-free list of live pages — the client builds the tree
    from parent_page_id/position. Filter to one space with a scope param,
    and/or to one label."""
    query = db.query(WikiPage).filter(WikiPage.deleted_at.is_(None))
    if label is not None:
        query = query.filter(WikiPage.labels.contains([normalize_label(label)]))
    if department_id:
        query = query.filter(WikiPage.department_id == department_id)
    if project_id:
        query = query.filter(WikiPage.project_id == project_id)
    if division_id:
        query = query.filter(WikiPage.division_id == division_id)
    query = filter_wiki_pages_by_access(query, principal, db)
    return query.order_by(WikiPage.position, WikiPage.title).all()


@router.get("/pages/recent", response_model=list[WikiPageNode])
def list_recent_pages(
    limit: int = Query(10, ge=1, le=50),
    principal: Principal = Depends(get_wiki_principal),
    db: Session = Depends(get_db),
):
    query = db.query(WikiPage).filter(WikiPage.deleted_at.is_(None))
    query = filter_wiki_pages_by_access(query, principal, db)
    return query.order_by(WikiPage.updated_at.desc()).limit(limit).all()


@router.get("/pages/deleted", response_model=list[WikiPageNode])
def list_deleted_pages(
    department_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    division_id: uuid.UUID | None = None,
    principal: Principal = Depends(get_wiki_principal),
    db: Session = Depends(get_db),
):
    """Deleted pages the caller could restore (Editor on the space)."""
    query = db.query(WikiPage).filter(WikiPage.deleted_at.isnot(None))
    if department_id:
        query = query.filter(WikiPage.department_id == department_id)
    if project_id:
        query = query.filter(WikiPage.project_id == project_id)
    if division_id:
        query = query.filter(WikiPage.division_id == division_id)
    query = filter_wiki_pages_by_access(query, principal, db, GrantRole.editor)
    return query.order_by(WikiPage.deleted_at.desc()).all()


@router.get("/search", response_model=list[WikiSearchResult])
def search_pages(
    q: str = Query(min_length=1, max_length=200),
    principal: Principal = Depends(get_wiki_principal),
    db: Session = Depends(get_db),
):
    tsquery = func.websearch_to_tsquery("english", q)
    rank = func.ts_rank(WikiPage.search_tsv, tsquery)
    # StartSel/StopSel blanked for the same reason as document search: the
    # snippet is rendered as plain text, never as HTML.
    headline = func.ts_headline(
        "english", WikiPage.content, tsquery, "MaxFragments=2,MinWords=5,MaxWords=15,StartSel=,StopSel="
    )
    # A query that is exactly one of a page's labels finds that page too
    # (ranked below text matches, since ts_rank is 0 for it).
    query = (
        db.query(WikiPage, headline.label("snippet"), rank.label("rank"))
        .filter(WikiPage.deleted_at.is_(None))
        .filter(or_(WikiPage.search_tsv.op("@@")(tsquery), WikiPage.labels.contains([normalize_label(q)])))
    )
    query = filter_wiki_pages_by_access(query, principal, db)
    rows = query.order_by(rank.desc(), WikiPage.updated_at.desc()).limit(50).all()
    return [
        WikiSearchResult(**WikiPageNode.model_validate(page).model_dump(), snippet=snippet or None)
        for page, snippet, _rank in rows
    ]


# --- single page ------------------------------------------------------------


@router.post("/pages", response_model=WikiPageOut)
def create_page(
    payload: WikiPageCreate,
    background_tasks: BackgroundTasks,
    principal: Principal = Depends(get_wiki_principal),
    db: Session = Depends(get_db),
):
    scope = Scope(department_id=payload.department_id, project_id=payload.project_id, division_id=payload.division_id)
    scope_tuple = (payload.department_id, payload.project_id, payload.division_id)
    if payload.parent_page_id is not None:
        # A sub-page needs Author on the page it goes under (which is what
        # the space gives, unless that page is restricted or has grants).
        parent = db.get(WikiPage, payload.parent_page_id)
        if parent is not None:
            check_page_access(db, principal, GrantRole.author, parent)
        _validate_parent(db, payload.parent_page_id, scope_tuple)
    else:
        check_access(db, principal, GrantRole.author, scope)

    content = payload.content
    if payload.template_id is not None:
        # Usable here: a tool-wide template, or one of this very unit. Anything
        # else is "not found" — including another unit's, whose existence is
        # none of the caller's business.
        template = db.get(WikiTemplate, payload.template_id)
        if template is None or not (template.is_global or _scope_tuple(template) == scope_tuple):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")
        if not content.strip():
            content = template.content

    actor = principal.user.email
    page = WikiPage(
        title=payload.title,
        content="",
        parent_page_id=payload.parent_page_id,
        position=len(_siblings(db, scope_tuple, payload.parent_page_id)),
        department_id=payload.department_id,
        project_id=payload.project_id,
        division_id=payload.division_id,
        revision_number=0,
        created_by=actor,
        created_by_id=principal.user.id,
        updated_by=actor,
    )
    db.add(page)
    db.flush()
    _write_revision(db, page, title=payload.title, content=content, actor=actor, change_note=None)
    db.commit()
    db.refresh(page)
    background_tasks.add_task(embed_wiki_page, page.id)
    # Reaches people watching a page above this one "including sub-pages".
    notify_page_watchers(
        db,
        page=page,
        event_type="page_created",
        summary=f'{actor} created the page "{page.title}".',
        actor_user_id=principal.user.id,
        background_tasks=background_tasks,
    )
    return _page_out(db, principal, page)


@router.get("/pages/{page_id}", response_model=WikiPageOut)
def get_page(page_id: uuid.UUID, principal: Principal = Depends(get_wiki_principal), db: Session = Depends(get_db)):
    page = _get_readable_page(db, principal, page_id)
    return _page_out(db, principal, page)


@router.put("/pages/{page_id}", response_model=WikiPageOut)
def update_page(
    page_id: uuid.UUID,
    payload: WikiPageUpdate,
    background_tasks: BackgroundTasks,
    principal: Principal = Depends(get_wiki_principal),
    db: Session = Depends(get_db),
):
    page = _get_writable_page(db, principal, page_id)
    _check_base_revision(page, payload.base_revision)

    if payload.title == page.title and payload.content == page.content:
        return _page_out(db, principal, page)  # nothing changed — no empty revision

    _write_revision(
        db,
        page,
        title=payload.title,
        content=payload.content,
        actor=principal.user.email,
        change_note=(payload.change_note or "").strip() or None,
    )
    db.commit()
    db.refresh(page)
    background_tasks.add_task(embed_wiki_page, page.id)
    _notify_page_updated(db, principal, page, background_tasks, (payload.change_note or "").strip() or None)
    return _page_out(db, principal, page)


@router.post("/pages/{page_id}/move", response_model=WikiPageOut)
def move_page(
    page_id: uuid.UUID,
    payload: WikiPageMove,
    principal: Principal = Depends(get_wiki_principal),
    db: Session = Depends(get_db),
):
    """Re-parents and/or re-orders a page within its own space. Its
    sub-pages move with it. Moving between spaces is not supported."""
    page = _get_writable_page(db, principal, page_id)
    scope_tuple = _scope_tuple(page)

    if payload.parent_page_id is not None:
        if payload.parent_page_id == page.id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A page cannot be its own parent")
        parent = _validate_parent(db, payload.parent_page_id, scope_tuple)
        check_page_access(db, principal, GrantRole.author, parent)
        ancestor_ids = {entry.id for entry in _breadcrumb(db, parent)}
        if page.id in ancestor_ids:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot move a page under one of its own sub-pages")

    old_parent_id = page.parent_page_id
    new_siblings = _siblings(db, scope_tuple, payload.parent_page_id, exclude_id=page.id)
    index = len(new_siblings) if payload.position is None else min(payload.position, len(new_siblings))
    new_siblings.insert(index, page)
    page.parent_page_id = payload.parent_page_id
    _renumber(new_siblings)
    if old_parent_id != payload.parent_page_id:
        _renumber(_siblings(db, scope_tuple, old_parent_id, exclude_id=page.id))

    db.commit()
    db.refresh(page)
    return _page_out(db, principal, page)


@router.delete("/pages/{page_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_page(page_id: uuid.UUID, principal: Principal = Depends(get_wiki_principal), db: Session = Depends(get_db)):
    """Soft delete — the page and its history stay restorable. Refused
    while the page still has sub-pages, so nothing is orphaned or silently
    taken down with it."""
    page = _get_writable_page(db, principal, page_id)
    has_children = (
        db.query(WikiPage.id).filter(WikiPage.parent_page_id == page.id, WikiPage.deleted_at.is_(None)).first() is not None
    )
    if has_children:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This page has sub-pages; move or delete them first",
        )
    page.deleted_at = _now()
    page.deleted_by = principal.user.email
    db.flush()
    _renumber(_siblings(db, _scope_tuple(page), page.parent_page_id))
    db.commit()


@router.post("/pages/{page_id}/restore", response_model=WikiPageOut)
def restore_page(page_id: uuid.UUID, principal: Principal = Depends(get_wiki_principal), db: Session = Depends(get_db)):
    page = _get_page_or_404(db, page_id, for_update=True)
    _check_can_edit_page(db, principal, page)
    if page.deleted_at is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Page is not deleted")

    # If the old parent has itself been deleted since, come back at the top
    # level of the space rather than under an invisible page.
    if page.parent_page_id is not None:
        parent = db.get(WikiPage, page.parent_page_id)
        if parent is None or parent.deleted_at is not None:
            page.parent_page_id = None
    page.position = len(_siblings(db, _scope_tuple(page), page.parent_page_id, exclude_id=page.id))
    page.deleted_at = None
    page.deleted_by = None
    db.commit()
    db.refresh(page)
    return _page_out(db, principal, page)


@router.get("/pages/{page_id}/backlinks", response_model=list[WikiPageNode])
def list_backlinks(page_id: uuid.UUID, principal: Principal = Depends(get_wiki_principal), db: Session = Depends(get_db)):
    """Live pages that link to this one — only those the caller can read."""
    page = _get_readable_page(db, principal, page_id)
    source_ids = db.query(WikiPageLink.source_page_id).filter(WikiPageLink.target_page_id == page.id).scalar_subquery()
    query = db.query(WikiPage).filter(WikiPage.id.in_(source_ids), WikiPage.deleted_at.is_(None))
    query = filter_wiki_pages_by_access(query, principal, db)
    return query.order_by(WikiPage.title).all()


# --- history ----------------------------------------------------------------


def _get_revision_or_404(db: Session, page: WikiPage, revision_number: int) -> WikiPageRevision:
    revision = (
        db.query(WikiPageRevision)
        .filter(WikiPageRevision.page_id == page.id, WikiPageRevision.revision_number == revision_number)
        .first()
    )
    if revision is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Revision not found")
    return revision


@router.get("/pages/{page_id}/revisions", response_model=list[WikiRevisionOut])
def list_revisions(page_id: uuid.UUID, principal: Principal = Depends(get_wiki_principal), db: Session = Depends(get_db)):
    page = _get_readable_page(db, principal, page_id)
    return (
        db.query(WikiPageRevision)
        .filter(WikiPageRevision.page_id == page.id)
        .order_by(WikiPageRevision.revision_number.desc())
        .all()
    )


@router.get("/pages/{page_id}/revisions/{revision_number}", response_model=WikiRevisionDetail)
def get_revision(
    page_id: uuid.UUID,
    revision_number: int,
    principal: Principal = Depends(get_wiki_principal),
    db: Session = Depends(get_db),
):
    page = _get_readable_page(db, principal, page_id)
    return _get_revision_or_404(db, page, revision_number)


@router.get("/pages/{page_id}/revisions/{revision_number}/diff", response_model=WikiDiffOut)
def diff_revision(
    page_id: uuid.UUID,
    revision_number: int,
    against: int | None = Query(None, description="Revision to compare from; defaults to the one before"),
    principal: Principal = Depends(get_wiki_principal),
    db: Session = Depends(get_db),
):
    """Line diff of a revision against an earlier one (by default its
    immediate predecessor; the first revision diffs against nothing)."""
    page = _get_readable_page(db, principal, page_id)
    target = _get_revision_or_404(db, page, revision_number)
    base_number = against if against is not None else revision_number - 1
    base = _get_revision_or_404(db, page, base_number) if base_number >= 1 else None

    old_lines = base.content.splitlines() if base else []
    new_lines = target.content.splitlines()
    lines: list[WikiDiffLine] = []
    matcher = difflib.SequenceMatcher(a=old_lines, b=new_lines, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            lines.extend(WikiDiffLine(op="equal", text=text) for text in old_lines[i1:i2])
            continue
        lines.extend(WikiDiffLine(op="remove", text=text) for text in old_lines[i1:i2])
        lines.extend(WikiDiffLine(op="add", text=text) for text in new_lines[j1:j2])

    return WikiDiffOut(
        from_revision=base.revision_number if base else None,
        to_revision=target.revision_number,
        from_title=base.title if base else None,
        to_title=target.title,
        lines=lines,
    )


@router.post("/pages/{page_id}/revisions/{revision_number}/restore", response_model=WikiPageOut)
def restore_revision(
    page_id: uuid.UUID,
    revision_number: int,
    payload: WikiRevisionRestore,
    background_tasks: BackgroundTasks,
    principal: Principal = Depends(get_wiki_principal),
    db: Session = Depends(get_db),
):
    """Makes an old revision current again by saving it as a *new*
    revision — history is only ever appended to, never rewritten."""
    page = _get_writable_page(db, principal, page_id)
    _check_base_revision(page, payload.base_revision)
    revision = _get_revision_or_404(db, page, revision_number)
    if revision.title == page.title and revision.content == page.content:
        return _page_out(db, principal, page)

    _write_revision(
        db,
        page,
        title=revision.title,
        content=revision.content,
        actor=principal.user.email,
        change_note=f"Restored revision {revision.revision_number}",
    )
    db.commit()
    db.refresh(page)
    background_tasks.add_task(embed_wiki_page, page.id)
    _notify_page_updated(db, principal, page, background_tasks, f"Restored revision {revision.revision_number}")
    return _page_out(db, principal, page)
