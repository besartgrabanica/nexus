import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_current_user, get_principal
from app.core.permissions import Scope, check_access
from app.database import get_db
from app.models import Department, Division, GrantRole, Project, User
from app.schemas.org import DivisionCreate, DivisionOut, DivisionUpdate

router = APIRouter(prefix="/api/divisions", tags=["divisions"])


def _parent_scope(division: Division) -> Scope:
    if division.department_id:
        return Scope(department_id=division.department_id)
    return Scope(project_id=division.project_id)


@router.get("", response_model=list[DivisionOut], dependencies=[Depends(get_principal)])
def list_divisions(
    department_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    db: Session = Depends(get_db),
):
    query = db.query(Division)
    if department_id:
        query = query.filter(Division.department_id == department_id)
    if project_id:
        query = query.filter(Division.project_id == project_id)
    return query.order_by(Division.name).all()


@router.post("", response_model=DivisionOut)
def create_division(payload: DivisionCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    scope = Scope(department_id=payload.department_id, project_id=payload.project_id)
    if payload.department_id and not db.get(Department, payload.department_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")
    if payload.project_id and not db.get(Project, payload.project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    check_access(db, Principal(user=current_user), GrantRole.admin, scope)

    division = Division(
        name=payload.name, description=payload.description, department_id=payload.department_id, project_id=payload.project_id
    )
    db.add(division)
    db.commit()
    db.refresh(division)
    return division


@router.get("/{division_id}", response_model=DivisionOut, dependencies=[Depends(get_principal)])
def get_division(division_id: uuid.UUID, db: Session = Depends(get_db)):
    division = db.get(Division, division_id)
    if not division:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Division not found")
    return division


@router.patch("/{division_id}", response_model=DivisionOut)
def update_division(
    division_id: uuid.UUID, payload: DivisionUpdate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    division = db.get(Division, division_id)
    if not division:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Division not found")
    check_access(db, Principal(user=current_user), GrantRole.admin, _parent_scope(division))

    if payload.name is not None:
        division.name = payload.name
    if payload.description is not None:
        division.description = payload.description
    db.commit()
    db.refresh(division)
    return division


@router.delete("/{division_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_division(division_id: uuid.UUID, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    division = db.get(Division, division_id)
    if not division:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Division not found")
    check_access(db, Principal(user=current_user), GrantRole.admin, _parent_scope(division))

    db.delete(division)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Division still has documents referencing it")
