import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_current_user
from app.core.permissions import Scope, check_access
from app.database import get_db
from app.models import Grant, GrantRole, User
from app.models.user import PlatformRole
from app.schemas.user import UserActiveUpdate, UserOut, UserPlatformRoleUpdate, UserSearchResult
from app.services.access_log import record_access_event

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/search", response_model=list[UserSearchResult])
def search_users(q: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Directory-style lookup for populating user pickers (share-with-user,
    add-team-member) — deliberately open to any authenticated human, unlike
    list_users below (Administrator/Auditor or scope-editor+). Minimal fields only."""
    if len(q.strip()) < 2:
        return []
    return (
        db.query(User)
        .filter(
            User.is_active.is_(True),
            or_(User.email.ilike(f"%{q}%"), User.full_name.ilike(f"%{q}%"), User.username.ilike(f"%{q}%")),
        )
        .order_by(User.email)
        .limit(20)
        .all()
    )


@router.get("", response_model=list[UserOut])
def list_users(
    department_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    division_id: uuid.UUID | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if (current_user.is_administrator or current_user.is_auditor) and not (department_id or project_id or division_id):
        return db.query(User).order_by(User.email).all()

    scope_count = sum(1 for v in (department_id, project_id, division_id) if v is not None)
    if scope_count != 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide exactly one of department_id/project_id/division_id (Administrators and Auditors may omit all to list everyone)",
        )

    scope = Scope(department_id=department_id, project_id=project_id, division_id=division_id)
    # editor+ (not admin-only): approval-submission needs any editor to be able
    # to see who else has access to the same scope in order to pick an approver.
    if not (current_user.is_administrator or current_user.is_auditor):
        check_access(db, Principal(user=current_user), GrantRole.editor, scope)

    query = db.query(User).join(Grant, Grant.user_id == User.id)
    if department_id:
        query = query.filter(Grant.department_id == department_id)
    elif project_id:
        query = query.filter(Grant.project_id == project_id)
    else:
        query = query.filter(Grant.division_id == division_id)
    return query.distinct().order_by(User.email).all()


def _active_administrators(db: Session) -> int:
    # Row locks, so two Administrators demoting each other at the same
    # moment can't both pass the "someone is left" check.
    rows = (
        db.query(User.id)
        .filter(User.platform_role == PlatformRole.administrator.value, User.is_active.is_(True))
        .with_for_update()
        .all()
    )
    return len(rows)


def _refuse_if_last_administrator(db: Session, user: User) -> None:
    """The tool must never be left with nobody able to administer it."""
    if user.is_administrator and user.is_active and _active_administrators(db) <= 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This is the only active Administrator. Make someone else an Administrator first.",
        )


@router.patch("/{user_id}", response_model=UserOut)
def update_user_active(
    user_id: uuid.UUID,
    payload: UserActiveUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not current_user.is_administrator:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only an Administrator can deactivate a user")

    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if payload.is_active != user.is_active:
        if not payload.is_active:
            _refuse_if_last_administrator(db, user)
        user.is_active = payload.is_active
        record_access_event(
            db,
            actor=current_user,
            event_type="user_activated" if payload.is_active else "user_deactivated",
            summary=f"{user.email} was {'reactivated' if payload.is_active else 'deactivated'}",
            details={"user_id": str(user.id)},
        )
    db.commit()
    db.refresh(user)
    return user


@router.patch("/{user_id}/platform-role", response_model=UserOut)
def update_user_platform_role(
    user_id: uuid.UUID,
    payload: UserPlatformRoleUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not current_user.is_administrator:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only an Administrator can change tool-wide roles")

    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    new_role = payload.platform_role.value
    if new_role != user.platform_role:
        if new_role != PlatformRole.administrator.value:
            _refuse_if_last_administrator(db, user)
        previous = user.platform_role
        user.platform_role = new_role
        record_access_event(
            db,
            actor=current_user,
            event_type="platform_role_changed",
            summary=f"{user.email} changed from {previous} to {new_role}",
            details={"user_id": str(user.id), "from": previous, "to": new_role},
        )
    db.commit()
    db.refresh(user)
    return user
