import html
import uuid
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_current_user
from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.permissions import Scope, check_access
from app.database import get_db
from app.models import GrantRole, PlaneConnection, PlannerTask, PlannerTaskPlaneLink, User
from app.schemas.plane import (
    PlaneConnectionCreate,
    PlaneConnectionOut,
    PlaneModuleCreate,
    PlaneModuleOut,
    PlaneModuleSelect,
    PlaneProjectCreate,
    PlaneProjectOut,
    PlaneProjectSelect,
    PlannerTaskPlaneLinkOut,
)
from app.services.plane_client import PlaneClient

router = APIRouter(prefix="/api/plane", tags=["plane"])

# Nexus's open-ended task_type/status vocabulary doesn't map onto Plane's
# fixed 5-group state model 1:1 — "blocked" has no direct equivalent, so it's
# deliberately mapped to "started" (still in-flight, just stuck) rather than
# "unstarted" (implies work hasn't begun).
_STATUS_TO_PLANE_GROUP = {
    "not_started": "unstarted",
    "in_progress": "started",
    "blocked": "started",
    "done": "completed",
    "cancelled": "cancelled",
}


def _get_connection_or_404(db: Session, user: User) -> PlaneConnection:
    connection = db.query(PlaneConnection).filter(PlaneConnection.user_id == user.id).first()
    if not connection:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No Plane connection — connect Plane first")
    return connection


def _client_for(connection: PlaneConnection) -> PlaneClient:
    return PlaneClient(connection.base_url, connection.workspace_slug, decrypt_secret(connection.encrypted_api_token))


def _plane_call(fn, *args, **kwargs):
    """Runs a PlaneClient call, translating upstream failures into a 502
    rather than letting an httpx exception bubble up as an unhandled 500 —
    a bad token or an unreachable Plane instance is an external problem, not
    a Nexus bug."""
    try:
        return fn(*args, **kwargs)
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Plane API error ({exc.response.status_code}): {exc.response.text[:300]}"
        )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Could not reach Plane: {exc}")


@router.get("/connection", response_model=PlaneConnectionOut | None)
def get_connection(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(PlaneConnection).filter(PlaneConnection.user_id == user.id).first()


@router.post("/connection", response_model=PlaneConnectionOut)
def create_or_replace_connection(
    payload: PlaneConnectionCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    # Validate the token actually works before persisting it — a silently
    # broken connection is worse than an upfront 502.
    _plane_call(PlaneClient(payload.base_url, payload.workspace_slug, payload.api_token).list_projects)

    connection = db.query(PlaneConnection).filter(PlaneConnection.user_id == user.id).first()
    if connection is None:
        connection = PlaneConnection(user_id=user.id)
        db.add(connection)
    connection.base_url = payload.base_url
    connection.workspace_slug = payload.workspace_slug
    connection.encrypted_api_token = encrypt_secret(payload.api_token)
    # Re-connecting with a new token invalidates any previously selected
    # project/module — they belonged to whichever workspace the old token pointed at.
    connection.plane_project_id = None
    connection.plane_project_name = None
    connection.plane_module_id = None
    connection.plane_module_name = None
    db.commit()
    db.refresh(connection)
    return connection


@router.delete("/connection", status_code=status.HTTP_204_NO_CONTENT)
def delete_connection(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    connection = _get_connection_or_404(db, user)
    db.delete(connection)
    db.commit()


@router.get("/connection/projects", response_model=list[PlaneProjectOut])
def list_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    connection = _get_connection_or_404(db, user)
    projects = _plane_call(_client_for(connection).list_projects)
    return [PlaneProjectOut(id=p["id"], name=p["name"], identifier=p.get("identifier")) for p in projects]


@router.post("/connection/projects", response_model=PlaneConnectionOut)
def create_project(payload: PlaneProjectCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    connection = _get_connection_or_404(db, user)
    project = _plane_call(_client_for(connection).create_project, payload.name, payload.identifier, payload.enable_modules)
    connection.plane_project_id = project["id"]
    connection.plane_project_name = project["name"]
    connection.plane_module_id = None
    connection.plane_module_name = None
    db.commit()
    db.refresh(connection)
    return connection


@router.put("/connection/project", response_model=PlaneConnectionOut)
def select_project(payload: PlaneProjectSelect, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    connection = _get_connection_or_404(db, user)
    connection.plane_project_id = payload.plane_project_id
    connection.plane_project_name = payload.plane_project_name
    connection.plane_module_id = None
    connection.plane_module_name = None
    db.commit()
    db.refresh(connection)
    return connection


@router.delete("/connection/project", response_model=PlaneConnectionOut)
def clear_project(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    connection = _get_connection_or_404(db, user)
    connection.plane_project_id = None
    connection.plane_project_name = None
    # a module belongs to a project — clearing the project invalidates any selected module too
    connection.plane_module_id = None
    connection.plane_module_name = None
    db.commit()
    db.refresh(connection)
    return connection


@router.delete("/connection/module", response_model=PlaneConnectionOut)
def clear_module(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    connection = _get_connection_or_404(db, user)
    connection.plane_module_id = None
    connection.plane_module_name = None
    db.commit()
    db.refresh(connection)
    return connection


@router.get("/connection/modules", response_model=list[PlaneModuleOut])
def list_modules(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    connection = _get_connection_or_404(db, user)
    if not connection.plane_project_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Select or create a Plane project first")
    modules = _plane_call(_client_for(connection).list_modules, connection.plane_project_id)
    return [PlaneModuleOut(id=m["id"], name=m["name"]) for m in modules]


@router.post("/connection/modules", response_model=PlaneConnectionOut)
def create_module(payload: PlaneModuleCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    connection = _get_connection_or_404(db, user)
    if not connection.plane_project_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Select or create a Plane project first")
    module = _plane_call(_client_for(connection).create_module, connection.plane_project_id, payload.name)
    connection.plane_module_id = module["id"]
    connection.plane_module_name = module["name"]
    db.commit()
    db.refresh(connection)
    return connection


@router.put("/connection/module", response_model=PlaneConnectionOut)
def select_module(payload: PlaneModuleSelect, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    connection = _get_connection_or_404(db, user)
    connection.plane_module_id = payload.plane_module_id
    connection.plane_module_name = payload.plane_module_name
    db.commit()
    db.refresh(connection)
    return connection


def _plane_issue_url(connection: PlaneConnection, issue_id: str) -> str:
    return f"{connection.base_url}/{connection.workspace_slug}/projects/{connection.plane_project_id}/issues/{issue_id}"


@router.post("/planner/tasks/{task_id}/push", response_model=PlannerTaskPlaneLinkOut)
def push_task_to_plane(task_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = db.get(PlannerTask, task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    scope = Scope(department_id=task.department_id, project_id=task.project_id, division_id=task.division_id)
    check_access(db, Principal(user=user), GrantRole.editor, scope)

    connection = _get_connection_or_404(db, user)
    if not connection.plane_project_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Select or create a Plane project first")

    client = _client_for(connection)
    states = _plane_call(client.list_states, connection.plane_project_id)
    target_group = _STATUS_TO_PLANE_GROUP.get(task.status.value if hasattr(task.status, "value") else task.status)
    state_id = next((s["id"] for s in states if s.get("group") == target_group), None)

    # Plane rejects an empty string as invalid HTML — "<p></p>" is what it
    # accepts as an explicit "no description", so a push that clears the
    # Nexus description still clears it in Plane rather than being silently skipped.
    fields = {
        "name": task.title,
        "description_html": f"<p>{html.escape(task.description)}</p>" if task.description else "<p></p>",
    }
    if state_id:
        fields["state"] = state_id
    if task.start_date:
        fields["start_date"] = task.start_date.isoformat()
    if task.due_date:
        fields["target_date"] = task.due_date.isoformat()

    link = db.query(PlannerTaskPlaneLink).filter(PlannerTaskPlaneLink.task_id == task_id).first()

    if link:
        _plane_call(client.update_issue, connection.plane_project_id, link.plane_issue_id, **fields)
        link.last_pushed_at = datetime.now(timezone.utc)
    else:
        issue = _plane_call(client.create_issue, connection.plane_project_id, **fields)
        link = PlannerTaskPlaneLink(task_id=task_id, plane_issue_id=issue["id"], pushed_by=user.id)
        db.add(link)
        if connection.plane_module_id:
            _plane_call(client.link_issue_to_module, connection.plane_project_id, connection.plane_module_id, issue["id"])

    db.commit()
    db.refresh(link)

    out = PlannerTaskPlaneLinkOut.model_validate(link)
    out.plane_issue_url = _plane_issue_url(connection, link.plane_issue_id)
    return out


@router.get("/planner/tasks/{task_id}/link", response_model=PlannerTaskPlaneLinkOut | None)
def get_task_plane_link(task_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    link = db.query(PlannerTaskPlaneLink).filter(PlannerTaskPlaneLink.task_id == task_id).first()
    if not link:
        return None
    connection = db.query(PlaneConnection).filter(PlaneConnection.user_id == user.id).first()
    out = PlannerTaskPlaneLinkOut.model_validate(link)
    if connection and connection.plane_project_id:
        out.plane_issue_url = _plane_issue_url(connection, link.plane_issue_id)
    return out
