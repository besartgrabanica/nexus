from app.models import Team, TeamMembership

from tests.conftest import auth_headers, make_user


def test_create_team_requires_superadmin(client, db):
    user = make_user(db, email="notsuper@example.com")
    resp = client.post("/api/teams", json={"name": "Design"}, headers=auth_headers(user))
    assert resp.status_code == 403


def test_superadmin_can_create_team(client, db):
    admin = make_user(db, email="teamsuper@example.com", superadmin=True)
    resp = client.post("/api/teams", json={"name": "Design Team", "description": "Cross-functional design"}, headers=auth_headers(admin))
    assert resp.status_code == 200
    body = resp.json()
    assert body["name"] == "Design Team"
    assert body["description"] == "Cross-functional design"


def test_duplicate_team_name_conflicts(client, db):
    admin = make_user(db, email="dupsuper@example.com", superadmin=True)
    client.post("/api/teams", json={"name": "Duplicate Team"}, headers=auth_headers(admin))
    resp = client.post("/api/teams", json={"name": "Duplicate Team"}, headers=auth_headers(admin))
    assert resp.status_code == 409


def test_any_authenticated_user_can_list_teams(client, db):
    admin = make_user(db, email="listsuper@example.com", superadmin=True)
    client.post("/api/teams", json={"name": "Listable Team"}, headers=auth_headers(admin))
    regular_user = make_user(db, email="listuser@example.com")

    resp = client.get("/api/teams", headers=auth_headers(regular_user))
    assert resp.status_code == 200
    assert any(t["name"] == "Listable Team" for t in resp.json())


def test_add_and_remove_team_member_requires_superadmin(client, db):
    admin = make_user(db, email="membersuper@example.com", superadmin=True)
    regular_user = make_user(db, email="memberregular@example.com")
    member_target = make_user(db, email="member-target@example.com")

    team_id = client.post("/api/teams", json={"name": "Member Test Team"}, headers=auth_headers(admin)).json()["id"]

    resp = client.post(f"/api/teams/{team_id}/members", json={"user_id": str(member_target.id)}, headers=auth_headers(regular_user))
    assert resp.status_code == 403

    resp = client.post(f"/api/teams/{team_id}/members", json={"user_id": str(member_target.id)}, headers=auth_headers(admin))
    assert resp.status_code == 200
    assert resp.json()["email"] == "member-target@example.com"

    resp = client.delete(f"/api/teams/{team_id}/members/{member_target.id}", headers=auth_headers(regular_user))
    assert resp.status_code == 403

    resp = client.delete(f"/api/teams/{team_id}/members/{member_target.id}", headers=auth_headers(admin))
    assert resp.status_code == 204


def test_add_member_is_idempotent(client, db):
    admin = make_user(db, email="idempotentsuper@example.com", superadmin=True)
    member_target = make_user(db, email="idempotent-target@example.com")
    team_id = client.post("/api/teams", json={"name": "Idempotent Team"}, headers=auth_headers(admin)).json()["id"]

    client.post(f"/api/teams/{team_id}/members", json={"user_id": str(member_target.id)}, headers=auth_headers(admin))
    client.post(f"/api/teams/{team_id}/members", json={"user_id": str(member_target.id)}, headers=auth_headers(admin))

    count = db.query(TeamMembership).filter_by(team_id=team_id, user_id=member_target.id).count()
    assert count == 1


def test_delete_team_cascades_memberships(client, db):
    admin = make_user(db, email="cascadesuper@example.com", superadmin=True)
    member = make_user(db, email="cascade-member@example.com")
    team = Team(name="Cascade Team")
    db.add(team)
    db.flush()
    db.add(TeamMembership(team_id=team.id, user_id=member.id))
    db.commit()
    team_id = team.id

    resp = client.delete(f"/api/teams/{team_id}", headers=auth_headers(admin))
    assert resp.status_code == 204
    assert db.query(TeamMembership).filter_by(team_id=team_id).count() == 0
