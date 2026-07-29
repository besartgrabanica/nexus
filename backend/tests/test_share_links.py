import io
import json
from datetime import datetime, timedelta, timezone

from app.core.share_auth import hash_share_token
from app.core.security import hash_password
from app.models import AuditEvent, Department, Grant, GrantRole, ShareLink

from tests.conftest import auth_headers, make_user


def _create_document(client, headers, department_id, content=b"shareable content"):
    metadata = {"title": "Share Doc", "doc_type": "policy", "department_id": str(department_id)}
    files = {"file": ("test.txt", io.BytesIO(content), "text/plain")}
    return client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=headers)


def test_create_share_link_returns_raw_token_only_once(client, db):
    user = make_user(db, email="sharecreator@example.com")
    department = Department(name="ShareDept1")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    created = _create_document(client, headers, department.id)
    doc_id = created.json()["id"]

    resp = client.post(f"/api/documents/{doc_id}/share-links", json={}, headers=headers)
    assert resp.status_code == 200
    assert "token" in resp.json()

    listing = client.get(f"/api/documents/{doc_id}/share-links", headers=headers).json()
    assert len(listing) == 1
    assert "token" not in listing[0]

    link = db.query(ShareLink).filter(ShareLink.document_id == doc_id).first()
    assert link.token_hash == hash_share_token(resp.json()["token"])
    assert link.token_hash != resp.json()["token"]


def test_share_link_creation_requires_editor(client, db):
    viewer = make_user(db, email="shareviewer@example.com")
    department = Department(name="ShareDept2")
    db.add(department)
    db.flush()
    admin = make_user(db, email="shareadmin2@example.com")
    db.add(Grant(user_id=admin.id, role=GrantRole.editor, department_id=department.id))
    db.add(Grant(user_id=viewer.id, role=GrantRole.viewer, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(admin), department.id)
    doc_id = created.json()["id"]

    resp = client.post(f"/api/documents/{doc_id}/share-links", json={}, headers=auth_headers(viewer))
    assert resp.status_code == 403


def test_public_share_meta_and_content_work_unauthenticated(client, db):
    user = make_user(db, email="sharepublic@example.com")
    department = Department(name="ShareDept3")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    created = _create_document(client, headers, department.id, content=b"public content check")
    doc_id = created.json()["id"]
    token = client.post(f"/api/documents/{doc_id}/share-links", json={}, headers=headers).json()["token"]

    meta = client.get(f"/api/share/{token}")
    assert meta.status_code == 200
    assert meta.json()["title"] == "Share Doc"
    assert meta.json()["requires_password"] is False

    content = client.get(f"/api/share/{token}/content")
    assert content.status_code == 200
    assert content.content == b"public content check"


def test_share_link_view_count_increments_and_audit_logged(client, db):
    user = make_user(db, email="shareviewcount@example.com")
    department = Department(name="ShareDept4")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    created = _create_document(client, headers, department.id)
    doc_id = created.json()["id"]
    token = client.post(f"/api/documents/{doc_id}/share-links", json={}, headers=headers).json()["token"]

    client.get(f"/api/share/{token}/content")
    client.get(f"/api/share/{token}/content")

    link = db.query(ShareLink).filter(ShareLink.document_id == doc_id).first()
    assert link.view_count == 2

    events = db.query(AuditEvent).filter(AuditEvent.document_id == doc_id, AuditEvent.event_type == "shared_link_accessed").all()
    assert len(events) == 2
    assert all(e.actor_kind == "share_link" for e in events)
    assert all(e.share_link_id == link.id for e in events)


def test_expired_share_link_returns_404(client, db):
    user = make_user(db, email="shareexpired@example.com")
    department = Department(name="ShareDept5")
    db.add(department)
    db.commit()

    # Build the document + link directly (bypassing HTTP) to control expiry precisely.
    from app.models import Document, DocumentVersion

    document = Document(title="Expired Doc", doc_type="policy", department_id=department.id)
    db.add(document)
    db.flush()
    version = DocumentVersion(
        document_id=document.id, version_number=1, file_path="/dev/null", mime_type="text/plain", checksum="x" * 64,
        size_bytes=0, created_by="seed@example.com",
    )
    db.add(version)
    db.flush()
    document.current_version_id = version.id
    link = ShareLink(
        document_id=document.id, created_by=user.id, token_hash=hash_share_token("expired-raw-token"),
        version_id=version.id, expires_at=datetime.now(timezone.utc) - timedelta(days=1),
    )
    db.add(link)
    db.commit()

    resp = client.get("/api/share/expired-raw-token")
    assert resp.status_code == 404


def test_revoked_share_link_returns_404(client, db):
    user = make_user(db, email="sharerevoked@example.com")
    department = Department(name="ShareDept6")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    created = _create_document(client, headers, department.id)
    doc_id = created.json()["id"]
    created_link = client.post(f"/api/documents/{doc_id}/share-links", json={}, headers=headers).json()
    token = created_link["token"]
    link_id = created_link["id"]

    revoke = client.delete(f"/api/documents/{doc_id}/share-links/{link_id}", headers=headers)
    assert revoke.status_code == 204

    resp = client.get(f"/api/share/{token}")
    assert resp.status_code == 404


def test_max_views_exceeded_returns_404(client, db):
    user = make_user(db, email="sharemaxviews@example.com")
    department = Department(name="ShareDept7")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    created = _create_document(client, headers, department.id)
    doc_id = created.json()["id"]
    token = client.post(f"/api/documents/{doc_id}/share-links", json={"max_views": 1}, headers=headers).json()["token"]

    first = client.get(f"/api/share/{token}/content")
    assert first.status_code == 200
    second = client.get(f"/api/share/{token}/content")
    assert second.status_code == 404


def test_soft_deleted_document_invalidates_share_link(client, db):
    user = make_user(db, email="sharedeleted@example.com")
    department = Department(name="ShareDept8")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    created = _create_document(client, headers, department.id)
    doc_id = created.json()["id"]
    token = client.post(f"/api/documents/{doc_id}/share-links", json={}, headers=headers).json()["token"]

    client.delete(f"/api/documents/{doc_id}", headers=headers)

    resp = client.get(f"/api/share/{token}")
    assert resp.status_code == 404


def test_password_protected_link_requires_correct_password(client, db):
    user = make_user(db, email="sharepassword@example.com")
    department = Department(name="ShareDept9")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    created = _create_document(client, headers, department.id, content=b"secret content")
    doc_id = created.json()["id"]
    token = client.post(f"/api/documents/{doc_id}/share-links", json={"password": "correct-horse"}, headers=headers).json()["token"]

    meta = client.get(f"/api/share/{token}")
    assert meta.json()["requires_password"] is True

    wrong = client.get(f"/api/share/{token}/content", params={"password": "wrong"})
    assert wrong.status_code == 401

    verify_wrong = client.post(f"/api/share/{token}/verify-password", json={"password": "wrong"})
    assert verify_wrong.json()["valid"] is False

    verify_right = client.post(f"/api/share/{token}/verify-password", json={"password": "correct-horse"})
    assert verify_right.json()["valid"] is True

    right = client.get(f"/api/share/{token}/content", params={"password": "correct-horse"})
    assert right.status_code == 200
    assert right.content == b"secret content"


def test_expires_in_days_capped_by_platform_setting(client, db):
    from app.models import PlatformSetting

    db.add(PlatformSetting(key="share_link_max_expiry_days", value_json=10))
    db.commit()

    user = make_user(db, email="sharecapped@example.com")
    department = Department(name="ShareDept10")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    created = _create_document(client, headers, department.id)
    doc_id = created.json()["id"]

    resp = client.post(f"/api/documents/{doc_id}/share-links", json={"expires_in_days": 365}, headers=headers)
    assert resp.status_code == 400
