import io
import json

from app.models import Department, Grant, GrantRole

from tests.conftest import auth_headers, make_user


def _create_document(client, headers, department_id, content=b"preview me"):
    metadata = {"title": "Preview Doc", "doc_type": "policy", "department_id": str(department_id)}
    files = {"file": ("preview.txt", io.BytesIO(content), "text/plain")}
    return client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=headers)


def test_content_endpoint_returns_inline_disposition(client, db):
    user = make_user(db, email="previewer@example.com")
    department = Department(name="PreviewDept1")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.uploader, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(user), department.id, content=b"inline content check")
    doc_id = created.json()["id"]
    version_id = created.json()["current_version_id"]

    resp = client.get(f"/api/documents/{doc_id}/versions/{version_id}/content", headers=auth_headers(user))
    assert resp.status_code == 200
    assert resp.content == b"inline content check"
    assert "inline" in resp.headers["content-disposition"]


def test_content_endpoint_rbac_matches_download(client, db):
    owner = make_user(db, email="previewowner@example.com")
    outsider = make_user(db, email="previewoutsider@example.com")
    department = Department(name="PreviewDept2")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=owner.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(owner), department.id)
    doc_id = created.json()["id"]
    version_id = created.json()["current_version_id"]

    resp = client.get(f"/api/documents/{doc_id}/versions/{version_id}/content", headers=auth_headers(outsider))
    assert resp.status_code == 403


def test_content_endpoint_404_on_missing_version(client, db):
    user = make_user(db, email="previewer404@example.com")
    department = Department(name="PreviewDept3")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.uploader, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(user), department.id)
    doc_id = created.json()["id"]

    resp = client.get(
        f"/api/documents/{doc_id}/versions/00000000-0000-0000-0000-000000000000/content", headers=auth_headers(user)
    )
    assert resp.status_code == 404
