import io
import json

from app.core.auth_deps import hash_api_key
from app.models import ApiKey, AuditEvent, Department, Grant, GrantRole

from tests.conftest import auth_headers, make_user


def _create_document(client, headers, department_id, title="Doc"):
    metadata = {"title": title, "doc_type": "policy", "department_id": str(department_id)}
    files = {"file": ("test.txt", io.BytesIO(b"content"), "text/plain")}
    return client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=headers)


def test_view_and_download_are_audit_logged(client, db):
    user = make_user(db, email="auditviewer@example.com")
    department = Department(name="AuditDept1")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    created = _create_document(client, headers, department.id)
    doc_id = created.json()["id"]
    version_id = created.json()["current_version_id"]

    client.get(f"/api/documents/{doc_id}", headers=headers)
    client.get(f"/api/documents/{doc_id}/versions/{version_id}/download", headers=headers)

    events = db.query(AuditEvent).filter(AuditEvent.document_id == doc_id).all()
    event_types = [e.event_type for e in events]
    assert "version_uploaded" in event_types  # from creation itself
    assert "viewed" in event_types
    assert "downloaded" in event_types
    for e in events:
        assert e.actor_kind == "user"
        assert e.actor_user_id == user.id


def test_audit_read_requires_editor_not_just_viewer(client, db):
    editor = make_user(db, email="auditeditor@example.com")
    viewer = make_user(db, email="auditviewer2@example.com")
    department = Department(name="AuditDept2")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=editor.id, role=GrantRole.editor, department_id=department.id))
    db.add(Grant(user_id=viewer.id, role=GrantRole.viewer, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(editor), department.id)
    doc_id = created.json()["id"]

    ok = client.get(f"/api/documents/{doc_id}/audit", headers=auth_headers(editor))
    assert ok.status_code == 200

    forbidden = client.get(f"/api/documents/{doc_id}/audit", headers=auth_headers(viewer))
    assert forbidden.status_code == 403


def test_service_key_actor_captured_as_label(client, db):
    api_key = ApiKey(name="scheduler-app", hashed_key=hash_api_key("audit-raw-key"), key_prefix="audit-raw-k")
    department = Department(name="AuditDept3")
    db.add_all([api_key, department])
    db.commit()

    headers = {"Authorization": "Bearer audit-raw-key"}
    metadata = {
        "title": "Service Doc",
        "doc_type": "policy",
        "department_id": str(department.id),
        "acting_user": "svc-actor@example.com",
    }
    files = {"file": ("f.txt", io.BytesIO(b"x"), "text/plain")}
    resp = client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=headers)
    doc_id = resp.json()["id"]

    events = db.query(AuditEvent).filter(AuditEvent.document_id == doc_id).all()
    assert len(events) == 1
    assert events[0].actor_kind == "service_key"
    assert events[0].actor_label == "scheduler-app"
    assert events[0].actor_user_id is None
