"""The role model: what tool-wide roles (Member / Auditor / Administrator)
can and cannot do, and that changes to access are logged."""
import io
import json

from app.models import AccessEvent, Department, Grant, GrantRole

from tests.conftest import auth_headers, make_user


def _department(db, name):
    department = Department(name=name)
    db.add(department)
    db.flush()
    return department


def _member(db, department, role, email):
    user = make_user(db, email=email)
    db.add(Grant(user_id=user.id, role=role, department_id=department.id))
    db.commit()
    return user


def _upload(client, headers, department, title="Payroll 2026"):
    metadata = {"title": title, "doc_type": "policy", "department_id": str(department.id)}
    files = {"file": ("payroll.txt", io.BytesIO(b"salaries"), "text/plain")}
    return client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=headers)


def _hr_with_document(client, db, tag):
    department = _department(db, f"HR {tag}")
    manager = _member(db, department, GrantRole.manager, f"hr-manager-{tag}@example.com")
    document = _upload(client, auth_headers(manager), department).json()
    return department, manager, document


# --- Administrator: manages the tool, does not read what is in it -----------


def test_administrator_cannot_see_or_touch_content(client, db):
    department, _, document = _hr_with_document(client, db, "a")
    administrator = make_user(db, email="it-admin-a@example.com", superadmin=True)
    db.commit()
    headers = auth_headers(administrator)
    doc_url = f"/api/documents/{document['id']}"
    version_url = f"{doc_url}/versions/{document['current_version_id']}"

    assert client.get(doc_url, headers=headers).status_code == 403
    assert client.get(f"{version_url}/download", headers=headers).status_code == 403
    assert client.get(f"{version_url}/content", headers=headers).status_code == 403
    assert client.get(f"{version_url}/text", headers=headers).status_code == 403
    assert client.get(f"{doc_url}/audit", headers=headers).status_code == 403
    assert client.patch(doc_url, json={"title": "x"}, headers=headers).status_code == 403
    assert client.delete(doc_url, headers=headers).status_code == 403
    assert _upload(client, headers, department).status_code == 403

    assert client.get("/api/documents", headers=headers).json() == []
    assert client.get("/api/documents/search", params={"q": "Payroll"}, headers=headers).json() == []
    assert client.get("/api/documents/recycle-bin", headers=headers).json() == []
    assert client.get("/api/wiki/spaces", headers=headers).json() == []
    assert client.post(
        "/api/wiki/pages", json={"title": "x", "department_id": str(department.id)}, headers=headers
    ).status_code == 403


def test_administrator_manages_units_people_and_access(client, db):
    department, _, _ = _hr_with_document(client, db, "b")
    administrator = make_user(db, email="it-admin-b@example.com", superadmin=True)
    newcomer = make_user(db, email="newcomer-b@example.com")
    db.commit()
    headers = auth_headers(administrator)

    assert client.post("/api/departments", json={"name": "Finance b"}, headers=headers).status_code == 200
    assert client.post("/api/teams", json={"name": "Works council b"}, headers=headers).status_code == 200
    assert len(client.get("/api/users", headers=headers).json()) >= 3

    grant = client.post(
        "/api/grants", json={"user_id": str(newcomer.id), "role": "reader", "department_id": str(department.id)}, headers=headers
    )
    assert grant.status_code == 200
    listed = client.get("/api/grants", params={"department_id": str(department.id)}, headers=headers)
    assert str(newcomer.id) in {g["user_id"] for g in listed.json()}
    assert client.delete(f"/api/grants/{grant.json()['id']}", headers=headers).status_code == 204

    division = client.post("/api/divisions", json={"name": "Payroll b", "department_id": str(department.id)}, headers=headers)
    assert division.status_code == 200


def test_administrator_granting_themselves_access_works_but_is_logged(client, db):
    department, _, document = _hr_with_document(client, db, "c")
    administrator = make_user(db, email="it-admin-c@example.com", superadmin=True)
    db.commit()
    headers = auth_headers(administrator)

    assert client.get(f"/api/documents/{document['id']}", headers=headers).status_code == 403
    resp = client.post(
        "/api/grants", json={"user_id": str(administrator.id), "role": "reader", "department_id": str(department.id)}, headers=headers
    )
    assert resp.status_code == 200
    assert client.get(f"/api/documents/{document['id']}", headers=headers).status_code == 200

    event = db.query(AccessEvent).filter(AccessEvent.event_type == "grant_created").one()
    assert event.actor_label == "it-admin-c@example.com"
    assert event.details["self_granted"] is True
    assert "it-admin-c@example.com was made reader of department \"HR c\"" == event.summary


def test_unit_manager_still_manages_access_to_their_own_unit_only(client, db):
    department, manager, _ = _hr_with_document(client, db, "d")
    other = _department(db, "Legal d")
    colleague = make_user(db, email="colleague-d@example.com")
    db.commit()
    headers = auth_headers(manager)

    ok = client.post(
        "/api/grants", json={"user_id": str(colleague.id), "role": "author", "department_id": str(department.id)}, headers=headers
    )
    assert ok.status_code == 200
    denied = client.post(
        "/api/grants", json={"user_id": str(colleague.id), "role": "author", "department_id": str(other.id)}, headers=headers
    )
    assert denied.status_code == 403
    assert client.post("/api/departments", json={"name": "Shadow d"}, headers=headers).status_code == 403
    assert client.get("/api/access-log", headers=headers).status_code == 403


# --- Auditor: reads everything, changes nothing -----------------------------


def test_auditor_reads_everything(client, db):
    department, _, document = _hr_with_document(client, db, "e")
    auditor = make_user(db, email="auditor-e@example.com", auditor=True)
    db.commit()
    headers = auth_headers(auditor)
    doc_url = f"/api/documents/{document['id']}"
    version_url = f"{doc_url}/versions/{document['current_version_id']}"

    assert client.get(doc_url, headers=headers).status_code == 200
    assert client.get(f"{version_url}/download", headers=headers).content == b"salaries"
    assert document["id"] in {d["id"] for d in client.get("/api/documents", headers=headers).json()}
    assert client.get(f"{doc_url}/audit", headers=headers).status_code == 200
    assert client.get("/api/access-log", headers=headers).status_code == 200
    assert client.get("/api/grants", headers=headers).status_code == 200
    assert client.get("/api/users", headers=headers).status_code == 200
    spaces = client.get("/api/wiki/spaces", headers=headers).json()
    assert [s["can_edit"] for s in spaces if s["id"] == str(department.id)] == [False]


def test_auditor_changes_nothing(client, db):
    department, manager, document = _hr_with_document(client, db, "f")
    auditor = make_user(db, email="auditor-f@example.com", auditor=True)
    db.commit()
    headers = auth_headers(auditor)
    doc_url = f"/api/documents/{document['id']}"

    assert _upload(client, headers, department).status_code == 403
    assert client.patch(doc_url, json={"title": "x"}, headers=headers).status_code == 403
    assert client.delete(doc_url, headers=headers).status_code == 403
    assert client.post(
        f"{doc_url}/shares", json={"user_id": str(auditor.id), "role": "editor"}, headers=headers
    ).status_code == 403
    assert client.post(
        "/api/wiki/pages", json={"title": "x", "department_id": str(department.id)}, headers=headers
    ).status_code == 403
    assert client.post(
        "/api/grants", json={"user_id": str(auditor.id), "role": "manager", "department_id": str(department.id)}, headers=headers
    ).status_code == 403
    assert client.post("/api/departments", json={"name": "Audit f"}, headers=headers).status_code == 403
    assert client.patch(f"/api/users/{manager.id}", json={"is_active": False}, headers=headers).status_code == 403
    assert client.patch(
        f"/api/users/{auditor.id}/platform-role", json={"platform_role": "administrator"}, headers=headers
    ).status_code == 403


def test_auditor_can_place_a_legal_hold(client, db):
    _, manager, document = _hr_with_document(client, db, "g")
    auditor = make_user(db, email="auditor-g@example.com", auditor=True)
    db.commit()
    doc_url = f"/api/documents/{document['id']}"

    assert client.post(f"{doc_url}/legal-hold", json={"reason": "x"}, headers=auth_headers(manager)).status_code == 403
    assert client.post(f"{doc_url}/legal-hold", json={"reason": "x"}, headers=auth_headers(auditor)).status_code == 200
    assert client.delete(doc_url, headers=auth_headers(manager)).status_code == 403


# --- tool-wide roles themselves ---------------------------------------------


def test_only_administrators_change_tool_wide_roles_and_it_is_logged(client, db):
    administrator = make_user(db, email="it-admin-h@example.com", superadmin=True)
    member = make_user(db, email="member-h@example.com")
    db.commit()

    denied = client.patch(
        f"/api/users/{member.id}/platform-role", json={"platform_role": "auditor"}, headers=auth_headers(member)
    )
    assert denied.status_code == 403

    resp = client.patch(
        f"/api/users/{member.id}/platform-role", json={"platform_role": "auditor"}, headers=auth_headers(administrator)
    )
    assert resp.status_code == 200
    assert resp.json()["platform_role"] == "auditor"
    bad = client.patch(
        f"/api/users/{member.id}/platform-role", json={"platform_role": "superadmin"}, headers=auth_headers(administrator)
    )
    assert bad.status_code == 422

    log = client.get("/api/access-log", headers=auth_headers(administrator)).json()
    assert log[0]["event_type"] == "platform_role_changed"
    assert log[0]["summary"] == "member-h@example.com changed from member to auditor"
    assert log[0]["actor_label"] == "it-admin-h@example.com"


def test_the_last_administrator_cannot_be_removed(client, db):
    from app.models import User

    db.query(User).filter(User.platform_role == "administrator").update({"platform_role": "member"})
    only = make_user(db, email="only-admin-i@example.com", superadmin=True)
    db.commit()
    headers = auth_headers(only)

    assert client.patch(f"/api/users/{only.id}/platform-role", json={"platform_role": "member"}, headers=headers).status_code == 409
    assert client.patch(f"/api/users/{only.id}", json={"is_active": False}, headers=headers).status_code == 409

    second = make_user(db, email="second-admin-i@example.com")
    db.commit()
    assert client.patch(
        f"/api/users/{second.id}/platform-role", json={"platform_role": "administrator"}, headers=headers
    ).status_code == 200
    assert client.patch(f"/api/users/{only.id}/platform-role", json={"platform_role": "member"}, headers=headers).status_code == 200


def test_me_reports_platform_role(client, db):
    auditor = make_user(db, email="auditor-j@example.com", auditor=True)
    db.commit()
    me = client.get("/api/auth/me", headers=auth_headers(auditor)).json()
    assert me["platform_role"] == "auditor"
    assert "is_superadmin" not in me


# --- invitations and old role names -----------------------------------------


def test_invitation_to_a_tool_wide_role(client, db):
    administrator = make_user(db, email="it-admin-k@example.com", superadmin=True)
    department = _department(db, "Ops k")
    manager = _member(db, department, GrantRole.manager, "ops-manager-k@example.com")

    denied = client.post("/api/invitations", json={"email": "aud-k@example.com", "role": "auditor"}, headers=auth_headers(manager))
    assert denied.status_code == 403

    invited = client.post(
        "/api/invitations", json={"email": "aud-k@example.com", "role": "auditor"}, headers=auth_headers(administrator)
    )
    assert invited.status_code == 200
    from app.models import Invitation, User

    token = db.query(Invitation).filter(Invitation.email == "aud-k@example.com").one().token
    accepted = client.post(f"/api/invitations/{token}/accept", json={"full_name": "Aud K", "password": "a-long-password-1"})
    assert accepted.status_code == 200
    user = db.query(User).filter(User.email == "aud-k@example.com").one()
    assert user.platform_role == "auditor"
    assert db.query(Grant).filter(Grant.user_id == user.id).count() == 0


def test_role_names_from_before_the_rename_are_still_accepted(client, db):
    department = _department(db, "Ops l")
    manager = _member(db, department, GrantRole.manager, "ops-manager-l@example.com")
    colleague = make_user(db, email="colleague-l@example.com")
    db.commit()
    headers = auth_headers(manager)

    for old, new in (("viewer", "reader"), ("uploader", "author"), ("admin", "manager")):
        resp = client.post(
            "/api/grants", json={"user_id": str(colleague.id), "role": old, "department_id": str(department.id)}, headers=headers
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["role"] == new
        client.delete(f"/api/grants/{resp.json()['id']}", headers=headers)

    assert client.post(
        "/api/grants", json={"user_id": str(colleague.id), "role": "owner", "department_id": str(department.id)}, headers=headers
    ).status_code == 422
    invite = client.post(
        "/api/invitations", json={"email": "old-l@example.com", "role": "viewer", "department_id": str(department.id)}, headers=headers
    )
    assert invite.status_code == 200
    assert invite.json()["role"] == "reader"
