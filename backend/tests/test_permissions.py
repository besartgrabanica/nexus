import pytest
from fastapi import HTTPException

from app.core.auth_deps import Principal
from app.core.permissions import Scope, check_access, list_accessible_scope_ids, resolve_effective_role
from app.models import Department, Division, Grant, GrantRole, Project

from tests.conftest import make_user


def test_deny_by_default(db):
    user = make_user(db)
    department = Department(name="HR")
    db.add(department)
    db.flush()

    assert resolve_effective_role(db, user, Scope(department_id=department.id)) is None


def test_department_grant_does_not_leak_into_linked_project(db):
    from app.models import ProjectDepartment

    user = make_user(db)
    department = Department(name="HR")
    project = Project(name="EON")
    db.add_all([department, project])
    db.flush()
    db.add(ProjectDepartment(project_id=project.id, department_id=department.id))
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.flush()

    assert resolve_effective_role(db, user, Scope(department_id=department.id)) == GrantRole.editor
    assert resolve_effective_role(db, user, Scope(project_id=project.id)) is None


def test_project_grant_does_not_leak_into_linked_department(db):
    from app.models import ProjectDepartment

    user = make_user(db)
    department = Department(name="IT")
    project = Project(name="Freenet")
    db.add_all([department, project])
    db.flush()
    db.add(ProjectDepartment(project_id=project.id, department_id=department.id))
    db.add(Grant(user_id=user.id, role=GrantRole.admin, project_id=project.id))
    db.flush()

    assert resolve_effective_role(db, user, Scope(project_id=project.id)) == GrantRole.admin
    assert resolve_effective_role(db, user, Scope(department_id=department.id)) is None


def test_division_inherits_from_department_parent(db):
    user = make_user(db)
    department = Department(name="Quality Control")
    db.add(department)
    db.flush()
    division = Division(name="Audits", department_id=department.id)
    db.add(division)
    db.add(Grant(user_id=user.id, role=GrantRole.viewer, department_id=department.id))
    db.flush()

    assert resolve_effective_role(db, user, Scope(division_id=division.id)) == GrantRole.viewer


def test_division_inherits_from_project_parent(db):
    user = make_user(db)
    project = Project(name="Sixt")
    db.add(project)
    db.flush()
    division = Division(name="Onboarding", project_id=project.id)
    db.add(division)
    db.add(Grant(user_id=user.id, role=GrantRole.uploader, project_id=project.id))
    db.flush()

    assert resolve_effective_role(db, user, Scope(division_id=division.id)) == GrantRole.uploader


def test_direct_division_grant_overrides_parent_even_if_lower(db):
    user = make_user(db)
    department = Department(name="Finance")
    db.add(department)
    db.flush()
    division = Division(name="Sensitive", department_id=department.id)
    db.add(division)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.add(Grant(user_id=user.id, role=GrantRole.viewer, division_id=division.id))
    db.flush()

    assert resolve_effective_role(db, user, Scope(division_id=division.id)) == GrantRole.viewer
    assert resolve_effective_role(db, user, Scope(department_id=department.id)) == GrantRole.editor


def test_direct_division_grant_overrides_parent_when_higher(db):
    user = make_user(db)
    department = Department(name="Legal")
    db.add(department)
    db.flush()
    division = Division(name="Contracts", department_id=department.id)
    db.add(division)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.viewer, department_id=department.id))
    db.add(Grant(user_id=user.id, role=GrantRole.admin, division_id=division.id))
    db.flush()

    assert resolve_effective_role(db, user, Scope(division_id=division.id)) == GrantRole.admin


def test_superadmin_bypasses_everything(db):
    user = make_user(db, superadmin=True)
    department = Department(name="AI & Automation")
    db.add(department)
    db.flush()

    assert resolve_effective_role(db, user, Scope(department_id=department.id)) == GrantRole.admin


def test_check_access_raises_403_without_grant(db):
    user = make_user(db)
    department = Department(name="Learning & Development")
    db.add(department)
    db.flush()

    with pytest.raises(HTTPException) as exc_info:
        check_access(db, Principal(user=user), GrantRole.viewer, Scope(department_id=department.id))
    assert exc_info.value.status_code == 403


def test_list_accessible_scope_ids_includes_inherited_divisions(db):
    user = make_user(db)
    department = Department(name="HR2")
    db.add(department)
    db.flush()
    div_a = Division(name="A", department_id=department.id)
    div_b = Division(name="B", department_id=department.id)  # has its own lower override
    db.add_all([div_a, div_b])
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.add(Grant(user_id=user.id, role=GrantRole.viewer, division_id=div_b.id))
    db.flush()

    dept_ids, proj_ids, div_ids = list_accessible_scope_ids(db, Principal(user=user), GrantRole.editor)
    assert department.id in dept_ids
    assert div_a.id in div_ids  # inherited editor
    assert div_b.id not in div_ids  # overridden down to viewer, doesn't meet editor threshold


def test_list_accessible_scope_ids_unrestricted_for_superadmin(db):
    user = make_user(db, superadmin=True)
    assert list_accessible_scope_ids(db, Principal(user=user)) is None
