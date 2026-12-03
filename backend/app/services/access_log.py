from sqlalchemy.orm import Session

from app.models import AccessEvent, Department, Division, Project, Team, User


def describe_scope(db: Session, *, department_id=None, project_id=None, division_id=None) -> str:
    if department_id is not None:
        row = db.get(Department, department_id)
        return f"department \"{row.name}\"" if row else "a department"
    if project_id is not None:
        row = db.get(Project, project_id)
        return f"project \"{row.name}\"" if row else "a project"
    if division_id is not None:
        row = db.get(Division, division_id)
        return f"division \"{row.name}\"" if row else "a division"
    return "the whole tool"


def describe_principal(db: Session, *, user_id=None, team_id=None) -> str:
    if user_id is not None:
        row = db.get(User, user_id)
        return row.email if row else "a removed user"
    row = db.get(Team, team_id) if team_id is not None else None
    return f"team \"{row.name}\"" if row else "a removed team"


def record_access_event(db: Session, *, actor: User, event_type: str, summary: str, details: dict | None = None) -> None:
    """Adds the event to the session; the caller commits it together with
    the change it describes, so neither can exist without the other."""
    db.add(
        AccessEvent(
            event_type=event_type,
            actor_user_id=actor.id,
            actor_label=actor.email,
            summary=summary,
            details=details,
        )
    )
