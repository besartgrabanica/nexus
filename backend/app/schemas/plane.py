import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class PlaneConnectionCreate(BaseModel):
    base_url: str
    workspace_slug: str
    api_token: str


class PlaneConnectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    base_url: str
    workspace_slug: str
    plane_project_id: str | None
    plane_project_name: str | None
    plane_module_id: str | None
    plane_module_name: str | None
    created_at: datetime
    updated_at: datetime
    # Deliberately no token field anywhere in this schema — the raw token is
    # never echoed back once saved, encrypted or not.


class PlaneProjectOut(BaseModel):
    id: str
    name: str
    identifier: str | None = None


class PlaneProjectCreate(BaseModel):
    name: str
    identifier: str
    enable_modules: bool = True


class PlaneProjectSelect(BaseModel):
    plane_project_id: str
    plane_project_name: str


class PlaneModuleOut(BaseModel):
    id: str
    name: str


class PlaneModuleCreate(BaseModel):
    name: str


class PlaneModuleSelect(BaseModel):
    plane_module_id: str
    plane_module_name: str


class PlannerTaskPlaneLinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    task_id: uuid.UUID
    plane_issue_id: str
    last_pushed_at: datetime
    plane_issue_url: str | None = None
