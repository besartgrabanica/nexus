import pytest
from fastapi import HTTPException

from app.core.auth_deps import Principal
from app.core.permissions import (
    Scope,
    check_access,
    check_document_access,
    filter_documents_by_access,
    has_document_access,
    list_accessible_scope_ids,
    resolve_document_role,
    resolve_effective_role,
)
from app.models import Department, Division, Document, DocumentShare, Grant, GrantRole, Project, Team, TeamMembership

from tests.conftest import make_user


def _make_team(db, name, *members):
    team = Team(name=name)
    db.add(team)
    db.flush()
    for user in members:
        db.add(TeamMembership(team_id=team.id, user_id=user.id))
    db.flush()
    return team


def _make_document(db, *, department_id=None, project_id=None, division_id=None, owner_id=None, title="Doc"):
    document = Document(
        title=title, doc_type="policy", department_id=department_id, project_id=project_id, division_id=division_id,
        owner_id=owner_id,
    )
    db.add(document)
    db.flush()
    return document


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
    db.add(Grant(user_id=user.id, role=GrantRole.manager, project_id=project.id))
    db.flush()

    assert resolve_effective_role(db, user, Scope(project_id=project.id)) == GrantRole.manager
    assert resolve_effective_role(db, user, Scope(department_id=department.id)) is None


def test_division_inherits_from_department_parent(db):
    user = make_user(db)
    department = Department(name="Quality Control")
    db.add(department)
    db.flush()
    division = Division(name="Audits", department_id=department.id)
    db.add(division)
    db.add(Grant(user_id=user.id, role=GrantRole.reader, department_id=department.id))
    db.flush()

    assert resolve_effective_role(db, user, Scope(division_id=division.id)) == GrantRole.reader


def test_division_inherits_from_project_parent(db):
    user = make_user(db)
    project = Project(name="Sixt")
    db.add(project)
    db.flush()
    division = Division(name="Onboarding", project_id=project.id)
    db.add(division)
    db.add(Grant(user_id=user.id, role=GrantRole.author, project_id=project.id))
    db.flush()

    assert resolve_effective_role(db, user, Scope(division_id=division.id)) == GrantRole.author


def test_direct_division_grant_overrides_parent_even_if_lower(db):
    user = make_user(db)
    department = Department(name="Finance")
    db.add(department)
    db.flush()
    division = Division(name="Sensitive", department_id=department.id)
    db.add(division)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.add(Grant(user_id=user.id, role=GrantRole.reader, division_id=division.id))
    db.flush()

    assert resolve_effective_role(db, user, Scope(division_id=division.id)) == GrantRole.reader
    assert resolve_effective_role(db, user, Scope(department_id=department.id)) == GrantRole.editor


def test_direct_division_grant_overrides_parent_when_higher(db):
    user = make_user(db)
    department = Department(name="Legal")
    db.add(department)
    db.flush()
    division = Division(name="Contracts", department_id=department.id)
    db.add(division)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.reader, department_id=department.id))
    db.add(Grant(user_id=user.id, role=GrantRole.manager, division_id=division.id))
    db.flush()

    assert resolve_effective_role(db, user, Scope(division_id=division.id)) == GrantRole.manager


def test_administrator_has_no_content_role_without_a_grant(db):
    user = make_user(db, superadmin=True)
    department = Department(name="AI & Automation")
    db.add(department)
    db.flush()

    assert resolve_effective_role(db, user, Scope(department_id=department.id)) is None
    with pytest.raises(HTTPException) as exc:
        check_access(db, Principal(user=user), GrantRole.reader, Scope(department_id=department.id))
    assert exc.value.status_code == 403


def test_check_access_raises_403_without_grant(db):
    user = make_user(db)
    department = Department(name="Learning & Development")
    db.add(department)
    db.flush()

    with pytest.raises(HTTPException) as exc_info:
        check_access(db, Principal(user=user), GrantRole.reader, Scope(department_id=department.id))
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
    db.add(Grant(user_id=user.id, role=GrantRole.reader, division_id=div_b.id))
    db.flush()

    dept_ids, proj_ids, div_ids = list_accessible_scope_ids(db, Principal(user=user), GrantRole.editor)
    assert department.id in dept_ids
    assert div_a.id in div_ids  # inherited editor
    assert div_b.id not in div_ids  # overridden down to viewer, doesn't meet editor threshold


def test_list_accessible_scope_ids_for_tool_wide_roles(db):
    administrator = make_user(db, email="scopes-admin@example.com", superadmin=True)
    assert list_accessible_scope_ids(db, Principal(user=administrator)) == (set(), set(), set())

    auditor = make_user(db, email="scopes-auditor@example.com", auditor=True)
    assert list_accessible_scope_ids(db, Principal(user=auditor)) is None  # reads everything
    assert list_accessible_scope_ids(db, Principal(user=auditor), GrantRole.author) == (set(), set(), set())


# --- Team-aware resolve_effective_role / list_accessible_scope_ids ---------


def test_team_grant_alone_works(db):
    user = make_user(db)
    department = Department(name="TeamOnlyDept")
    db.add(department)
    db.flush()
    team = _make_team(db, "Solo Team", user)
    db.add(Grant(team_id=team.id, role=GrantRole.editor, department_id=department.id))
    db.flush()

    assert resolve_effective_role(db, user, Scope(department_id=department.id)) == GrantRole.editor


def test_team_and_individual_grant_combine_via_max_team_higher(db):
    user = make_user(db)
    department = Department(name="MaxTeamHigherDept")
    db.add(department)
    db.flush()
    team = _make_team(db, "Higher Team", user)
    db.add(Grant(user_id=user.id, role=GrantRole.reader, department_id=department.id))
    db.add(Grant(team_id=team.id, role=GrantRole.manager, department_id=department.id))
    db.flush()

    assert resolve_effective_role(db, user, Scope(department_id=department.id)) == GrantRole.manager


def test_team_and_individual_grant_combine_via_max_individual_higher(db):
    user = make_user(db)
    department = Department(name="MaxIndividualHigherDept")
    db.add(department)
    db.flush()
    team = _make_team(db, "Lower Team", user)
    db.add(Grant(user_id=user.id, role=GrantRole.manager, department_id=department.id))
    db.add(Grant(team_id=team.id, role=GrantRole.reader, department_id=department.id))
    db.flush()

    assert resolve_effective_role(db, user, Scope(department_id=department.id)) == GrantRole.manager


def test_most_specific_division_still_wins_with_team_grants(db):
    user = make_user(db)
    department = Department(name="TeamDivisionDept")
    db.add(department)
    db.flush()
    division = Division(name="TeamDivision", department_id=department.id)
    db.add(division)
    db.flush()
    team = _make_team(db, "Division Team", user)
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.add(Grant(team_id=team.id, role=GrantRole.reader, division_id=division.id))
    db.flush()

    # Most-specific (division) still wins even though it's lower, exactly as
    # with individual grants — a team grant at the division counts the same
    # as a direct one for this override rule.
    assert resolve_effective_role(db, user, Scope(division_id=division.id)) == GrantRole.reader
    assert resolve_effective_role(db, user, Scope(department_id=department.id)) == GrantRole.editor


def test_list_accessible_scope_ids_max_combines_team_and_individual(db):
    user = make_user(db)
    department = Department(name="ListMaxDept")
    db.add(department)
    db.flush()
    team = _make_team(db, "List Max Team", user)
    db.add(Grant(user_id=user.id, role=GrantRole.reader, department_id=department.id))
    db.add(Grant(team_id=team.id, role=GrantRole.manager, department_id=department.id))
    db.flush()

    dept_ids, _, _ = list_accessible_scope_ids(db, Principal(user=user), GrantRole.manager)
    assert department.id in dept_ids  # only reachable if the two grants were MAX-combined, not just the individual one


# --- Document ownership + direct sharing -----------------------------------


def test_owner_always_has_full_control_with_zero_grants(db):
    owner = make_user(db, email="owner@example.com")
    department = Department(name="OwnerOnlyDept")
    db.add(department)
    db.flush()
    document = _make_document(db, department_id=department.id, owner_id=owner.id)

    assert resolve_document_role(db, Principal(user=owner), document) == GrantRole.manager


def test_resolve_document_role_denies_when_nothing_applies(db):
    user = make_user(db)
    department = Department(name="DenyDocDept")
    db.add(department)
    db.flush()
    document = _make_document(db, department_id=department.id)

    assert resolve_document_role(db, Principal(user=user), document) is None
    with pytest.raises(HTTPException) as exc_info:
        check_document_access(db, Principal(user=user), GrantRole.reader, document)
    assert exc_info.value.status_code == 403
    assert has_document_access(db, Principal(user=user), GrantRole.reader, document) is False


def test_document_share_is_additive_and_never_downgrades(db):
    user = make_user(db)
    department = Department(name="AdditiveDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    document = _make_document(db, department_id=department.id)
    db.flush()
    sharer = make_user(db, email="sharer@example.com")
    db.add(DocumentShare(document_id=document.id, user_id=user.id, role=GrantRole.reader, created_by=sharer.id))
    db.flush()

    # A lower-role share must not downgrade the editor access already held
    # via the department scope grant.
    assert resolve_document_role(db, Principal(user=user), document) == GrantRole.editor


def test_document_share_gives_exactly_shared_role_with_no_scope_access(db):
    user = make_user(db)
    department = Department(name="ShareOnlyDept")
    db.add(department)
    db.flush()
    document = _make_document(db, department_id=department.id)  # user has no grant here at all
    sharer = make_user(db, email="sharer2@example.com")
    db.add(DocumentShare(document_id=document.id, user_id=user.id, role=GrantRole.editor, created_by=sharer.id))
    db.flush()

    assert resolve_document_role(db, Principal(user=user), document) == GrantRole.editor


def test_document_share_via_team_gives_exactly_shared_role(db):
    user = make_user(db)
    department = Department(name="TeamShareOnlyDept")
    db.add(department)
    db.flush()
    document = _make_document(db, department_id=department.id)
    team = _make_team(db, "Share Team", user)
    sharer = make_user(db, email="sharer3@example.com")
    db.add(DocumentShare(document_id=document.id, team_id=team.id, role=GrantRole.author, created_by=sharer.id))
    db.flush()

    assert resolve_document_role(db, Principal(user=user), document) == GrantRole.author


def test_filter_documents_by_access_surfaces_owned_and_shared_documents(db):
    user = make_user(db)
    hidden_department = Department(name="FilterHiddenDept")  # user has no grant here
    db.add(hidden_department)
    db.flush()
    owned_doc = _make_document(db, department_id=hidden_department.id, owner_id=user.id, title="Owned")
    shared_doc = _make_document(db, department_id=hidden_department.id, title="Shared")
    unreachable_doc = _make_document(db, department_id=hidden_department.id, title="Unreachable")
    sharer = make_user(db, email="sharer4@example.com")
    db.add(DocumentShare(document_id=shared_doc.id, user_id=user.id, role=GrantRole.reader, created_by=sharer.id))
    db.commit()

    results = filter_documents_by_access(db.query(Document), Principal(user=user), db).all()
    result_ids = {d.id for d in results}
    assert owned_doc.id in result_ids
    assert shared_doc.id in result_ids
    assert unreachable_doc.id not in result_ids


def test_filter_documents_by_access_respects_min_role_for_shares(db):
    user = make_user(db)
    department = Department(name="FilterMinRoleDept")
    db.add(department)
    db.flush()
    low_share_doc = _make_document(db, department_id=department.id, title="LowShare")
    sharer = make_user(db, email="sharer5@example.com")
    db.add(DocumentShare(document_id=low_share_doc.id, user_id=user.id, role=GrantRole.reader, created_by=sharer.id))
    db.commit()

    results = filter_documents_by_access(db.query(Document), Principal(user=user), db, min_role=GrantRole.editor).all()
    assert low_share_doc.id not in {d.id for d in results}
