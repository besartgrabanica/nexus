import io
import json

from app.models import Department, DocumentShare, Grant, GrantRole, Team, TeamMembership

from tests.conftest import auth_headers, make_user


def _create_document(client, headers, department_id, title="Shared Doc"):
    metadata = {"title": title, "doc_type": "policy", "department_id": str(department_id)}
    files = {"file": ("test.txt", io.BytesIO(b"content"), "text/plain")}
    return client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=headers)


def test_owner_can_create_share_others_cannot(client, db):
    owner = make_user(db, email="share-owner@example.com")
    outsider = make_user(db, email="share-outsider@example.com")
    department = Department(name="ShareCreateDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=owner.id, role=GrantRole.manager, department_id=department.id))
    db.commit()
    doc_id = _create_document(client, auth_headers(owner), department.id).json()["id"]

    target = make_user(db, email="share-target@example.com")

    resp = client.post(
        f"/api/documents/{doc_id}/shares", json={"user_id": str(target.id), "role": "viewer"}, headers=auth_headers(outsider)
    )
    assert resp.status_code == 403

    resp = client.post(
        f"/api/documents/{doc_id}/shares", json={"user_id": str(target.id), "role": "viewer"}, headers=auth_headers(owner)
    )
    assert resp.status_code == 200
    assert resp.json()["user_id"] == str(target.id)


def test_share_grants_the_target_access(client, db):
    owner = make_user(db, email="share-grants-owner@example.com")
    target = make_user(db, email="share-grants-target@example.com")
    department = Department(name="ShareGrantsDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=owner.id, role=GrantRole.manager, department_id=department.id))
    db.commit()
    doc_id = _create_document(client, auth_headers(owner), department.id).json()["id"]

    # Before sharing, the target has no access at all.
    assert client.get(f"/api/documents/{doc_id}", headers=auth_headers(target)).status_code == 403

    client.post(f"/api/documents/{doc_id}/shares", json={"user_id": str(target.id), "role": "editor"}, headers=auth_headers(owner))

    assert client.get(f"/api/documents/{doc_id}", headers=auth_headers(target)).status_code == 200


def test_share_to_unknown_user_404s(client, db):
    owner = make_user(db, email="share-404-owner@example.com")
    department = Department(name="Share404Dept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=owner.id, role=GrantRole.manager, department_id=department.id))
    db.commit()
    doc_id = _create_document(client, auth_headers(owner), department.id).json()["id"]

    resp = client.post(
        f"/api/documents/{doc_id}/shares",
        json={"user_id": "00000000-0000-0000-0000-000000000000", "role": "viewer"},
        headers=auth_headers(owner),
    )
    assert resp.status_code == 404


def test_duplicate_share_conflicts(client, db):
    owner = make_user(db, email="share-dup-owner@example.com")
    target = make_user(db, email="share-dup-target@example.com")
    department = Department(name="ShareDupDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=owner.id, role=GrantRole.manager, department_id=department.id))
    db.commit()
    doc_id = _create_document(client, auth_headers(owner), department.id).json()["id"]

    client.post(f"/api/documents/{doc_id}/shares", json={"user_id": str(target.id), "role": "viewer"}, headers=auth_headers(owner))
    resp = client.post(
        f"/api/documents/{doc_id}/shares", json={"user_id": str(target.id), "role": "editor"}, headers=auth_headers(owner)
    )
    assert resp.status_code == 409


def test_list_shares_requires_only_viewer_access(client, db):
    owner = make_user(db, email="share-list-owner@example.com")
    viewer_via_share = make_user(db, email="share-list-viewer@example.com")
    department = Department(name="ShareListDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=owner.id, role=GrantRole.manager, department_id=department.id))
    db.commit()
    doc_id = _create_document(client, auth_headers(owner), department.id).json()["id"]

    client.post(
        f"/api/documents/{doc_id}/shares", json={"user_id": str(viewer_via_share.id), "role": "viewer"}, headers=auth_headers(owner)
    )

    # A viewer-only share recipient can still see the share list (not just admins).
    resp = client.get(f"/api/documents/{doc_id}/shares", headers=auth_headers(viewer_via_share))
    assert resp.status_code == 200
    assert len(resp.json()) == 1


def test_only_admin_can_revoke_share(client, db):
    owner = make_user(db, email="share-revoke-owner@example.com")
    viewer_via_share = make_user(db, email="share-revoke-viewer@example.com")
    department = Department(name="ShareRevokeDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=owner.id, role=GrantRole.manager, department_id=department.id))
    db.commit()
    doc_id = _create_document(client, auth_headers(owner), department.id).json()["id"]

    share_id = client.post(
        f"/api/documents/{doc_id}/shares", json={"user_id": str(viewer_via_share.id), "role": "viewer"}, headers=auth_headers(owner)
    ).json()["id"]

    # The viewer-level share recipient cannot revoke shares (needs admin).
    resp = client.delete(f"/api/documents/{doc_id}/shares/{share_id}", headers=auth_headers(viewer_via_share))
    assert resp.status_code == 403

    resp = client.delete(f"/api/documents/{doc_id}/shares/{share_id}", headers=auth_headers(owner))
    assert resp.status_code == 204


def test_share_to_user_a_does_not_leak_to_user_b(client, db):
    owner = make_user(db, email="share-leak-owner@example.com")
    user_a = make_user(db, email="share-leak-a@example.com")
    user_b = make_user(db, email="share-leak-b@example.com")
    department = Department(name="ShareLeakDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=owner.id, role=GrantRole.manager, department_id=department.id))
    db.commit()
    doc_id = _create_document(client, auth_headers(owner), department.id).json()["id"]

    client.post(f"/api/documents/{doc_id}/shares", json={"user_id": str(user_a.id), "role": "viewer"}, headers=auth_headers(owner))

    assert client.get(f"/api/documents/{doc_id}", headers=auth_headers(user_a)).status_code == 200
    assert client.get(f"/api/documents/{doc_id}", headers=auth_headers(user_b)).status_code == 403


def test_team_share_reaches_members_not_non_members(client, db):
    owner = make_user(db, email="share-team-owner@example.com")
    member = make_user(db, email="share-team-member@example.com")
    non_member = make_user(db, email="share-team-nonmember@example.com")
    department = Department(name="ShareTeamDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=owner.id, role=GrantRole.manager, department_id=department.id))
    team = Team(name="Share Test Team")
    db.add(team)
    db.flush()
    db.add(TeamMembership(team_id=team.id, user_id=member.id))
    db.commit()
    doc_id = _create_document(client, auth_headers(owner), department.id).json()["id"]

    client.post(f"/api/documents/{doc_id}/shares", json={"team_id": str(team.id), "role": "viewer"}, headers=auth_headers(owner))

    assert client.get(f"/api/documents/{doc_id}", headers=auth_headers(member)).status_code == 200
    assert client.get(f"/api/documents/{doc_id}", headers=auth_headers(non_member)).status_code == 403
