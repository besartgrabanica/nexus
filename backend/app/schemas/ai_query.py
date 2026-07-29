import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ScopeIn(BaseModel):
    type: Literal["department", "project", "division"]
    id: uuid.UUID


class AiQueryIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    scope: ScopeIn | None = None


class CitationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: uuid.UUID
    document_title: str
    version_id: uuid.UUID
    chunk_index: int
    snippet: str


class AiQueryOut(BaseModel):
    answer: str
    citations: list[CitationOut]
