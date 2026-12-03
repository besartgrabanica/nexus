import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, field_validator, model_validator

from app.models.grant import GrantRole

# Invitations that confer a tool-wide role instead of a role in one unit.
PLATFORM_INVITATION_ROLES = ("administrator", "auditor")


class InvitationCreate(BaseModel):
    email: EmailStr
    full_name: str | None = None
    role: str  # a GrantRole value (a role in one unit), or "administrator" / "auditor" (tool-wide)
    department_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    division_id: uuid.UUID | None = None

    @field_validator("role")
    @classmethod
    def _known_role(cls, value: str) -> str:
        if value == "superadmin":  # name used before tool-wide roles existed
            return "administrator"
        if value in PLATFORM_INVITATION_ROLES:
            return value
        try:
            return GrantRole(value).value
        except ValueError:
            raise ValueError("Unknown role")

    @model_validator(mode="after")
    def _scope_matches_role(self):
        count = sum(1 for v in (self.department_id, self.project_id, self.division_id) if v is not None)
        if self.role in PLATFORM_INVITATION_ROLES:
            if count != 0:
                raise ValueError("An invitation to a tool-wide role must not declare a scope")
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
