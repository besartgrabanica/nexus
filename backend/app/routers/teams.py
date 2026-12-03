import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth_deps import get_current_user, get_principal
from app.database import get_db
from app.models import Team, TeamMembership, User
from app.schemas.team import TeamCreate, TeamMemberAdd, TeamMemberOut, TeamOut, TeamUpdate

router = APIRouter(prefix="/api/teams", tags=["teams"])


def _require_administrator(current_user: User):
    if not current_user.is_administrator:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrators only")


def _member_out(membership: TeamMembership) -> TeamMemberOut:
    return TeamMemberOut(
        id=membership.id, user_id=membership.user_id, email=membership.user.email, full_name=membership.user.full_name,
        created_at=membership.created_at,
    )


@router.get("", response_model=list[TeamOut], dependencies=[Depends(get_principal)])
def list_teams(db: Session = Depends(get_db)):
    return db.query(Team).order_by(Team.name).all()


@router.post("", response_model=TeamOut)
def create_team(payload: TeamCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_administrator(current_user)
    team = Team(name=payload.name, description=payload.description)
    db.add(team)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A team with this name already exists")
    db.refresh(team)
    return team


@router.get("/{team_id}", response_model=TeamOut, dependencies=[Depends(get_principal)])
def get_team(team_id: uuid.UUID, db: Session = Depends(get_db)):
    team = db.get(Team, team_id)
    if not team:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found")
    return team


@router.patch("/{team_id}", response_model=TeamOut)
def update_team(
    team_id: uuid.UUID, payload: TeamUpdate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    _require_administrator(current_user)
    team = db.get(Team, team_id)
    if not team:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found")
    if payload.name is not None:
        team.name = payload.name
    if payload.description is not None:
        team.description = payload.description
    db.commit()
    db.refresh(team)
    return team


@router.delete("/{team_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_team(team_id: uuid.UUID, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_administrator(current_user)
    team = db.get(Team, team_id)
    if not team:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found")
    db.delete(team)
    db.commit()


@router.get("/{team_id}/members", response_model=list[TeamMemberOut], dependencies=[Depends(get_principal)])
def list_team_members(team_id: uuid.UUID, db: Session = Depends(get_db)):
    team = db.get(Team, team_id)
    if not team:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found")
    memberships = db.query(TeamMembership).filter_by(team_id=team_id).all()
    return [_member_out(m) for m in memberships]


@router.post("/{team_id}/members", response_model=TeamMemberOut)
def add_team_member(
    team_id: uuid.UUID, payload: TeamMemberAdd, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    _require_administrator(current_user)
    team = db.get(Team, team_id)
    if not team:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found")
    if not db.get(User, payload.user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    membership = db.query(TeamMembership).filter_by(team_id=team_id, user_id=payload.user_id).first()
    if not membership:
        membership = TeamMembership(team_id=team_id, user_id=payload.user_id)
        db.add(membership)
        db.commit()
        db.refresh(membership)
    return _member_out(membership)


@router.delete("/{team_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_team_member(
    team_id: uuid.UUID, user_id: uuid.UUID, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    _require_administrator(current_user)
    membership = db.query(TeamMembership).filter_by(team_id=team_id, user_id=user_id).first()
    if membership:
        db.delete(membership)
        db.commit()
