import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_current_user
from app.core.permissions import Scope, check_access
from app.database import get_db
from app.models import Grant, GrantRole, User
from app.schemas.grant import GrantCreate, GrantOut

router = APIRouter(prefix="/api/grants", tags=["grants"])


@router.get("", response_model=list[GrantOut])
def list_grants(
    user_id: uuid.UUID | None = None,
    team_id: uuid.UUID | None = None,
    department_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    division_id: uuid.UUID | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not current_user.is_superadmin:
        scope_count = sum(1 for v in (department_id, project_id, division_id) if v is not None)
        if scope_count != 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Provide exactly one of department_id/project_id/division_id (Superadmins may omit)",
            )
        scope = Scope(department_id=department_id, project_id=project_id, division_id=division_id)
        check_access(db, Principal(user=current_user), GrantRole.admin, scope)

    query = db.query(Grant)
    if user_id:
        query = query.filter(Grant.user_id == user_id)
    if team_id:
        query = query.filter(Grant.team_id == team_id)
    if department_id:
        query = query.filter(Grant.department_id == department_id)
    if project_id:
        query = query.filter(Grant.project_id == project_id)
    if division_id:
        query = query.filter(Grant.division_id == division_id)
    return query.all()


@router.post("", response_model=GrantOut)
def create_grant(payload: GrantCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    scope = Scope(department_id=payload.department_id, project_id=payload.project_id, division_id=payload.division_id)
    check_access(db, Principal(user=current_user), GrantRole.admin, scope)

    grant = Grant(
        user_id=payload.user_id,
        team_id=payload.team_id,
        role=payload.role,
        department_id=payload.department_id,
        project_id=payload.project_id,
        division_id=payload.division_id,
    )
    db.add(grant)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This user/team already has a grant at this scope")
    db.refresh(grant)
    return grant


@router.delete("/{grant_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_grant(grant_id: uuid.UUID, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    grant = db.get(Grant, grant_id)
    if not grant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grant not found")

    scope = Scope(department_id=grant.department_id, project_id=grant.project_id, division_id=grant.division_id)
    check_access(db, Principal(user=current_user), GrantRole.admin, scope)

    db.delete(grant)
    db.commit()
