import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class PlaneConnection(Base):
    """A user's private connection to their own self-hosted Plane instance —
    one per Nexus user, invisible to everyone else. api_token is encrypted at
    rest (see app/core/crypto.py) since, unlike Nexus's other stored secrets
    (ApiKey, WopiAccessToken — hashed, one-way), this one has to be usable to
    actually call Plane's API on the user's behalf, so it must be decryptable."""

    __tablename__ = "plane_connections"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    base_url = Column(String, nullable=False)
    workspace_slug = Column(String, nullable=False)
    encrypted_api_token = Column(String, nullable=False)
    plane_project_id = Column(String, nullable=True)
    plane_project_name = Column(String, nullable=True)
    plane_module_id = Column(String, nullable=True)
    plane_module_name = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), default=_now)
    updated_at = Column(DateTime(timezone=True), default=_now, onupdate=_now)


class PlannerTaskPlaneLink(Base):
    """Id-mapping row: which Plane issue a given PlannerTask has been pushed
    to. One per task — a second push updates the same Plane issue rather than
    creating a duplicate."""

    __tablename__ = "planner_task_plane_links"
    __table_args__ = (UniqueConstraint("task_id", name="uq_planner_task_plane_link_task"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id = Column(UUID(as_uuid=True), ForeignKey("planner_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    plane_issue_id = Column(String, nullable=False)
    pushed_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    last_pushed_at = Column(DateTime(timezone=True), default=_now, onupdate=_now)
