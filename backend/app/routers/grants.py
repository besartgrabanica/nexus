import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_current_user
from app.core.permissions import Scope, check_unit_admin
from app.database import get_db
from app.models import Grant, User
from app.schemas.grant import GrantCreate, GrantOut, GrantUpdate
from app.services.access_log import describe_principal, describe_scope, record_access_event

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
    if not (current_user.is_administrator or current_user.is_auditor) or department_id or project_id or division_id:
        scope_count = sum(1 for v in (department_id, project_id, division_id) if v is not None)
        if scope_count != 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Provide exactly one of department_id/project_id/division_id (Administrators and Auditors may omit)",
            )
        scope = Scope(department_id=department_id, project_id=project_id, division_id=division_id)
        if not current_user.is_auditor:
            check_unit_admin(db, Principal(user=current_user), scope)

    # Grants on a folder or wiki page are managed under /api/access.
    query = db.query(Grant).filter(Grant.folder_id.is_(None), Grant.wiki_page_id.is_(None))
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
    check_unit_admin(db, Principal(user=current_user), scope)

    grant = Grant(
        user_id=payload.user_id,
        team_id=payload.team_id,
        role=payload.role,
        can_download=payload.can_download,
        created_by=current_user.id,
        department_id=payload.department_id,
        project_id=payload.project_id,
        division_id=payload.division_id,
    )
    db.add(grant)
    scope_kwargs = dict(department_id=payload.department_id, project_id=payload.project_id, division_id=payload.division_id)
    who = describe_principal(db, user_id=payload.user_id, team_id=payload.team_id)
    record_access_event(
        db,
        actor=current_user,
        event_type="grant_created",
        summary=f"{who} was made {payload.role.value} of {describe_scope(db, **scope_kwargs)}",
        details={
            "role": payload.role.value,
            "can_download": payload.can_download,
            "user_id": str(payload.user_id) if payload.user_id else None,
            "team_id": str(payload.team_id) if payload.team_id else None,
            "self_granted": payload.user_id == current_user.id,
            **{k: str(v) for k, v in scope_kwargs.items() if v is not None},
        },
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This user/team already has a grant at this scope")
    db.refresh(grant)
    return grant


def _unit_grant_or_404(db: Session, grant_id: uuid.UUID) -> Grant:
    grant = db.get(Grant, grant_id)
    if not grant or grant.folder_id is not None or grant.wiki_page_id is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grant not found")
    return grant


@router.patch("/{grant_id}", response_model=GrantOut)
def update_grant(
    grant_id: uuid.UUID, payload: GrantUpdate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    grant = _unit_grant_or_404(db, grant_id)
    scope_kwargs = dict(department_id=grant.department_id, project_id=grant.project_id, division_id=grant.division_id)
    check_unit_admin(db, Principal(user=current_user), Scope(**scope_kwargs))

    before = (grant.role.value, grant.can_download)
    if payload.role is not None:
        grant.role = payload.role
    if payload.can_download is not None:
        grant.can_download = payload.can_download
    after = (grant.role.value, grant.can_download)
    if after != before:
        who = describe_principal(db, user_id=grant.user_id, team_id=grant.team_id)
        record_access_event(
            db,
            actor=current_user,
            event_type="grant_changed",
            summary=(
                f"{who} on {describe_scope(db, **scope_kwargs)}: {before[0]}{'' if before[1] else ' (no download)'}"
                f" → {after[0]}{'' if after[1] else ' (no download)'}"
            ),
            details={"from": {"role": before[0], "can_download": before[1]}, "to": {"role": after[0], "can_download": after[1]},
                     "self_granted": grant.user_id == current_user.id},
        )
    db.commit()
    db.refresh(grant)
    return grant


@router.delete("/{grant_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_grant(grant_id: uuid.UUID, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    grant = db.get(Grant, grant_id)
    if grant and (grant.folder_id is not None or grant.wiki_page_id is not None):
        grant = None
    if not grant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grant not found")

    scope = Scope(department_id=grant.department_id, project_id=grant.project_id, division_id=grant.division_id)
    check_unit_admin(db, Principal(user=current_user), scope)

    scope_kwargs = dict(department_id=grant.department_id, project_id=grant.project_id, division_id=grant.division_id)
    who = describe_principal(db, user_id=grant.user_id, team_id=grant.team_id)
    record_access_event(
        db,
        actor=current_user,
        event_type="grant_removed",
        summary=f"{who} is no longer {grant.role.value} of {describe_scope(db, **scope_kwargs)}",
        details={
            "role": grant.role.value,
            "user_id": str(grant.user_id) if grant.user_id else None,
            "team_id": str(grant.team_id) if grant.team_id else None,
            **{k: str(v) for k, v in scope_kwargs.items() if v is not None},
        },
    )
    db.delete(grant)
    db.commit()
