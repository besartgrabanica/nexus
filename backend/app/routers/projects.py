import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth_deps import get_current_user, get_principal
from app.database import get_db
from app.models import Department, Project, ProjectDepartment, User
from app.schemas.org import ProjectCreate, ProjectOut, ProjectUpdate

router = APIRouter(prefix="/api/projects", tags=["projects"])

OPERATIONS_DEPARTMENT_NAME = "Operations"


def _require_administrator(current_user: User):
    if not current_user.is_administrator:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrators only")


def _to_out(project: Project, db: Session) -> ProjectOut:
    department_ids = [
        link.department_id for link in db.query(ProjectDepartment).filter_by(project_id=project.id).all()
    ]
    return ProjectOut(
        id=project.id,
        name=project.name,
        description=project.description,
        department_ids=department_ids,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


@router.get("", response_model=list[ProjectOut], dependencies=[Depends(get_principal)])
def list_projects(db: Session = Depends(get_db)):
    projects = db.query(Project).order_by(Project.name).all()
    return [_to_out(p, db) for p in projects]


@router.post("", response_model=ProjectOut)
def create_project(payload: ProjectCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_administrator(current_user)

    project = Project(name=payload.name, description=payload.description)
    db.add(project)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A project with this name already exists")

    department_ids = payload.department_ids
    if not department_ids:
        operations = db.query(Department).filter(Department.name == OPERATIONS_DEPARTMENT_NAME).first()
        department_ids = [operations.id] if operations else []

    for department_id in department_ids:
        db.add(ProjectDepartment(project_id=project.id, department_id=department_id))

    db.commit()
    db.refresh(project)
    return _to_out(project, db)


@router.get("/{project_id}", response_model=ProjectOut, dependencies=[Depends(get_principal)])
def get_project(project_id: uuid.UUID, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return _to_out(project, db)


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: uuid.UUID, payload: ProjectUpdate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    _require_administrator(current_user)
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    if payload.name is not None:
        project.name = payload.name
    if payload.description is not None:
        project.description = payload.description
    db.commit()
    db.refresh(project)
    return _to_out(project, db)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: uuid.UUID, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_administrator(current_user)
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    db.delete(project)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Project still has divisions or documents referencing it"
        )


@router.post("/{project_id}/departments", response_model=ProjectOut)
def link_department(
    project_id: uuid.UUID,
    department_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_administrator(current_user)
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    if not db.get(Department, department_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")

    existing = db.query(ProjectDepartment).filter_by(project_id=project_id, department_id=department_id).first()
    if not existing:
        db.add(ProjectDepartment(project_id=project_id, department_id=department_id))
        db.commit()
    return _to_out(project, db)


@router.delete("/{project_id}/departments/{department_id}", response_model=ProjectOut)
def unlink_department(
    project_id: uuid.UUID,
    department_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_administrator(current_user)
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    link = db.query(ProjectDepartment).filter_by(project_id=project_id, department_id=department_id).first()
    if link:
        db.delete(link)
        db.commit()
    return _to_out(project, db)
