import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth_deps import get_current_user, get_principal
from app.database import get_db
from app.models import Department, User
from app.schemas.org import DepartmentCreate, DepartmentOut, DepartmentUpdate

router = APIRouter(prefix="/api/departments", tags=["departments"])


def _require_administrator(current_user: User):
    if not current_user.is_administrator:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrators only")


@router.get("", response_model=list[DepartmentOut], dependencies=[Depends(get_principal)])
def list_departments(db: Session = Depends(get_db)):
    return db.query(Department).order_by(Department.name).all()


@router.post("", response_model=DepartmentOut)
def create_department(payload: DepartmentCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_administrator(current_user)
    department = Department(name=payload.name, description=payload.description)
    db.add(department)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A department with this name already exists")
    db.refresh(department)
    return department


@router.get("/{department_id}", response_model=DepartmentOut, dependencies=[Depends(get_principal)])
def get_department(department_id: uuid.UUID, db: Session = Depends(get_db)):
    department = db.get(Department, department_id)
    if not department:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")
    return department


@router.patch("/{department_id}", response_model=DepartmentOut)
def update_department(
    department_id: uuid.UUID,
    payload: DepartmentUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_administrator(current_user)
    department = db.get(Department, department_id)
    if not department:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")
    if payload.name is not None:
        department.name = payload.name
    if payload.description is not None:
        department.description = payload.description
    db.commit()
    db.refresh(department)
    return department


@router.delete("/{department_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_department(department_id: uuid.UUID, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_administrator(current_user)
    department = db.get(Department, department_id)
    if not department:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")
    db.delete(department)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Department still has divisions, documents, or linked projects referencing it",
        )
