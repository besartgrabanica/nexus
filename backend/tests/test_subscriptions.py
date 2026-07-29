import io
import json

from app.models import Department, Grant, GrantRole

from tests.conftest import auth_headers, make_user


def _create_document(client, headers, department_id):
    metadata = {"title": "Sub Doc", "doc_type": "policy", "department_id": str(department_id)}
    files = {"file": ("test.txt", io.BytesIO(b"content"), "text/plain")}
    return client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=headers)


def test_subscribe_and_unsubscribe(client, db):
    user = make_user(db, email="subuser@example.com")
    department = Department(name="SubDept1")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.uploader, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    created = _create_document(client, headers, department.id)
    doc_id = created.json()["id"]

    sub_resp = client.post("/api/subscriptions", json={"document_id": doc_id}, headers=headers)
    assert sub_resp.status_code == 200
    sub_id = sub_resp.json()["id"]

    mine = client.get("/api/subscriptions/mine", headers=headers).json()
    assert any(s["id"] == sub_id for s in mine)

    del_resp = client.delete(f"/api/subscriptions/{sub_id}", headers=headers)
    assert del_resp.status_code == 204

    mine_after = client.get("/api/subscriptions/mine", headers=headers).json()
    assert not any(s["id"] == sub_id for s in mine_after)


def test_duplicate_subscription_returns_409(client, db):
    user = make_user(db, email="subdupuser@example.com")
    department = Department(name="SubDept2")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.uploader, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    created = _create_document(client, headers, department.id)
    doc_id = created.json()["id"]

    client.post("/api/subscriptions", json={"document_id": doc_id}, headers=headers)
    resp = client.post("/api/subscriptions", json={"document_id": doc_id}, headers=headers)
    assert resp.status_code == 409


def test_event_notifies_subscriber_not_actor(client, db, caplog):
    subscriber = make_user(db, email="subscriber@example.com")
    actor = make_user(db, email="actorsub@example.com")
    department = Department(name="SubDept3")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=subscriber.id, role=GrantRole.viewer, department_id=department.id))
    db.add(Grant(user_id=actor.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(actor), department.id)
    doc_id = created.json()["id"]
    client.post("/api/subscriptions", json={"document_id": doc_id}, headers=auth_headers(subscriber))

    meta = {"expected_version_number": 1}
    files = {"file": ("v2.txt", io.BytesIO(b"v2"), "text/plain")}
    with caplog.at_level("INFO", logger="nexus.notifications"):
        resp = client.put(f"/api/documents/{doc_id}", data={"metadata": json.dumps(meta)}, files=files, headers=auth_headers(actor))
    assert resp.status_code == 200

    messages = [r.message for r in caplog.records]
    assert any(subscriber.email in m for m in messages)
    assert not any(actor.email in m and "To=" in m for m in messages)


def test_folder_subscription_is_recursive(client, db, caplog):
    user = make_user(db, email="subfolderuser@example.com")
    subscriber = make_user(db, email="subfoldersubscriber@example.com")
    department = Department(name="SubDept4")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.uploader, department_id=department.id))
    db.add(Grant(user_id=subscriber.id, role=GrantRole.viewer, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    folder = client.post("/api/folders", json={"name": "Watched", "department_id": str(department.id)}, headers=headers).json()
    sub_resp = client.post("/api/subscriptions", json={"folder_id": folder["id"]}, headers=auth_headers(subscriber))
    assert sub_resp.status_code == 200

    metadata = {"title": "In Watched Folder", "doc_type": "policy", "department_id": str(department.id), "folder_id": folder["id"]}
    files = {"file": ("f.txt", io.BytesIO(b"x"), "text/plain")}
    with caplog.at_level("INFO", logger="nexus.notifications"):
        resp = client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=headers)
    assert resp.status_code == 200

    messages = [r.message for r in caplog.records]
    assert any(subscriber.email in m for m in messages)
