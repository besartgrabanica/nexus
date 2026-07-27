import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_current_user
from app.core.permissions import Scope, check_access
from app.database import get_db
from app.models import Grant, GrantRole, User
from app.schemas.user import UserActiveUpdate, UserOut, UserSuperadminUpdate

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("", response_model=list[UserOut])
def list_users(
    department_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    division_id: uuid.UUID | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.is_superadmin and not (department_id or project_id or division_id):
        return db.query(User).order_by(User.email).all()

    scope_count = sum(1 for v in (department_id, project_id, division_id) if v is not None)
    if scope_count != 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide exactly one of department_id/project_id/division_id (Superadmins may omit all to list everyone)",
        )

    scope = Scope(department_id=department_id, project_id=project_id, division_id=division_id)
    check_access(db, Principal(user=current_user), GrantRole.admin, scope)

    query = db.query(User).join(Grant, Grant.user_id == User.id)
    if department_id:
        query = query.filter(Grant.department_id == department_id)
    elif project_id:
        query = query.filter(Grant.project_id == project_id)
    else:
        query = query.filter(Grant.division_id == division_id)
    return query.distinct().order_by(User.email).all()


@router.patch("/{user_id}", response_model=UserOut)
def update_user_active(
    user_id: uuid.UUID,
    payload: UserActiveUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not current_user.is_superadmin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only a Superadmin can deactivate a user")

    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    user.is_active = payload.is_active
    db.commit()
    db.refresh(user)
    return user


@router.patch("/{user_id}/superadmin", response_model=UserOut)
def update_user_superadmin(
    user_id: uuid.UUID,
    payload: UserSuperadminUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not current_user.is_superadmin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only a Superadmin can grant/revoke Superadmin")

    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    user.is_superadmin = payload.is_superadmin
    db.commit()
    db.refresh(user)
    return user
