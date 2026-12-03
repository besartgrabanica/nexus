from datetime import datetime, timedelta, timezone

from app.core.auth_deps import hash_api_key
from app.models import ApiKey, Department, Grant, GrantRole, Invitation, PasswordResetToken

from tests.conftest import auth_headers, make_user


def test_login_success(client, db):
    user = make_user(db, email="login@example.com")
    db.commit()

    resp = client.post("/api/auth/token", data={"username": "login@example.com", "password": "password123"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["access_token"] and body["refresh_token"]


def test_login_with_username_instead_of_email(client, db):
    make_user(db, email="hasusername@example.com", username="hasusername")
    db.commit()

    resp = client.post("/api/auth/token", data={"username": "hasusername", "password": "password123"})
    assert resp.status_code == 200
    assert resp.json()["access_token"]


def test_login_still_works_with_email_when_username_is_set(client, db):
    make_user(db, email="bothset@example.com", username="bothset")
    db.commit()

    resp = client.post("/api/auth/token", data={"username": "bothset@example.com", "password": "password123"})
    assert resp.status_code == 200


def test_login_wrong_password(client, db):
    make_user(db, email="wrong@example.com")
    db.commit()

    resp = client.post("/api/auth/token", data={"username": "wrong@example.com", "password": "nope"})
    assert resp.status_code == 401


def test_login_inactive_user(client, db):
    make_user(db, email="inactive@example.com", active=False)
    db.commit()

    resp = client.post("/api/auth/token", data={"username": "inactive@example.com", "password": "password123"})
    assert resp.status_code == 401


def test_refresh_and_me(client, db):
    user = make_user(db, email="refresh@example.com")
    db.commit()

    login = client.post("/api/auth/token", data={"username": "refresh@example.com", "password": "password123"})
    refresh_token = login.json()["refresh_token"]

    refreshed = client.post("/api/auth/refresh", json={"refresh_token": refresh_token})
    assert refreshed.status_code == 200
    new_access = refreshed.json()["access_token"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {new_access}"})
    assert me.status_code == 200
    assert me.json()["email"] == "refresh@example.com"
    assert me.json()["grants"] == []


def test_forgot_password_always_200_even_for_unknown_email(client, db):
    resp = client.post("/api/auth/forgot-password", json={"email": "doesnotexist@example.com"})
    assert resp.status_code == 200


def test_password_reset_flow(client, db):
    user = make_user(db, email="reset@example.com")
    db.commit()

    resp = client.post("/api/auth/forgot-password", json={"email": "reset@example.com"})
    assert resp.status_code == 200

    token_row = db.query(PasswordResetToken).filter_by(user_id=user.id).first()
    assert token_row is not None

    reset = client.post("/api/auth/reset-password", json={"token": token_row.token, "new_password": "newpassword456"})
    assert reset.status_code == 200

    old_login = client.post("/api/auth/token", data={"username": "reset@example.com", "password": "password123"})
    assert old_login.status_code == 401
    new_login = client.post("/api/auth/token", data={"username": "reset@example.com", "password": "newpassword456"})
    assert new_login.status_code == 200


def test_password_reset_token_single_use(client, db):
    user = make_user(db, email="singleuse@example.com")
    token_row = PasswordResetToken(user_id=user.id)
    db.add(token_row)
    db.commit()

    first = client.post("/api/auth/reset-password", json={"token": token_row.token, "new_password": "abc12345"})
    assert first.status_code == 200
    second = client.post("/api/auth/reset-password", json={"token": token_row.token, "new_password": "xyz98765"})
    assert second.status_code == 410


def test_password_reset_token_expired(client, db):
    user = make_user(db, email="expired@example.com")
    token_row = PasswordResetToken(user_id=user.id, expires_at=datetime.now(timezone.utc) - timedelta(hours=1))
    db.add(token_row)
    db.commit()

    resp = client.post("/api/auth/reset-password", json={"token": token_row.token, "new_password": "abc12345"})
    assert resp.status_code == 410


def test_invite_and_accept_creates_user_and_grant(client, db):
    admin = make_user(db, email="admin@example.com", superadmin=True)
    department = Department(name="Engineering")
    db.add(department)
    db.commit()

    resp = client.post(
        "/api/invitations",
        json={"email": "newhire@example.com", "role": "editor", "department_id": str(department.id)},
        headers=auth_headers(admin),
    )
    assert resp.status_code == 200

    invitation = db.query(Invitation).filter_by(email="newhire@example.com").first()
    assert invitation is not None

    accept = client.post(
        f"/api/invitations/{invitation.token}/accept",
        json={"full_name": "New Hire", "password": "startpass123"},
    )
    assert accept.status_code == 200

    login = client.post("/api/auth/token", data={"username": "newhire@example.com", "password": "startpass123"})
    assert login.status_code == 200

    from app.models import User

    new_user = db.query(User).filter_by(email="newhire@example.com").first()
    grant = db.query(Grant).filter_by(user_id=new_user.id, department_id=department.id).first()
    assert grant is not None
    assert grant.role == GrantRole.editor


def test_invite_requires_admin_at_scope(client, db):
    nobody = make_user(db, email="nobody@example.com")
    department = Department(name="Sales")
    db.add(department)
    db.commit()

    resp = client.post(
        "/api/invitations",
        json={"email": "x@example.com", "role": "viewer", "department_id": str(department.id)},
        headers=auth_headers(nobody),
    )
    assert resp.status_code == 403


def test_invite_superadmin_requires_superadmin(client, db):
    regular_admin = make_user(db, email="regadmin@example.com")
    department = Department(name="Ops2")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=regular_admin.id, role=GrantRole.manager, department_id=department.id))
    db.commit()

    resp = client.post(
        "/api/invitations",
        json={"email": "wannabe@example.com", "role": "superadmin"},
        headers=auth_headers(regular_admin),
    )
    assert resp.status_code == 403


def test_service_key_auth_and_scope_restriction(client, db):
    api_key = ApiKey(name="test-app", hashed_key=hash_api_key("raw-test-key-123"), key_prefix="raw-test-k")
    db.add(api_key)
    db.commit()

    headers = {"Authorization": "Bearer raw-test-key-123"}

    docs_resp = client.get("/api/documents", headers=headers)
    assert docs_resp.status_code == 200

    departments_resp = client.get("/api/departments", headers=headers)
    assert departments_resp.status_code == 200  # read-only org listing is allowed for service keys

    create_dept_resp = client.post("/api/departments", json={"name": "ShouldFail"}, headers=headers)
    assert create_dept_resp.status_code == 401  # service key never satisfies get_current_user (JWT-only)


def test_revoked_service_key_rejected(client, db):
    api_key = ApiKey(name="revoked-app", hashed_key=hash_api_key("revoked-key-456"), key_prefix="revoked-ke", is_active=False)
    db.add(api_key)
    db.commit()

    resp = client.get("/api/documents", headers={"Authorization": "Bearer revoked-key-456"})
    assert resp.status_code == 401


def test_root_admin_key_required_for_api_keys_endpoint(client, db):
    superadmin = make_user(db, email="super@example.com", superadmin=True)
    db.commit()

    # A Superadmin JWT alone must NOT work here.
    resp = client.post("/admin/api-keys", json={"name": "some-app"}, headers=auth_headers(superadmin))
    assert resp.status_code == 401

    resp2 = client.post("/admin/api-keys", json={"name": "some-app"}, headers={"Authorization": "Bearer test-root-key"})
    assert resp2.status_code == 200
    assert resp2.json()["key"].startswith("nexus_")


def test_only_superadmin_can_deactivate_user(client, db):
    scoped_admin = make_user(db, email="scopedadmin@example.com")
    target = make_user(db, email="target@example.com")
    department = Department(name="Support")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=scoped_admin.id, role=GrantRole.manager, department_id=department.id))
    db.commit()

    resp = client.patch(f"/api/users/{target.id}", json={"is_active": False}, headers=auth_headers(scoped_admin))
    assert resp.status_code == 403
