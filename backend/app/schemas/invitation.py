import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.models.grant import ROLE_RANK, GrantRole

# Invitations that confer a tool-wide role instead of a role in one unit.
PLATFORM_INVITATION_ROLES = ("administrator", "auditor")


class InvitationAssignment(BaseModel):
    """A role in one department, project or division."""

    role: GrantRole
    department_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    division_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _one_unit(self):
        if sum(1 for v in (self.department_id, self.project_id, self.division_id) if v is not None) != 1:
            raise ValueError("Each role must name exactly one department, project or division")
        return self

    @property
    def unit(self) -> dict:
        return {"department_id": self.department_id, "project_id": self.project_id, "division_id": self.division_id}

    def stored(self) -> dict:
        return {"role": self.role.value, **{key: str(value) for key, value in self.unit.items() if value is not None}}


class InvitationCreate(BaseModel):
    """Everything the person gets on accepting: optionally a tool-wide role,
    any number of unit roles, any number of teams.

    The older single-role form is still accepted: `role` with one unit id,
    or `role` = "administrator" / "auditor" with none.
    """

    email: EmailStr
    full_name: str | None = None
    platform_role: str = "member"
    assignments: list[InvitationAssignment] = Field(default_factory=list, max_length=50)
    team_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)

    role: str | None = None
    department_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    division_id: uuid.UUID | None = None

    @field_validator("platform_role")
    @classmethod
    def _known_platform_role(cls, value: str) -> str:
        if value not in ("member", *PLATFORM_INVITATION_ROLES):
            raise ValueError("Unknown tool-wide role")
        return value

    @model_validator(mode="after")
    def _normalise(self):
        if self.role is not None:
            role = "administrator" if self.role == "superadmin" else self.role  # name used before tool-wide roles existed
            unit = {"department_id": self.department_id, "project_id": self.project_id, "division_id": self.division_id}
            count = sum(1 for v in unit.values() if v is not None)
            if role in PLATFORM_INVITATION_ROLES:
                if count != 0:
                    raise ValueError("An invitation to a tool-wide role must not declare a scope")
                self.platform_role = role
            else:
                try:
                    grant_role = GrantRole(role)
                except ValueError:
                    raise ValueError("Unknown role")
                if count != 1:
                    raise ValueError("A scoped invitation must set exactly one of department_id/project_id/division_id")
                self.assignments = [InvitationAssignment(role=grant_role, **unit), *self.assignments]

        units = [tuple(a.unit.values()) for a in self.assignments]
        if len(set(units)) != len(units):
            raise ValueError("The same department, project or division is listed twice")
        self.team_ids = list(dict.fromkeys(self.team_ids))

        if self.platform_role == "administrator" and (self.assignments or self.team_ids):
            raise ValueError("An Administrator manages everything already; leave out departments, projects and teams")
        if self.platform_role == "auditor" and any(a.role == GrantRole.reader for a in self.assignments):
            raise ValueError("An Auditor can already read everything; only add roles that allow more than reading")
        if self.platform_role == "member" and not self.assignments and not self.team_ids:
            raise ValueError("Choose a tool-wide role, or at least one department, project or team")
        return self

    @property
    def summary_role(self) -> str:
        if self.platform_role != "member":
            return self.platform_role
        if self.assignments:
            return max(self.assignments, key=lambda a: ROLE_RANK[a.role]).role.value
        return "member"


class InvitationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str
    full_name: str | None
    role: str
    department_id: uuid.UUID | None
    project_id: uuid.UUID | None
    division_id: uuid.UUID | None
    platform_role: str = "member"
    assignments: list[dict] = []
    team_ids: list[str] = []
    accepted_at: datetime | None
    expires_at: datetime
    created_at: datetime


class InvitationAccept(BaseModel):
    full_name: str
    password: str
