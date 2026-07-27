from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_current_user
from app.core.permissions import Scope, check_access
from app.core.security import hash_password
from app.database import get_db
from app.models import Grant, GrantRole, Invitation, User
from app.schemas.invitation import InvitationAccept, InvitationCreate, InvitationOut
from app.services.notifications import send_invitation_email

router = APIRouter(prefix="/api/invitations", tags=["invitations"])


@router.post("", response_model=InvitationOut)
def create_invitation(
    payload: InvitationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.role == "superadmin":
        if not current_user.is_superadmin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only a Superadmin can invite another Superadmin")
    else:
        try:
            role = GrantRole(payload.role)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid role")

        scope = Scope(
            department_id=payload.department_id, project_id=payload.project_id, division_id=payload.division_id
        )
        check_access(db, Principal(user=current_user), GrantRole.admin, scope)

    invitation = Invitation(
        email=payload.email,
        full_name=payload.full_name,
        role=payload.role,
        department_id=payload.department_id,
        project_id=payload.project_id,
        division_id=payload.division_id,
        invited_by_id=current_user.id,
    )
    db.add(invitation)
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
        is_superadmin=(invitation.role == "superadmin"),
    )
    db.add(user)
    db.flush()

    if invitation.role != "superadmin":
        db.add(
            Grant(
                user_id=user.id,
                role=GrantRole(invitation.role),
                department_id=invitation.department_id,
                project_id=invitation.project_id,
                division_id=invitation.division_id,
            )
        )

    invitation.accepted_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(invitation)
    return invitation
