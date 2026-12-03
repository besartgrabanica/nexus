import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_current_user
from app.core.permissions import Scope, check_unit_admin
from app.core.security import hash_password
from app.database import get_db
from app.models import Department, Division, Grant, GrantRole, Invitation, Project, Team, TeamMembership, User
from app.schemas.invitation import InvitationAccept, InvitationCreate, InvitationOut
from app.services.access_log import describe_scope, record_access_event
from app.services.notifications import send_invitation_email

router = APIRouter(prefix="/api/invitations", tags=["invitations"])


@router.post("", response_model=InvitationOut)
def create_invitation(
    payload: InvitationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    principal = Principal(user=current_user)
    if (payload.platform_role != "member" or payload.team_ids) and not current_user.is_administrator:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only an Administrator can invite someone to a tool-wide role or into a team",
        )
    for assignment in payload.assignments:
        check_unit_admin(db, principal, Scope(**assignment.unit))
    teams = db.query(Team).filter(Team.id.in_(payload.team_ids)).all() if payload.team_ids else []
    if len(teams) != len(payload.team_ids):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found")

    # The summary columns hold a unit only when the invitation is for
    # exactly one unit role and nothing tool-wide (the older, single form).
    single = payload.assignments[0].unit if payload.platform_role == "member" and len(payload.assignments) == 1 else {}
    invitation = Invitation(
        email=payload.email,
        full_name=payload.full_name,
        role=payload.summary_role,
        platform_role=payload.platform_role,
        assignments=[assignment.stored() for assignment in payload.assignments],
        team_ids=[str(team_id) for team_id in payload.team_ids],
        invited_by_id=current_user.id,
        **single,
    )
    db.add(invitation)
    parts = []
    if payload.platform_role != "member":
        parts.append(f"tool-wide {payload.platform_role}")
    parts += [f"{assignment.role.value} of {describe_scope(db, **assignment.unit)}" for assignment in payload.assignments]
    parts += [f'member of team "{team.name}"' for team in teams]
    record_access_event(
        db,
        actor=current_user,
        event_type="invitation_sent",
        summary=f"{payload.email} was invited as {', '.join(parts)}",
        details={
            "email": payload.email,
            "platform_role": payload.platform_role,
            "assignments": invitation.assignments,
            "team_ids": invitation.team_ids,
        },
    )
    db.commit()
    db.refresh(invitation)
    send_invitation_email(invitation.email, invitation.token)
    return invitation


@router.get("/{token}", response_model=InvitationOut)
def get_invitation(token: str, db: Session = Depends(get_db)):
    invitation = db.query(Invitation).filter(Invitation.token == token).first()
    if not invitation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    return invitation


@router.post("/{token}/accept", response_model=InvitationOut)
def accept_invitation(token: str, payload: InvitationAccept, db: Session = Depends(get_db)):
    invitation = db.query(Invitation).filter(Invitation.token == token).first()
    if not invitation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    if invitation.accepted_at is not None:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Invitation already accepted")
    if invitation.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Invitation has expired")

    existing = db.query(User).filter(User.email == invitation.email).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A user with this email already exists")

    user = User(
        email=invitation.email,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        platform_role=invitation.platform_role,
    )
    db.add(user)
    db.flush()

    # A unit or team deleted since the invitation went out is skipped.
    unit_models = {"department_id": Department, "project_id": Project, "division_id": Division}
    for entry in invitation.assignments or []:
        unit = {key: uuid.UUID(entry[key]) for key in unit_models if entry.get(key)}
        if len(unit) != 1:
            continue
        ((key, unit_id),) = unit.items()
        if db.get(unit_models[key], unit_id) is not None:
            db.add(Grant(user_id=user.id, role=GrantRole(entry["role"]), **unit))
    for team_id in invitation.team_ids or []:
        if db.get(Team, uuid.UUID(team_id)) is not None:
            db.add(TeamMembership(team_id=uuid.UUID(team_id), user_id=user.id))

    invitation.accepted_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(invitation)
    return invitation
