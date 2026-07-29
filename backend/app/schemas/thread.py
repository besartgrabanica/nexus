import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.thread import ThreadParticipantReason


class ThreadCreate(BaseModel):
    title: str
    description: str | None = None
    document_ids: list[uuid.UUID] = Field(min_length=1)
    participant_user_ids: list[uuid.UUID] = []
    participant_team_ids: list[uuid.UUID] = []


class ThreadUpdate(BaseModel):
    title: str | None = None
    description: str | None = None


class ThreadDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    document_id: uuid.UUID
    document_title: str | None
    added_by: uuid.UUID
    created_at: datetime


class ThreadDocumentCreate(BaseModel):
    document_id: uuid.UUID


class ThreadParticipantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    user_id: uuid.UUID | None
    team_id: uuid.UUID | None
    user_email: str | None
    team_name: str | None
    added_by: uuid.UUID
    added_reason: ThreadParticipantReason
    created_at: datetime


class ThreadParticipantCreate(BaseModel):
    user_id: uuid.UUID | None = None
    team_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _exactly_one_principal(self):
        count = sum(1 for v in (self.user_id, self.team_id) if v is not None)
        if count != 1:
            raise ValueError("Exactly one of user_id/team_id must be set")
        return self


class ThreadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    description: str | None
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime
    documents: list[ThreadDocumentOut] = []
    participants: list[ThreadParticipantOut] = []


class ThreadMessageMentionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    user_id: uuid.UUID | None
    team_id: uuid.UUID | None


class ThreadMessageCreate(BaseModel):
    body: str
    mentioned_user_ids: list[uuid.UUID] = []
    mentioned_team_ids: list[uuid.UUID] = []


class ThreadMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    thread_id: uuid.UUID
    author_id: uuid.UUID
    body: str
    created_at: datetime
    mentions: list[ThreadMessageMentionOut] = []
