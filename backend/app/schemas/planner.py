import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, model_validator

from app.models.planner import PlannerTaskStatus, RaciRole


class PlannerTaskDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    document_id: uuid.UUID
    document_title: str | None
    added_by: uuid.UUID
    created_at: datetime


class PlannerTaskAssigneeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    user_id: uuid.UUID | None
    team_id: uuid.UUID | None
    user_email: str | None
    team_name: str | None
    raci_role: RaciRole
    added_by: uuid.UUID
    created_at: datetime


class PlannerTaskAssigneeCreate(BaseModel):
    user_id: uuid.UUID | None = None
    team_id: uuid.UUID | None = None
    raci_role: RaciRole = RaciRole.responsible

    @model_validator(mode="after")
    def _exactly_one_principal(self):
        count = sum(1 for v in (self.user_id, self.team_id) if v is not None)
        if count != 1:
            raise ValueError("Exactly one of user_id/team_id must be set")
        return self


class PlannerTaskAssigneeUpdate(BaseModel):
    raci_role: RaciRole


class PlannerTaskDocumentCreate(BaseModel):
    document_id: uuid.UUID


class PlannerTaskCreate(BaseModel):
    title: str
    description: str | None = None
    task_type: str
    status: PlannerTaskStatus = PlannerTaskStatus.not_started
    parent_task_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    division_id: uuid.UUID | None = None
    start_date: date | None = None
    due_date: date | None = None
    document_ids: list[uuid.UUID] = []
    assignees: list[PlannerTaskAssigneeCreate] = []

    @model_validator(mode="after")
    def _exactly_one_scope(self):
        count = sum(1 for v in (self.department_id, self.project_id, self.division_id) if v is not None)
        if count != 1:
            raise ValueError("Exactly one of department_id/project_id/division_id must be set")
        return self


class PlannerTaskUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    task_type: str | None = None
    status: PlannerTaskStatus | None = None
    parent_task_id: uuid.UUID | None = None
    move_to_root: bool = False  # explicit flag so parent_task_id=None isn't ambiguous with "don't change"
    start_date: date | None = None
    clear_start_date: bool = False  # explicit flag so start_date=None isn't ambiguous with "don't change"
    due_date: date | None = None
    clear_due_date: bool = False  # explicit flag so due_date=None isn't ambiguous with "don't change"


class PlannerTaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    description: str | None
    task_type: str
    status: PlannerTaskStatus
    parent_task_id: uuid.UUID | None
    department_id: uuid.UUID | None
    project_id: uuid.UUID | None
    division_id: uuid.UUID | None
    start_date: date | None
    due_date: date | None
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime
    documents: list[PlannerTaskDocumentOut] = []
    assignees: list[PlannerTaskAssigneeOut] = []
