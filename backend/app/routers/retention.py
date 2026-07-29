import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_principal
from app.core.permissions import Scope, check_access
from app.database import get_db
from app.models import GrantRole, RetentionPolicy
from app.schemas.retention import RetentionPolicyCreate, RetentionPolicyOut, RetentionPolicyUpdate

router = APIRouter(prefix="/api/retention-policies", tags=["retention"])


def _check_policy_admin(db: Session, principal: Principal, department_id, project_id) -> None:
    if department_id is None and project_id is None:
        if not principal.is_superadmin and not principal.is_service:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Global retention policies are Superadmin-only")
        return
    check_access(db, principal, GrantRole.admin, Scope(department_id=department_id, project_id=project_id))


@router.post("", response_model=RetentionPolicyOut)
def create_retention_policy(
    payload: RetentionPolicyCreate, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    _check_policy_admin(db, principal, payload.department_id, payload.project_id)
    policy = RetentionPolicy(
        name=payload.name,
        department_id=payload.department_id,
        project_id=payload.project_id,
        retire_after_days=payload.retire_after_days,
        delete_after_days=payload.delete_after_days,
    )
    db.add(policy)
    db.commit()
    db.refresh(policy)
    return policy


@router.get("", response_model=list[RetentionPolicyOut])
def list_retention_policies(
    department_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    query = db.query(RetentionPolicy)
    if department_id:
        query = query.filter(RetentionPolicy.department_id == department_id)
    if project_id:
        query = query.filter(RetentionPolicy.project_id == project_id)
    return query.order_by(RetentionPolicy.name).all()


@router.patch("/{policy_id}", response_model=RetentionPolicyOut)
def update_retention_policy(
    policy_id: uuid.UUID,
    payload: RetentionPolicyUpdate,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    policy = db.get(RetentionPolicy, policy_id)
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Retention policy not found")
    _check_policy_admin(db, principal, policy.department_id, policy.project_id)

    if payload.name is not None:
        policy.name = payload.name
    if payload.retire_after_days is not None:
        policy.retire_after_days = payload.retire_after_days
    if payload.delete_after_days is not None:
        policy.delete_after_days = payload.delete_after_days
    db.commit()
    db.refresh(policy)
    return policy


@router.delete("/{policy_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_retention_policy(policy_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    policy = db.get(RetentionPolicy, policy_id)
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Retention policy not found")
    _check_policy_admin(db, principal, policy.department_id, policy.project_id)
    db.delete(policy)
    db.commit()
