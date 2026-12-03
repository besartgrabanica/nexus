import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.user import PlatformRole
from app.schemas.grant import GrantOut


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str
    username: str | None = None
    full_name: str
    is_active: bool
    platform_role: PlatformRole
    created_at: datetime


class UserMe(UserOut):
    grants: list[GrantOut] = []


class UserActiveUpdate(BaseModel):
    is_active: bool


class UserPlatformRoleUpdate(BaseModel):
    platform_role: PlatformRole


class UserSearchResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str
    username: str | None = None
    full_name: str
