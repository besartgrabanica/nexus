import io
import json

from app.models import Department, Grant, GrantRole

from tests.conftest import auth_headers, make_user


def _create_document(client, headers, department_id):
    metadata = {"title": "Checkout Doc", "doc_type": "policy", "department_id": str(department_id)}
    files = {"file": ("test.txt", io.BytesIO(b"v1"), "text/plain")}
    return client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=headers)


def _upload_new_version(client, headers, doc_id, expected_version_number=1):
    meta = {"expected_version_number": expected_version_number}
    files = {"file": ("v2.txt", io.BytesIO(b"v2"), "text/plain")}
    return client.put(f"/api/documents/{doc_id}", data={"metadata": json.dumps(meta)}, files=files, headers=headers)


def test_checkout_then_checkin_happy_path(client, db):
    user = make_user(db, email="checkoutuser@example.com")
    department = Department(name="CheckoutDept1")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    created = _create_document(client, headers, department.id)
    doc_id = created.json()["id"]

    checkout = client.post(f"/api/documents/{doc_id}/checkout", headers=headers)
    assert checkout.status_code == 200
    assert checkout.json()["checked_out"] is True
    assert checkout.json()["is_mine"] is True

    checkin = client.post(f"/api/documents/{doc_id}/checkin", headers=headers)
    assert checkin.status_code == 200
    assert checkin.json()["checked_out"] is False


def test_upload_returns_423_when_checked_out_by_other_user(client, db):
    owner = make_user(db, email="checkoutowner@example.com")
    other = make_user(db, email="checkoutother@example.com")
    department = Department(name="CheckoutDept2")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=owner.id, role=GrantRole.editor, department_id=department.id))
    db.add(Grant(user_id=other.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(owner), department.id)
    doc_id = created.json()["id"]
    client.post(f"/api/documents/{doc_id}/checkout", headers=auth_headers(owner))

    resp = _upload_new_version(client, auth_headers(other), doc_id)
    assert resp.status_code == 423


def test_self_checkout_still_allows_own_upload(client, db):
    user = make_user(db, email="checkoutself@example.com")
    department = Department(name="CheckoutDept3")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    created = _create_document(client, headers, department.id)
    doc_id = created.json()["id"]
    client.post(f"/api/documents/{doc_id}/checkout", headers=headers)

    resp = _upload_new_version(client, headers, doc_id)
    assert resp.status_code == 200


def test_second_checkout_by_different_user_returns_409(client, db):
    owner = make_user(db, email="checkout409owner@example.com")
    other = make_user(db, email="checkout409other@example.com")
    department = Department(name="CheckoutDept4")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=owner.id, role=GrantRole.editor, department_id=department.id))
    db.add(Grant(user_id=other.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(owner), department.id)
    doc_id = created.json()["id"]
    client.post(f"/api/documents/{doc_id}/checkout", headers=auth_headers(owner))

    resp = client.post(f"/api/documents/{doc_id}/checkout", headers=auth_headers(other))
    assert resp.status_code == 409


def test_admin_can_force_checkin_someone_elses_checkout(client, db):
    owner = make_user(db, email="checkoutforceowner@example.com")
    admin = make_user(db, email="checkoutforceadmin@example.com")
    department = Department(name="CheckoutDept5")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=owner.id, role=GrantRole.editor, department_id=department.id))
    db.add(Grant(user_id=admin.id, role=GrantRole.manager, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(owner), department.id)
    doc_id = created.json()["id"]
    client.post(f"/api/documents/{doc_id}/checkout", headers=auth_headers(owner))

    resp = client.post(f"/api/documents/{doc_id}/checkin", headers=auth_headers(admin))
    assert resp.status_code == 200
    assert resp.json()["checked_out"] is False


def test_non_owner_non_admin_cannot_checkin(client, db):
    owner = make_user(db, email="checkoutnonowner@example.com")
    other = make_user(db, email="checkoutnonadmin@example.com")
    department = Department(name="CheckoutDept6")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=owner.id, role=GrantRole.editor, department_id=department.id))
    db.add(Grant(user_id=other.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(owner), department.id)
    doc_id = created.json()["id"]
    client.post(f"/api/documents/{doc_id}/checkout", headers=auth_headers(owner))

    resp = client.post(f"/api/documents/{doc_id}/checkin", headers=auth_headers(other))
    assert resp.status_code == 403


def test_service_key_bypasses_checkout_lock(client, db):
    from app.core.auth_deps import hash_api_key
    from app.models import ApiKey

    owner = make_user(db, email="checkoutsvcowner@example.com")
    department = Department(name="CheckoutDept7")
    api_key = ApiKey(name="scheduler-app", hashed_key=hash_api_key("checkout-raw-key"), key_prefix="checkout-ra")
    db.add_all([department, api_key])
    db.flush()
    db.add(Grant(user_id=owner.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(owner), department.id)
    doc_id = created.json()["id"]
    client.post(f"/api/documents/{doc_id}/checkout", headers=auth_headers(owner))

    meta = {"expected_version_number": 1, "acting_user": "svc@example.com"}
    files = {"file": ("v2.txt", io.BytesIO(b"v2"), "text/plain")}
    resp = client.put(
        f"/api/documents/{doc_id}",
        data={"metadata": json.dumps(meta)},
        files=files,
        headers={"Authorization": "Bearer checkout-raw-key"},
    )
    assert resp.status_code == 200
