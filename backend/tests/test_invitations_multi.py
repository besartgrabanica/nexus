"""One invitation: a tool-wide role, several unit roles and teams together."""
import uuid

from app.models import Department, Grant, GrantRole, Invitation, Project, Team, TeamMembership, User

from tests.conftest import auth_headers, make_user


def _setup(db):
    tag = uuid.uuid4().hex[:6]
    hr, finance = Department(name=f"HR {tag}"), Department(name=f"Finance {tag}")
    eon = Project(name=f"EON {tag}")
    team = Team(name=f"Works council {tag}")
    db.add_all([hr, finance, eon, team])
    admin = make_user(db, email=f"inv-admin-{tag}@example.com", superadmin=True)
    db.commit()
    return admin, hr, finance, eon, team


def _accept(client, db, email):
    token = db.query(Invitation).filter_by(email=email).one().token
    resp = client.post(f"/api/invitations/{token}/accept", json={"full_name": "New Person", "password": "Secret123!x"})
    assert resp.status_code == 200, resp.text
    return db.query(User).filter_by(email=email).one()


def test_several_units_and_a_team_in_one_invitation(client, db):
    admin, hr, finance, eon, team = _setup(db)
    email = f"multi-{uuid.uuid4().hex[:6]}@example.com"
    body = {
        "email": email,
        "assignments": [
            {"department_id": str(hr.id), "role": "reader"},
            {"department_id": str(finance.id), "role": "editor"},
            {"project_id": str(eon.id), "role": "manager"},
        ],
        "team_ids": [str(team.id)],
    }
    resp = client.post("/api/invitations", json=body, headers=auth_headers(admin))
    assert resp.status_code == 200, resp.text
    assert resp.json()["platform_role"] == "member" and len(resp.json()["assignments"]) == 3

    user = _accept(client, db, email)
    assert user.platform_role == "member"
    grants = {(g.department_id or g.project_id): g.role for g in db.query(Grant).filter_by(user_id=user.id)}
    assert grants == {hr.id: GrantRole.reader, finance.id: GrantRole.editor, eon.id: GrantRole.manager}
    assert db.query(TeamMembership).filter_by(user_id=user.id, team_id=team.id).count() == 1


def test_auditor_with_a_stronger_unit_role(client, db):
    admin, hr, finance, _eon, _team = _setup(db)
    email = f"aud-{uuid.uuid4().hex[:6]}@example.com"
    headers = auth_headers(admin)
    # Reading is what an Auditor has everywhere already.
    redundant = {"email": email, "platform_role": "auditor", "assignments": [{"department_id": str(hr.id), "role": "reader"}]}
    assert client.post("/api/invitations", json=redundant, headers=headers).status_code == 422
    body = {"email": email, "platform_role": "auditor", "assignments": [{"department_id": str(finance.id), "role": "editor"}]}
    assert client.post("/api/invitations", json=body, headers=headers).status_code == 200
    user = _accept(client, db, email)
    assert user.platform_role == "auditor"
    assert [g.role for g in db.query(Grant).filter_by(user_id=user.id)] == [GrantRole.editor]


def test_administrator_takes_nothing_else_and_empty_is_refused(client, db):
    admin, hr, _finance, _eon, team = _setup(db)
    headers = auth_headers(admin)
    email = f"adm-{uuid.uuid4().hex[:6]}@example.com"
    with_unit = {"email": email, "platform_role": "administrator", "assignments": [{"department_id": str(hr.id), "role": "manager"}]}
    assert client.post("/api/invitations", json=with_unit, headers=headers).status_code == 422
    with_team = {"email": email, "platform_role": "administrator", "team_ids": [str(team.id)]}
    assert client.post("/api/invitations", json=with_team, headers=headers).status_code == 422
    assert client.post("/api/invitations", json={"email": email}, headers=headers).status_code == 422
    twice = {"email": email, "assignments": [{"department_id": str(hr.id), "role": "reader"}, {"department_id": str(hr.id), "role": "editor"}]}
    assert client.post("/api/invitations", json=twice, headers=headers).status_code == 422
    assert client.post("/api/invitations", json={"email": email, "platform_role": "administrator"}, headers=headers).status_code == 200
    assert _accept(client, db, email).platform_role == "administrator"


def test_unit_manager_can_only_invite_into_their_own_units(client, db):
    _admin, hr, finance, _eon, team = _setup(db)
    manager = make_user(db, email=f"inv-mgr-{uuid.uuid4().hex[:6]}@example.com")
    db.add(Grant(user_id=manager.id, role=GrantRole.manager, department_id=hr.id))
    db.commit()
    headers = auth_headers(manager)
    email = f"byman-{uuid.uuid4().hex[:6]}@example.com"
    own = {"department_id": str(hr.id), "role": "author"}
    assert client.post("/api/invitations", json={"email": email, "assignments": [own, {"department_id": str(finance.id), "role": "reader"}]}, headers=headers).status_code == 403
    assert client.post("/api/invitations", json={"email": email, "assignments": [own], "team_ids": [str(team.id)]}, headers=headers).status_code == 403
    assert client.post("/api/invitations", json={"email": email, "platform_role": "auditor"}, headers=headers).status_code == 403
    assert client.post("/api/invitations", json={"email": email, "assignments": [own]}, headers=headers).status_code == 200
    # The older single-role form still works.
    assert client.post("/api/invitations", json={"email": f"old-{email}", "role": "reader", "department_id": str(hr.id)}, headers=headers).status_code == 200
    assert [g.role for g in db.query(Grant).filter_by(user_id=_accept(client, db, f"old-{email}").id)] == [GrantRole.reader]
