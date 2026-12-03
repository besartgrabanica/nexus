"""Wiki, beyond the pages themselves: comments, labels, templates, watching,
PDF export, embedded Nexus files and the small tree helpers the UI's live
blocks need. Same rules as app.routers.wiki — signed-in people only, every
read and write decided by page_access/document_access for the caller, and
nothing that would reveal a page or file they can't read."""
import re
import uuid
from datetime import datetime, timezone
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.core.auth_deps import Principal
from app.core.permissions import (
    Scope,
    check_page_access,
    check_unit_admin,
    document_access,
    filter_documents_by_access,
    filter_wiki_pages_by_access,
    has_access,
    page_access,
)
from app.database import get_db
from app.models import (
    Department,
    Division,
    Document,
    DocumentVersion,
    GrantRole,
    Project,
    WikiPage,
    WikiPageComment,
    WikiPageLink,
    WikiPageWatch,
    WikiTemplate,
)
from app.models.grant import ROLE_RANK
from app.routers.wiki import (
    _breadcrumb,
    _can_edit_page,
    _get_readable_page,
    _get_writable_page,
    _page_out,
    get_wiki_principal,
)
from app.schemas.wiki import (
    WikiBreadcrumbEntry,
    WikiCommentCreate,
    WikiCommentOut,
    WikiCommentThreadOut,
    WikiCommentUpdate,
    WikiDocumentPageRef,
    WikiEmbedResolved,
    WikiEmbedResolveRequest,
    WikiEmbedUnavailable,
    WikiLabelCount,
    WikiLabelsUpdate,
    WikiPageNode,
    WikiPageOut,
    WikiTemplateCreate,
    WikiTemplateOut,
    WikiTemplateSummary,
    WikiTemplateUpdate,
    WikiWatchedPage,
    WikiWatchSet,
    WikiWatchStatus,
)
from app.services.wiki_indexing import extract_embeds, extract_linked_document_ids
from app.services.wiki_pdf import render_page_pdf
from app.services.wiki_watch import notify_page_watchers, page_ancestors

router = APIRouter(prefix="/api/wiki", tags=["wiki"])
# The one route that lives under /api/documents (a document's "used in
# pages"); kept here because it is about pages and is human-only like them.
documents_router = APIRouter(prefix="/api/documents", tags=["wiki"])


def _now():
    return datetime.now(timezone.utc)


def _scope_filter(query, model, department_id, project_id, division_id):
    if department_id:
        query = query.filter(model.department_id == department_id)
    if project_id:
        query = query.filter(model.project_id == project_id)
    if division_id:
        query = query.filter(model.division_id == division_id)
    return query


# --- child pages ------------------------------------------------------------


@router.get("/pages/{page_id}/children", response_model=list[WikiPageNode])
def list_child_pages(page_id: uuid.UUID, principal: Principal = Depends(get_wiki_principal), db: Session = Depends(get_db)):
    """The page's direct, live sub-pages the caller can read, in tree order."""
    page = _get_readable_page(db, principal, page_id)
    query = db.query(WikiPage).filter(WikiPage.parent_page_id == page.id, WikiPage.deleted_at.is_(None))
    query = filter_wiki_pages_by_access(query, principal, db)
    return query.order_by(WikiPage.position, WikiPage.title).all()


# --- labels -----------------------------------------------------------------


@router.put("/pages/{page_id}/labels", response_model=WikiPageOut)
def set_page_labels(
    page_id: uuid.UUID,
    payload: WikiLabelsUpdate,
    principal: Principal = Depends(get_wiki_principal),
    db: Session = Depends(get_db),
):
    """Replaces the page's labels. Whoever can edit the page can label it.
    Labels are not part of the revision history and don't count as an edit
    (no new revision, no "last updated" change, no notification)."""
    page = _get_writable_page(db, principal, page_id)
    page.labels = payload.labels
    db.commit()
    db.refresh(page)
    return _page_out(db, principal, page)


@router.get("/labels", response_model=list[WikiLabelCount])
def list_labels(
    department_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    division_id: uuid.UUID | None = None,
    principal: Principal = Depends(get_wiki_principal),
    db: Session = Depends(get_db),
):
    """Every label in use with the number of live pages carrying it —
    counting only pages the caller can read, so a label that exists solely
    on pages hidden from them is not listed at all."""
    query = db.query(WikiPage.labels).filter(WikiPage.deleted_at.is_(None), func.cardinality(WikiPage.labels) > 0)
    query = _scope_filter(query, WikiPage, department_id, project_id, division_id)
    query = filter_wiki_pages_by_access(query, principal, db)
    counts: dict[str, int] = {}
    for (labels,) in query.all():
        for label in set(labels or []):
            counts[label] = counts.get(label, 0) + 1
    return [WikiLabelCount(label=label, page_count=count) for label, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]


# --- comments ---------------------------------------------------------------


def _may_write_comments(db: Session, principal: Principal, page: WikiPage) -> bool:
    """Anyone who can read the page can take part in its comments — except
    an Auditor who is there only as an Auditor. They read everything and
    change nothing; an Auditor comments only where a unit has made them at
    least an Author, like any other contributor."""
    access = page_access(db, principal, page)
    if access is None:
        return False
    if principal.is_auditor and access.rank < ROLE_RANK[GrantRole.author]:
        return False
    return True


def _commentable_page(db: Session, principal: Principal, page_id: uuid.UUID) -> WikiPage:
    page = _get_readable_page(db, principal, page_id)
    if not _may_write_comments(db, principal, page):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Auditors can read comments but not write them")
    if page.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This page has been deleted; restore it first")
    return page


def _get_comment_or_404(db: Session, page: WikiPage, comment_id: uuid.UUID) -> WikiPageComment:
    comment = db.get(WikiPageComment, comment_id)
    if comment is None or comment.page_id != page.id or comment.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found")
    return comment


class _CommentView:
    """What the caller may do with the comments of one page."""

    def __init__(self, db: Session, principal: Principal, page: WikiPage):
        self.user_id = principal.user.id
        self.may_write = _may_write_comments(db, principal, page) and page.deleted_at is None
        self.is_editor = _can_edit_page(db, principal, page) and page.deleted_at is None

    def _own(self, comment: WikiPageComment) -> bool:
        return self.may_write and comment.author_id is not None and comment.author_id == self.user_id

    def can_edit(self, comment: WikiPageComment) -> bool:
        return comment.deleted_at is None and self._own(comment)

    def can_delete(self, comment: WikiPageComment) -> bool:
        return comment.deleted_at is None and (self._own(comment) or self.is_editor)

    def can_resolve(self, thread: WikiPageComment) -> bool:
        return thread.parent_comment_id is None and (self._own(thread) or self.is_editor)

    def comment(self, comment: WikiPageComment) -> dict:
        deleted = comment.deleted_at is not None
        return dict(
            id=comment.id,
            page_id=comment.page_id,
            parent_comment_id=comment.parent_comment_id,
            author_id=None if deleted else comment.author_id,
            author_name=None if deleted else comment.author_name,
            body="" if deleted else comment.body,
            created_at=comment.created_at,
            edited_at=None if deleted else comment.edited_at,
            deleted=deleted,
            can_edit=self.can_edit(comment),
            can_delete=self.can_delete(comment),
        )

    def thread(self, thread: WikiPageComment, replies: list[WikiPageComment]) -> WikiCommentThreadOut:
        return WikiCommentThreadOut(
            **self.comment(thread),
            anchor_text=None if thread.deleted_at is not None else thread.anchor_text,
            resolved=thread.resolved_at is not None,
            resolved_at=thread.resolved_at,
            resolved_by=thread.resolved_by,
            can_resolve=self.can_resolve(thread),
            replies=[WikiCommentOut(**self.comment(reply)) for reply in replies],
        )


def _thread_out(db: Session, principal: Principal, page: WikiPage, thread: WikiPageComment) -> WikiCommentThreadOut:
    replies = (
        db.query(WikiPageComment)
        .filter(WikiPageComment.parent_comment_id == thread.id, WikiPageComment.deleted_at.is_(None))
        .order_by(WikiPageComment.created_at, WikiPageComment.id)
        .all()
    )
    return _CommentView(db, principal, page).thread(thread, replies)


@router.get("/pages/{page_id}/comments", response_model=list[WikiCommentThreadOut])
def list_comments(
    page_id: uuid.UUID,
    state: str = Query("all", pattern="^(all|open|resolved)$"),
    principal: Principal = Depends(get_wiki_principal),
    db: Session = Depends(get_db),
):
    """The page's comment threads, oldest first, each with its replies.
    Deleted replies are left out; a deleted comment that still has replies
    stays as an empty placeholder (`deleted: true`) so they keep their place."""
    page = _get_readable_page(db, principal, page_id)
    rows = (
        db.query(WikiPageComment)
        .filter(WikiPageComment.page_id == page.id)
        .order_by(WikiPageComment.created_at, WikiPageComment.id)
        .all()
    )
    replies: dict[uuid.UUID, list[WikiPageComment]] = {}
    for row in rows:
        if row.parent_comment_id is not None and row.deleted_at is None:
            replies.setdefault(row.parent_comment_id, []).append(row)

    view = _CommentView(db, principal, page)
    threads: list[WikiCommentThreadOut] = []
    for row in rows:
        if row.parent_comment_id is not None:
            continue
        if row.deleted_at is not None and not replies.get(row.id):
            continue
        resolved = row.resolved_at is not None
        if (state == "open" and resolved) or (state == "resolved" and not resolved):
            continue
        threads.append(view.thread(row, replies.get(row.id, [])))
    return threads


@router.post("/pages/{page_id}/comments", response_model=WikiCommentThreadOut)
def add_comment(
    page_id: uuid.UUID,
    payload: WikiCommentCreate,
    background_tasks: BackgroundTasks,
    principal: Principal = Depends(get_wiki_principal),
    db: Session = Depends(get_db),
):
    """Adds a comment, or — with parent_comment_id — a reply. Returns the
    whole thread it now belongs to."""
    page = _commentable_page(db, principal, page_id)
    user = principal.user

    thread = None
    if payload.parent_comment_id is not None:
        parent = _get_comment_or_404(db, page, payload.parent_comment_id)
        # One level only: a reply to a reply joins the same thread.
        thread = parent if parent.parent_comment_id is None else db.get(WikiPageComment, parent.parent_comment_id)
        if thread is None or thread.deleted_at is not None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found")

    comment = WikiPageComment(
        page_id=page.id,
        parent_comment_id=thread.id if thread is not None else None,
        author_id=user.id,
        author_name=user.full_name or user.email,
        body=payload.body,
        anchor_text=payload.anchor_text if thread is None else None,
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)

    excerpt = comment.body if len(comment.body) <= 300 else comment.body[:297] + "..."
    notify_page_watchers(
        db,
        page=page,
        event_type="comment_added",
        summary=f'{comment.author_name} {"replied to a comment" if thread is not None else "commented"} on the page "{page.title}":\n\n{excerpt}',
        actor_user_id=user.id,
        background_tasks=background_tasks,
    )
    return _thread_out(db, principal, page, thread if thread is not None else comment)


@router.patch("/pages/{page_id}/comments/{comment_id}", response_model=WikiCommentThreadOut)
def edit_comment(
    page_id: uuid.UUID,
    comment_id: uuid.UUID,
    payload: WikiCommentUpdate,
    principal: Principal = Depends(get_wiki_principal),
    db: Session = Depends(get_db),
):
    """Changes the text of the caller's own comment."""
    page = _commentable_page(db, principal, page_id)
    comment = _get_comment_or_404(db, page, comment_id)
    if comment.author_id is None or comment.author_id != principal.user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only edit your own comments")
    if payload.body != comment.body:
        comment.body = payload.body
        comment.edited_at = _now()
        db.commit()
        db.refresh(comment)
    thread = comment if comment.parent_comment_id is None else db.get(WikiPageComment, comment.parent_comment_id)
    return _thread_out(db, principal, page, thread)


@router.delete("/pages/{page_id}/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_comment(
    page_id: uuid.UUID,
    comment_id: uuid.UUID,
    principal: Principal = Depends(get_wiki_principal),
    db: Session = Depends(get_db),
):
    """Removes the caller's own comment, or — for an Editor of the page —
    anyone's. Soft: replies under a removed comment stay."""
    page = _get_readable_page(db, principal, page_id)
    comment = _get_comment_or_404(db, page, comment_id)
    if not _CommentView(db, principal, page).can_delete(comment):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Only the comment's author or an Editor of the page can delete it"
        )
    comment.deleted_at = _now()
    comment.deleted_by = principal.user.email
    db.commit()


def _set_resolved(db: Session, principal: Principal, page_id: uuid.UUID, comment_id: uuid.UUID, resolved: bool) -> WikiCommentThreadOut:
    page = _get_readable_page(db, principal, page_id)
    thread = db.get(WikiPageComment, comment_id)
    if thread is None or thread.page_id != page.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found")
    if thread.parent_comment_id is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only a thread (a top-level comment) can be resolved")
    if not _CommentView(db, principal, page).can_resolve(thread):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the thread's author or an Editor of the page can resolve or reopen it",
        )
    if resolved != (thread.resolved_at is not None):
        thread.resolved_at = _now() if resolved else None
        thread.resolved_by = principal.user.email if resolved else None
        db.commit()
        db.refresh(thread)
    return _thread_out(db, principal, page, thread)


@router.post("/pages/{page_id}/comments/{comment_id}/resolve", response_model=WikiCommentThreadOut)
def resolve_thread(
    page_id: uuid.UUID, comment_id: uuid.UUID, principal: Principal = Depends(get_wiki_principal), db: Session = Depends(get_db)
):
    return _set_resolved(db, principal, page_id, comment_id, True)


@router.post("/pages/{page_id}/comments/{comment_id}/reopen", response_model=WikiCommentThreadOut)
def reopen_thread(
    page_id: uuid.UUID, comment_id: uuid.UUID, principal: Principal = Depends(get_wiki_principal), db: Session = Depends(get_db)
):
    return _set_resolved(db, principal, page_id, comment_id, False)


# --- templates --------------------------------------------------------------


def _one_scope(department_id, project_id, division_id) -> Scope | None:
    count = sum(1 for v in (department_id, project_id, division_id) if v is not None)
    if count > 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="At most one of department_id/project_id/division_id may be set"
        )
    return Scope(department_id=department_id, project_id=project_id, division_id=division_id) if count else None


def _template_scope(template: WikiTemplate) -> Scope | None:
    if template.is_global:
        return None
    return Scope(department_id=template.department_id, project_id=template.project_id, division_id=template.division_id)


def _can_manage_templates(db: Session, principal: Principal, scope: Scope | None) -> bool:
    """Tool-wide templates: Administrators. A unit's: its Managers (and
    Administrators, as with everything else about a unit's setup)."""
    if principal.is_administrator:
        return True
    return scope is not None and has_access(db, principal, GrantRole.manager, scope)


def _can_use_unit_templates(db: Session, principal: Principal, scope: Scope) -> bool:
    """Whoever can create a page somewhere in the unit — Author on the unit
    itself, or on at least one page in it — plus those who manage its templates."""
    if _can_manage_templates(db, principal, scope) or has_access(db, principal, GrantRole.author, scope):
        return True
    query = db.query(WikiPage.id).filter(WikiPage.deleted_at.is_(None))
    query = _scope_filter(query, WikiPage, scope.department_id, scope.project_id, scope.division_id)
    return filter_wiki_pages_by_access(query, principal, db, GrantRole.author).first() is not None


def _template_fields(db: Session, principal: Principal, template: WikiTemplate) -> dict:
    return dict(
        id=template.id,
        name=template.name,
        description=template.description,
        scope="global" if template.is_global else "unit",
        department_id=template.department_id,
        project_id=template.project_id,
        division_id=template.division_id,
        updated_by=template.updated_by,
        updated_at=template.updated_at,
        can_manage=_can_manage_templates(db, principal, _template_scope(template)),
    )


def _template_out(db: Session, principal: Principal, template: WikiTemplate) -> WikiTemplateOut:
    return WikiTemplateOut(**_template_fields(db, principal, template), content=template.content)


def _get_visible_template(db: Session, principal: Principal, template_id: uuid.UUID) -> WikiTemplate:
    """404 both for a template that doesn't exist and for a unit's template
    the caller has no business seeing."""
    template = db.get(WikiTemplate, template_id)
    scope = _template_scope(template) if template is not None else None
    if template is None or (scope is not None and not _can_use_unit_templates(db, principal, scope)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")
    return template


def _global_templates(db: Session):
    return db.query(WikiTemplate).filter(
        WikiTemplate.department_id.is_(None), WikiTemplate.project_id.is_(None), WikiTemplate.division_id.is_(None)
    )


@router.get("/templates", response_model=list[WikiTemplateSummary])
def list_templates(
    department_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    division_id: uuid.UUID | None = None,
    principal: Principal = Depends(get_wiki_principal),
    db: Session = Depends(get_db),
):
    """Tool-wide templates, plus — when a unit is named — that unit's own.
    Content-free; fetch one template for its content."""
    scope = _one_scope(department_id, project_id, division_id)
    templates = _global_templates(db).order_by(WikiTemplate.name).all()
    if scope is not None:
        if not _can_use_unit_templates(db, principal, scope):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions for this scope")
        unit = _scope_filter(db.query(WikiTemplate), WikiTemplate, department_id, project_id, division_id)
        templates += unit.order_by(WikiTemplate.name).all()
    return [WikiTemplateSummary(**_template_fields(db, principal, template)) for template in templates]


@router.post("/templates", response_model=WikiTemplateOut)
def create_template(payload: WikiTemplateCreate, principal: Principal = Depends(get_wiki_principal), db: Session = Depends(get_db)):
    scope = _one_scope(payload.department_id, payload.project_id, payload.division_id)
    if scope is None:
        if not principal.user.is_administrator:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only Administrators manage tool-wide templates")
    else:
        check_unit_admin(db, principal, scope)
        model, unit_id = (
            (Department, scope.department_id)
            if scope.department_id is not None
            else (Project, scope.project_id) if scope.project_id is not None else (Division, scope.division_id)
        )
        if db.get(model, unit_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unit not found")

    actor = principal.user.email
    template = WikiTemplate(
        name=payload.name,
        description=payload.description.strip(),
        content=payload.content,
        department_id=payload.department_id,
        project_id=payload.project_id,
        division_id=payload.division_id,
        created_by=actor,
        updated_by=actor,
    )
    db.add(template)
    db.commit()
    db.refresh(template)
    return _template_out(db, principal, template)


@router.get("/templates/{template_id}", response_model=WikiTemplateOut)
def get_template(template_id: uuid.UUID, principal: Principal = Depends(get_wiki_principal), db: Session = Depends(get_db)):
    return _template_out(db, principal, _get_visible_template(db, principal, template_id))


def _get_manageable_template(db: Session, principal: Principal, template_id: uuid.UUID) -> WikiTemplate:
    template = _get_visible_template(db, principal, template_id)
    if not _can_manage_templates(db, principal, _template_scope(template)):
        detail = "Only Administrators manage tool-wide templates" if template.is_global else "Only the unit's Managers manage its templates"
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)
    return template


@router.patch("/templates/{template_id}", response_model=WikiTemplateOut)
def update_template(
    template_id: uuid.UUID,
    payload: WikiTemplateUpdate,
    principal: Principal = Depends(get_wiki_principal),
    db: Session = Depends(get_db),
):
    template = _get_manageable_template(db, principal, template_id)
    if payload.name is not None:
        template.name = payload.name
    if payload.description is not None:
        template.description = payload.description.strip()
    if payload.content is not None:
        template.content = payload.content
    template.updated_by = principal.user.email
    template.updated_at = _now()
    db.commit()
    db.refresh(template)
    return _template_out(db, principal, template)


@router.delete("/templates/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_template(template_id: uuid.UUID, principal: Principal = Depends(get_wiki_principal), db: Session = Depends(get_db)):
    """Pages already made from the template are unaffected — they took a copy."""
    template = _get_manageable_template(db, principal, template_id)
    db.delete(template)
    db.commit()


# --- watching ---------------------------------------------------------------


def _watch_status(db: Session, principal: Principal, page: WikiPage) -> WikiWatchStatus:
    user_id = principal.user.id
    own = db.query(WikiPageWatch).filter(WikiPageWatch.user_id == user_id, WikiPageWatch.page_id == page.id).first()
    inherited = None
    ancestors = page_ancestors(db, page)
    if ancestors:
        watched = {
            row[0]
            for row in db.query(WikiPageWatch.page_id)
            .filter(
                WikiPageWatch.user_id == user_id,
                WikiPageWatch.include_subpages.is_(True),
                WikiPageWatch.page_id.in_([a.id for a in ancestors]),
            )
            .all()
        }
        for ancestor in ancestors:  # nearest first
            if ancestor.id in watched and ancestor.deleted_at is None and page_access(db, principal, ancestor) is not None:
                inherited = WikiBreadcrumbEntry(id=ancestor.id, title=ancestor.title)
                break
    return WikiWatchStatus(
        page_id=page.id,
        watching=own is not None,
        include_subpages=bool(own and own.include_subpages),
        inherited_from=inherited,
        effective=own is not None or inherited is not None,
    )


@router.get("/watches", response_model=list[WikiWatchedPage])
def list_my_watches(principal: Principal = Depends(get_wiki_principal), db: Session = Depends(get_db)):
    """The pages the caller watches — only live ones they can still read.
    A watch on a page they have lost access to stays dormant (it sends
    nothing and is not listed) and comes back if access does."""
    query = (
        db.query(WikiPage, WikiPageWatch)
        .join(WikiPageWatch, WikiPageWatch.page_id == WikiPage.id)
        .filter(WikiPageWatch.user_id == principal.user.id, WikiPage.deleted_at.is_(None))
    )
    query = filter_wiki_pages_by_access(query, principal, db)
    return [
        WikiWatchedPage(page=WikiPageNode.model_validate(page), include_subpages=watch.include_subpages, created_at=watch.created_at)
        for page, watch in query.order_by(WikiPage.title).all()
    ]


@router.get("/pages/{page_id}/watch", response_model=WikiWatchStatus)
def get_watch(page_id: uuid.UUID, principal: Principal = Depends(get_wiki_principal), db: Session = Depends(get_db)):
    page = _get_readable_page(db, principal, page_id)
    return _watch_status(db, principal, page)


@router.put("/pages/{page_id}/watch", response_model=WikiWatchStatus)
def watch_page(
    page_id: uuid.UUID,
    payload: WikiWatchSet | None = None,
    principal: Principal = Depends(get_wiki_principal),
    db: Session = Depends(get_db),
):
    """Starts watching the page, or changes whether the watch covers its
    sub-pages. Safe to repeat."""
    page = _get_readable_page(db, principal, page_id)
    if page.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This page has been deleted; restore it first")
    include_subpages = bool(payload and payload.include_subpages)
    watch = (
        db.query(WikiPageWatch).filter(WikiPageWatch.user_id == principal.user.id, WikiPageWatch.page_id == page.id).first()
    )
    if watch is None:
        db.add(WikiPageWatch(user_id=principal.user.id, page_id=page.id, include_subpages=include_subpages))
    else:
        watch.include_subpages = include_subpages
    db.commit()
    return _watch_status(db, principal, page)


@router.delete("/pages/{page_id}/watch", status_code=status.HTTP_204_NO_CONTENT)
def unwatch_page(page_id: uuid.UUID, principal: Principal = Depends(get_wiki_principal), db: Session = Depends(get_db)):
    """Stops watching. Only ever touches the caller's own watch and answers
    204 whatever the page is — so it also works for a page they can no
    longer read, and tells nothing about pages they never could."""
    db.query(WikiPageWatch).filter(WikiPageWatch.user_id == principal.user.id, WikiPageWatch.page_id == page_id).delete(
        synchronize_session=False
    )
    db.commit()


# --- embedded documents -----------------------------------------------------


def _resolve_embed(db: Session, principal: Principal, document_id: uuid.UUID, version_number: int | None):
    """(document, version, access) for an embed the caller may see, else
    None — one answer for "no such document", "deleted", "no such version"
    and "not yours to read"."""
    document = db.get(Document, document_id)
    if document is None or document.deleted_at is not None:
        return None
    access = document_access(db, principal, document)
    if access is None:
        return None
    if version_number is None:
        version = db.get(DocumentVersion, document.current_version_id) if document.current_version_id is not None else None
    else:
        version = db.query(DocumentVersion).filter_by(document_id=document.id, version_number=version_number).first()
    if version is None:
        return None
    return document, version, access


@router.post("/embeds/resolve", response_model=list[WikiEmbedResolved | WikiEmbedUnavailable])
def resolve_embeds(
    payload: WikiEmbedResolveRequest, principal: Principal = Depends(get_wiki_principal), db: Session = Depends(get_db)
):
    """What the caller may see of each embedded file, in request order.
    Embedding a file in a page gives nobody access to it: this is worked out
    for the caller, from their own access to each document, on every call."""
    results: list[WikiEmbedResolved | WikiEmbedUnavailable] = []
    for item in payload.items:
        resolved = _resolve_embed(db, principal, item.document_id, item.version_number)
        if resolved is None:
            results.append(WikiEmbedUnavailable(document_id=item.document_id))
            continue
        document, version, access = resolved
        results.append(
            WikiEmbedResolved(
                document_id=document.id,
                title=document.title,
                version_id=version.id,
                version_number=version.version_number,
                mime_type=version.mime_type,
                size_bytes=version.size_bytes,
                is_current=version.id == document.current_version_id,
                can_download=access.can_download,
            )
        )
    return results


@documents_router.get("/{document_id}/wiki-pages", response_model=list[WikiDocumentPageRef])
def list_document_wiki_pages(
    document_id: uuid.UUID, principal: Principal = Depends(get_wiki_principal), db: Session = Depends(get_db)
):
    """Live wiki pages that link to or embed the document — only those the
    caller can read. The caller must be able to read the document."""
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    if document_access(db, principal, document) is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions for this document")

    source_ids = db.query(WikiPageLink.source_page_id).filter(WikiPageLink.target_document_id == document.id).scalar_subquery()
    query = db.query(WikiPage).filter(WikiPage.id.in_(source_ids), WikiPage.deleted_at.is_(None))
    query = filter_wiki_pages_by_access(query, principal, db)
    refs = []
    for page in query.order_by(WikiPage.title).all():
        embedded = any(embed_id == document.id for embed_id, _version in extract_embeds(page.content))
        linked = document.id in extract_linked_document_ids(page.content)
        refs.append(WikiDocumentPageRef(**WikiPageNode.model_validate(page).model_dump(), embedded=embedded, linked=linked))
    return refs


# --- PDF export -------------------------------------------------------------


def _pdf_filename(title: str) -> str:
    ascii_name = re.sub(r"[^A-Za-z0-9._ -]+", "_", title).strip(" ._") or "page"
    return f'attachment; filename="{ascii_name[:80]}.pdf"; filename*=UTF-8\'\'{quote(title[:120], safe="")}.pdf'


_LIVE_BLOCK_RE = re.compile(r"^\s*\{\{\s*(toc|children|files)\s*(?::\s*([0-9a-fA-F-]{36})\s*)?\}\}\s*$")
_PLAIN_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


def _expand_live_blocks(db: Session, principal: Principal, page: WikiPage) -> str:
    """The page view fills in {{toc}}, {{children}} and {{files:<folder>}}
    while someone reads; on paper they become plain lists, built from what
    this reader is allowed to see."""
    lines = page.content.split("\n")
    headings, fenced = [], False
    for line in lines:
        if line.strip().startswith(("```", "~~~")):
            fenced = not fenced
        match = None if fenced else _PLAIN_HEADING_RE.match(line)
        if match:
            headings.append((len(match.group(1)), match.group(2)))
    top = min((level for level, _ in headings), default=1)

    out, fenced = [], False
    for line in lines:
        if line.strip().startswith(("```", "~~~")):
            fenced = not fenced
        match = None if fenced else _LIVE_BLOCK_RE.match(line)
        if not match:
            out.append(line)
            continue
        kind, target = match.group(1), match.group(2)
        if kind == "toc":
            items = [f"{'  ' * (level - top)}- {text}" for level, text in headings]
        elif kind == "children":
            query = db.query(WikiPage).filter(WikiPage.parent_page_id == page.id, WikiPage.deleted_at.is_(None))
            children = filter_wiki_pages_by_access(query, principal, db).order_by(WikiPage.position, WikiPage.title).all()
            items = [f"- {child.title}" for child in children]
        elif target:
            query = db.query(Document).filter(Document.folder_id == uuid.UUID(target), Document.deleted_at.is_(None))
            documents = filter_documents_by_access(query, principal, db).order_by(Document.title).all()
            items = [f"- {document.title}" for document in documents]
        else:
            out.append(line)
            continue
        out.extend(["", *(items or ["*Nothing to list.*"]), ""])
    return "\n".join(out)


@router.get("/pages/{page_id}/export.pdf")
def export_page_pdf(page_id: uuid.UUID, principal: Principal = Depends(get_wiki_principal), db: Session = Depends(get_db)):
    """The page as an A4 PDF. This hands out a copy, so reading the page is
    not enough: the caller's access to it must carry the download right."""
    page = _get_readable_page(db, principal, page_id)
    access = check_page_access(db, principal, GrantRole.reader, page)
    if not access.can_download:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "download_not_allowed", "message": "You can read this page, but exporting it is not allowed for you."},
        )

    def _embed_label(document_id: uuid.UUID, version_number: int | None) -> str | None:
        # Only the title of a file the caller can read themselves.
        resolved = _resolve_embed(db, principal, document_id, version_number)
        if resolved is None:
            return None
        document, version, _access = resolved
        return f"{document.title} (version {version.version_number})"

    trail = [entry.title for entry in _breadcrumb(db, page, principal)[:-1]]
    updated = page.updated_at.astimezone(timezone.utc) if page.updated_at else None
    updated_line = (
        f"Last updated {updated.day} {updated.strftime('%B %Y, %H:%M')} UTC by {page.updated_by} · revision {page.revision_number}"
        if updated
        else f"Revision {page.revision_number}"
    )
    pdf = render_page_pdf(
        title=page.title,
        breadcrumb=trail,
        updated_line=updated_line,
        content=_expand_live_blocks(db, principal, page),
        embed_label=_embed_label,
        base_url=settings.FRONTEND_URL,
    )
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": _pdf_filename(page.title), "Cache-Control": "no-store"},
    )
