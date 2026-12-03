import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_MAX_CONTENT_CHARS = 500_000


def _clean_title(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("Title must not be blank")
    return value


class WikiSpaceOut(BaseModel):
    """One scope node (department/project/division) the caller can read
    wiki pages in. Divisions carry their parent's name for display."""

    type: Literal["department", "project", "division"]
    id: uuid.UUID
    name: str
    parent_type: Literal["department", "project"] | None = None
    parent_id: uuid.UUID | None = None
    parent_name: str | None = None
    can_edit: bool
    page_count: int


class WikiPageCreate(BaseModel):
    title: str = Field(max_length=300)
    content: str = Field(default="", max_length=_MAX_CONTENT_CHARS)
    parent_page_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    division_id: uuid.UUID | None = None
    # A template (tool-wide, or of the same unit) whose content becomes the
    # page's initial content when `content` is empty.
    template_id: uuid.UUID | None = None

    _title = field_validator("title")(_clean_title)

    @model_validator(mode="after")
    def _exactly_one_scope(self):
        count = sum(1 for v in (self.department_id, self.project_id, self.division_id) if v is not None)
        if count != 1:
            raise ValueError("Exactly one of department_id/project_id/division_id must be set")
        return self


class WikiPageUpdate(BaseModel):
    title: str = Field(max_length=300)
    content: str = Field(max_length=_MAX_CONTENT_CHARS)
    # The revision_number the editor loaded. A mismatch means someone else
    # saved in between — rejected with 409 rather than silently overwritten.
    base_revision: int
    change_note: str | None = Field(default=None, max_length=500)

    _title = field_validator("title")(_clean_title)


class WikiPageMove(BaseModel):
    parent_page_id: uuid.UUID | None = None  # None = top level of the space
    # Index among the new siblings; None = append at the end.
    position: int | None = Field(default=None, ge=0)


class WikiRevisionRestore(BaseModel):
    base_revision: int


class WikiBreadcrumbEntry(BaseModel):
    id: uuid.UUID
    title: str


class WikiPageNode(BaseModel):
    """Content-free page summary — what the tree, recent list, backlinks and
    recycle list are built from."""

    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    parent_page_id: uuid.UUID | None
    position: int
    department_id: uuid.UUID | None
    project_id: uuid.UUID | None
    division_id: uuid.UUID | None
    revision_number: int
    updated_by: str
    updated_at: datetime
    deleted_at: datetime | None = None
    labels: list[str] = []


class WikiPageOut(WikiPageNode):
    content: str
    created_by: str
    created_at: datetime
    can_edit: bool
    restricted: bool = False
    breadcrumb: list[WikiBreadcrumbEntry]


class WikiSearchResult(WikiPageNode):
    snippet: str | None


class WikiRevisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    revision_number: int
    title: str
    change_note: str | None
    created_by: str
    created_at: datetime


class WikiRevisionDetail(WikiRevisionOut):
    content: str


class WikiDiffLine(BaseModel):
    op: Literal["equal", "add", "remove"]
    text: str


class WikiDiffOut(BaseModel):
    from_revision: int | None  # None = compared against nothing (first revision)
    to_revision: int
    from_title: str | None
    to_title: str
    lines: list[WikiDiffLine]


# --- labels -----------------------------------------------------------------

MAX_LABEL_CHARS = 50
MAX_LABELS_PER_PAGE = 20


def normalize_label(value: str) -> str:
    """Lower-cased, trimmed, inner whitespace collapsed to single spaces."""
    return " ".join(value.split()).lower()


class WikiLabelsUpdate(BaseModel):
    labels: list[str]

    @field_validator("labels")
    @classmethod
    def _clean(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        for value in values:
            label = normalize_label(value)
            if not label:
                continue
            if len(label) > MAX_LABEL_CHARS:
                raise ValueError(f"A label can be at most {MAX_LABEL_CHARS} characters")
            if label not in cleaned:
                cleaned.append(label)
        if len(cleaned) > MAX_LABELS_PER_PAGE:
            raise ValueError(f"A page can have at most {MAX_LABELS_PER_PAGE} labels")
        return cleaned


class WikiLabelCount(BaseModel):
    label: str
    page_count: int


# --- comments ---------------------------------------------------------------

_MAX_COMMENT_CHARS = 10_000


def _clean_body(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("Comment must not be blank")
    return value


class WikiCommentCreate(BaseModel):
    body: str = Field(max_length=_MAX_COMMENT_CHARS)
    # Set to reply to a top-level comment of the same page.
    parent_comment_id: uuid.UUID | None = None
    # Short quote of the passage the comment is about; top-level comments only.
    anchor_text: str | None = Field(default=None, max_length=500)

    _body = field_validator("body")(_clean_body)

    @field_validator("anchor_text")
    @classmethod
    def _clean_anchor(cls, value: str | None) -> str | None:
        value = (value or "").strip()
        return value or None


class WikiCommentUpdate(BaseModel):
    body: str = Field(max_length=_MAX_COMMENT_CHARS)

    _body = field_validator("body")(_clean_body)


class WikiCommentOut(BaseModel):
    id: uuid.UUID
    page_id: uuid.UUID
    parent_comment_id: uuid.UUID | None
    # author_* and body are null/empty on a deleted comment.
    author_id: uuid.UUID | None
    author_name: str | None
    body: str
    created_at: datetime
    edited_at: datetime | None
    deleted: bool
    can_edit: bool
    can_delete: bool


class WikiCommentThreadOut(WikiCommentOut):
    anchor_text: str | None
    resolved: bool
    resolved_at: datetime | None
    resolved_by: str | None
    can_resolve: bool
    replies: list[WikiCommentOut]


# --- templates --------------------------------------------------------------


def _clean_name(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("Name must not be blank")
    return value


class WikiTemplateCreate(BaseModel):
    name: str = Field(max_length=200)
    description: str = Field(default="", max_length=500)
    content: str = Field(default="", max_length=_MAX_CONTENT_CHARS)
    # None of the three = a tool-wide template (Administrators only).
    department_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    division_id: uuid.UUID | None = None

    _name = field_validator("name")(_clean_name)

    @model_validator(mode="after")
    def _at_most_one_scope(self):
        count = sum(1 for v in (self.department_id, self.project_id, self.division_id) if v is not None)
        if count > 1:
            raise ValueError("At most one of department_id/project_id/division_id may be set")
        return self


class WikiTemplateUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=500)
    content: str | None = Field(default=None, max_length=_MAX_CONTENT_CHARS)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        return None if value is None else _clean_name(value)


class WikiTemplateSummary(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    scope: Literal["global", "unit"]
    department_id: uuid.UUID | None
    project_id: uuid.UUID | None
    division_id: uuid.UUID | None
    updated_by: str
    updated_at: datetime
    can_manage: bool


class WikiTemplateOut(WikiTemplateSummary):
    content: str


# --- watching ---------------------------------------------------------------


class WikiWatchSet(BaseModel):
    include_subpages: bool = False


class WikiWatchStatus(BaseModel):
    page_id: uuid.UUID
    # A watch placed on this very page.
    watching: bool
    include_subpages: bool
    # The nearest page above this one that the caller watches "including
    # sub-pages" (and can read) — changes here notify them through it.
    inherited_from: WikiBreadcrumbEntry | None
    # watching or inherited_from is set: the caller is told about changes here.
    effective: bool


class WikiWatchedPage(BaseModel):
    page: WikiPageNode
    include_subpages: bool
    created_at: datetime


# --- embedded documents -----------------------------------------------------


class WikiEmbedRef(BaseModel):
    document_id: uuid.UUID
    version_number: int | None = Field(default=None, ge=1)  # None = always the current version


class WikiEmbedResolveRequest(BaseModel):
    items: list[WikiEmbedRef] = Field(max_length=200)


class WikiEmbedResolved(BaseModel):
    accessible: Literal[True] = True
    document_id: uuid.UUID
    title: str
    version_id: uuid.UUID
    version_number: int
    mime_type: str
    size_bytes: int
    is_current: bool
    can_download: bool


class WikiEmbedUnavailable(BaseModel):
    accessible: Literal[False] = False
    document_id: uuid.UUID


class WikiDocumentPageRef(WikiPageNode):
    """A page that refers to a document: by an embed, a link, or both."""

    embedded: bool
    linked: bool
