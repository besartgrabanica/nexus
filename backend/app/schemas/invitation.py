import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, model_validator


class InvitationCreate(BaseModel):
    email: EmailStr
    full_name: str | None = None
    role: str  # one of GrantRole values, or "superadmin"
    department_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    division_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _scope_matches_role(self):
        count = sum(1 for v in (self.department_id, self.project_id, self.division_id) if v is not None)
        if self.role == "superadmin":
            if count != 0:
                raise ValueError("A superadmin invitation must not declare a scope")
        elif count != 1:
            raise ValueError("A scoped invitation must set exactly one of department_id/project_id/division_id")
        return self


class InvitationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str
    full_name: str | None
    role: str
    department_id: uuid.UUID | None
    project_id: uuid.UUID | None
    division_id: uuid.UUID | None
    accepted_at: datetime | None
    expires_at: datetime
    created_at: datetime


class InvitationAccept(BaseModel):
    full_name: str
    password: str
