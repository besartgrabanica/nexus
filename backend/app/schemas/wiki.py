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


class WikiPageOut(WikiPageNode):
    content: str
    created_by: str
    created_at: datetime
    can_edit: bool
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
