from dataclasses import dataclass
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal
from app.models import Division, Grant, GrantRole
from app.models.grant import ROLE_RANK


@dataclass(frozen=True)
class Scope:
    department_id: Optional[object] = None
    project_id: Optional[object] = None
    division_id: Optional[object] = None

    def __post_init__(self):
        set_count = sum(1 for v in (self.department_id, self.project_id, self.division_id) if v is not None)
        if set_count != 1:
            raise ValueError("Scope must have exactly one of department_id/project_id/division_id set")


def resolve_effective_role(db: Session, user, scope: Scope) -> Optional[GrantRole]:
    """Implements the finalized permission-resolution algorithm:
    deny-by-default, department<->project M2M linkage is never a permission
    path, a Division inherits only from its own single direct parent, and
    the most specific applicable grant always wins (even if lower than what
    would otherwise be inherited)."""
    if user.is_superadmin:
        return GrantRole.admin

    if scope.division_id is not None:
        grant = db.query(Grant).filter_by(user_id=user.id, division_id=scope.division_id).first()
        if grant:
            return grant.role
        division = db.get(Division, scope.division_id)
        if division is None:
            return None
        if division.department_id:
            return resolve_effective_role(db, user, Scope(department_id=division.department_id))
        return resolve_effective_role(db, user, Scope(project_id=division.project_id))

    if scope.department_id is not None:
        grant = db.query(Grant).filter_by(user_id=user.id, department_id=scope.department_id).first()
        return grant.role if grant else None

    if scope.project_id is not None:
        grant = db.query(Grant).filter_by(user_id=user.id, project_id=scope.project_id).first()
        return grant.role if grant else None

    return None


def check_access(db: Session, principal: Principal, min_role: GrantRole, scope: Scope) -> None:
    """Raises 403 unless the principal meets min_role at the given scope.
    Superadmins and service API keys always pass (service keys are only
    ever wired into document routers to begin with)."""
    if principal.is_service or principal.is_superadmin:
        return

    role = resolve_effective_role(db, principal.user, scope)
    if role is None or ROLE_RANK[role] < ROLE_RANK[min_role]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions for this scope")


def list_accessible_scope_ids(db: Session, principal: Principal, min_role: GrantRole = GrantRole.viewer):
    """Returns (department_ids, project_ids, division_ids) sets the principal
    has at least min_role on, honoring inheritance + override rules. Returns
    None (meaning "unrestricted") for Superadmins and service keys."""
    if principal.is_service or principal.is_superadmin:
        return None

    min_rank = ROLE_RANK[min_role]
    user = principal.user
    grants = db.query(Grant).filter(Grant.user_id == user.id).all()

    dept_rank = {g.department_id: ROLE_RANK[g.role] for g in grants if g.department_id}
    proj_rank = {g.project_id: ROLE_RANK[g.role] for g in grants if g.project_id}
    div_rank = {g.division_id: ROLE_RANK[g.role] for g in grants if g.division_id}

    department_ids = {d for d, r in dept_rank.items() if r >= min_rank}
    project_ids = {p for p, r in proj_rank.items() if r >= min_rank}

    division_ids = {d for d, r in div_rank.items() if r >= min_rank}

    if dept_rank or proj_rank:
        candidate_divisions = (
            db.query(Division)
            .filter(or_(Division.department_id.in_(dept_rank.keys()), Division.project_id.in_(proj_rank.keys())))
            .all()
        )
        for division in candidate_divisions:
            if division.id in div_rank:
                continue  # has its own direct grant — already resolved above, don't inherit
            parent_rank = dept_rank.get(division.department_id) if division.department_id else proj_rank.get(
                division.project_id
            )
            if parent_rank is not None and parent_rank >= min_rank:
                division_ids.add(division.id)

    return department_ids, project_ids, division_ids
