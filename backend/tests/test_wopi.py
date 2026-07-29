import io
import json
import uuid
from datetime import datetime, timedelta, timezone

from app.core.wopi_auth import hash_wopi_token
from app.models import Department, DocumentCheckout, Grant, GrantRole, WopiAccessToken

from tests.conftest import auth_headers, make_user


def _create_document(client, headers, department_id, content=b"office file bytes"):
    metadata = {"title": "Wopi Doc", "doc_type": "policy", "department_id": str(department_id)}
    files = {"file": ("doc.docx", io.BytesIO(content), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
    return client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=headers)


def _make_wopi_token(db, document_id, user_id, *, can_write=True, expires_in=timedelta(hours=1)):
    raw = f"raw-{uuid.uuid4()}"
    db.add(
        WopiAccessToken(
            token_hash=hash_wopi_token(raw),
            document_id=document_id,
            user_id=user_id,
            can_write=can_write,
            expires_at=datetime.now(timezone.utc) + expires_in,
        )
    )
    db.commit()
    return raw


def test_collabora_session_creation_requires_editor(client, db):
    editor = make_user(db, email="wopieditor@example.com")
    viewer = make_user(db, email="wopiviewer@example.com")
    department = Department(name="WopiDept1")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=editor.id, role=GrantRole.editor, department_id=department.id))
    db.add(Grant(user_id=viewer.id, role=GrantRole.viewer, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(editor), department.id)
    doc_id = created.json()["id"]

    ok = client.post(f"/api/documents/{doc_id}/collabora/session", headers=auth_headers(editor))
    assert ok.status_code == 200
    assert "access_token=" in ok.json()["iframe_src"]
    assert f"%2Fwopi%2Ffiles%2F{doc_id}" in ok.json()["iframe_src"]  # WOPISrc is URL-encoded within the iframe query string

    forbidden = client.post(f"/api/documents/{doc_id}/collabora/session", headers=auth_headers(viewer))
    assert forbidden.status_code == 403


def test_check_file_info_returns_expected_fields(client, db):
    user = make_user(db, email="wopicfi@example.com")
    department = Department(name="WopiDept2")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(user), department.id, content=b"hello docx")
    doc_id = created.json()["id"]
    token = _make_wopi_token(db, doc_id, user.id)

    resp = client.get(f"/wopi/files/{doc_id}", params={"access_token": token})
    assert resp.status_code == 200
    body = resp.json()
    assert body["Size"] == len(b"hello docx")
    assert body["UserCanWrite"] is True
    assert body["Version"] == "1"


def test_get_file_returns_raw_bytes(client, db):
    user = make_user(db, email="wopigetfile@example.com")
    department = Department(name="WopiDept3")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(user), department.id, content=b"exact bytes check")
    doc_id = created.json()["id"]
    token = _make_wopi_token(db, doc_id, user.id)

    resp = client.get(f"/wopi/files/{doc_id}/contents", params={"access_token": token})
    assert resp.status_code == 200
    assert resp.content == b"exact bytes check"


def test_wopi_401_on_invalid_token(client, db):
    user = make_user(db, email="wopibadtoken@example.com")
    department = Department(name="WopiDept4")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(user), department.id)
    doc_id = created.json()["id"]

    resp = client.get(f"/wopi/files/{doc_id}", params={"access_token": "not-a-real-token"})
    assert resp.status_code == 401


def test_wopi_401_on_expired_token(client, db):
    user = make_user(db, email="wopiexpired@example.com")
    department = Department(name="WopiDept5")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(user), department.id)
    doc_id = created.json()["id"]
    token = _make_wopi_token(db, doc_id, user.id, expires_in=timedelta(hours=-1))

    resp = client.get(f"/wopi/files/{doc_id}", params={"access_token": token})
    assert resp.status_code == 401


def test_wopi_401_when_token_used_against_wrong_document(client, db):
    user = make_user(db, email="wopiwrongdoc@example.com")
    department = Department(name="WopiDept6")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    doc_a = _create_document(client, auth_headers(user), department.id).json()["id"]
    doc_b = _create_document(client, auth_headers(user), department.id).json()["id"]
    token_for_a = _make_wopi_token(db, doc_a, user.id)

    # A token minted for doc_a must be rejected when replayed against doc_b's WOPI URL.
    resp = client.get(f"/wopi/files/{doc_b}", params={"access_token": token_for_a})
    assert resp.status_code == 401


def test_wopi_lock_then_putfile_then_unlock(client, db):
    user = make_user(db, email="wopilockflow@example.com")
    department = Department(name="WopiDept7")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(user), department.id, content=b"v1 bytes")
    doc_id = created.json()["id"]
    token = _make_wopi_token(db, doc_id, user.id)

    lock_resp = client.post(f"/wopi/files/{doc_id}", params={"access_token": token}, headers={"X-WOPI-Override": "LOCK", "X-WOPI-Lock": "session-lock-1"})
    assert lock_resp.status_code == 200

    put_resp = client.post(
        f"/wopi/files/{doc_id}/contents",
        params={"access_token": token},
        headers={"X-WOPI-Lock": "session-lock-1"},
        content=b"v2 bytes from collabora",
    )
    assert put_resp.status_code == 200

    versions = client.get(f"/api/documents/{doc_id}/versions", headers=auth_headers(user)).json()
    assert len(versions) == 2
    assert {v["version_number"] for v in versions} == {1, 2}

    unlock_resp = client.post(
        f"/wopi/files/{doc_id}", params={"access_token": token}, headers={"X-WOPI-Override": "UNLOCK", "X-WOPI-Lock": "session-lock-1"}
    )
    assert unlock_resp.status_code == 200

    checkout = db.query(DocumentCheckout).filter(DocumentCheckout.document_id == uuid.UUID(doc_id)).first()
    assert checkout.released_at is not None


def test_putfile_with_wrong_lock_returns_409(client, db):
    user = make_user(db, email="wopiwronglock@example.com")
    department = Department(name="WopiDept8")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(user), department.id)
    doc_id = created.json()["id"]
    token = _make_wopi_token(db, doc_id, user.id)

    client.post(f"/wopi/files/{doc_id}", params={"access_token": token}, headers={"X-WOPI-Override": "LOCK", "X-WOPI-Lock": "correct-lock"})

    resp = client.post(
        f"/wopi/files/{doc_id}/contents", params={"access_token": token}, headers={"X-WOPI-Lock": "wrong-lock"}, content=b"malicious write"
    )
    assert resp.status_code == 409


def test_putfile_without_any_lock_returns_409(client, db):
    user = make_user(db, email="wopinolock@example.com")
    department = Department(name="WopiDept9")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(user), department.id)
    doc_id = created.json()["id"]
    token = _make_wopi_token(db, doc_id, user.id)

    resp = client.post(f"/wopi/files/{doc_id}/contents", params={"access_token": token}, content=b"no lock at all")
    assert resp.status_code == 409


def test_readonly_token_cannot_putfile(client, db):
    user = make_user(db, email="wopireadonly@example.com")
    department = Department(name="WopiDept10")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(user), department.id)
    doc_id = created.json()["id"]
    token = _make_wopi_token(db, doc_id, user.id, can_write=False)

    client.post(f"/wopi/files/{doc_id}", params={"access_token": token}, headers={"X-WOPI-Override": "LOCK", "X-WOPI-Lock": "lock-1"})
    resp = client.post(f"/wopi/files/{doc_id}/contents", params={"access_token": token}, headers={"X-WOPI-Lock": "lock-1"}, content=b"x")
    assert resp.status_code == 403


def test_collabora_lock_blocks_concurrent_manual_upload(client, db):
    user = make_user(db, email="wopimanualconflict@example.com")
    department = Department(name="WopiDept11")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    created = _create_document(client, headers, department.id)
    doc_id = created.json()["id"]
    token = _make_wopi_token(db, doc_id, user.id)

    client.post(f"/wopi/files/{doc_id}", params={"access_token": token}, headers={"X-WOPI-Override": "LOCK", "X-WOPI-Lock": "collab-lock"})

    meta = {"expected_version_number": 1}
    files = {"file": ("v2.docx", io.BytesIO(b"manual edit"), "application/octet-stream")}
    resp = client.put(f"/api/documents/{doc_id}", data={"metadata": json.dumps(meta)}, files=files, headers=headers)
    assert resp.status_code == 423
