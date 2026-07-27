import hashlib
import io
import json

from app.core.auth_deps import hash_api_key
from app.models import ApiKey, Department, Grant, GrantRole

from tests.conftest import auth_headers, make_user


def _create_document(client, headers, department_id, title="Policy A", doc_type="policy", content=b"hello world"):
    metadata = {"title": title, "doc_type": doc_type, "tags": ["a", "b"], "department_id": str(department_id)}
    files = {"file": ("test.txt", io.BytesIO(content), "text/plain")}
    return client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=headers)


def test_create_document_first_version(client, db):
    user = make_user(db, email="uploader@example.com")
    department = Department(name="UploadDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.uploader, department_id=department.id))
    db.commit()

    resp = _create_document(client, auth_headers(user), department.id, content=b"version one content")
    assert resp.status_code == 200
    body = resp.json()
    assert body["current_version_id"] is not None

    versions = client.get(f"/api/documents/{body['id']}/versions", headers=auth_headers(user))
    assert versions.status_code == 200
    assert len(versions.json()) == 1
    v1 = versions.json()[0]
    assert v1["version_number"] == 1
    assert v1["checksum"] == hashlib.sha256(b"version one content").hexdigest()
    assert v1["created_by"] == "uploader@example.com"


def test_uploader_cannot_create_document_without_grant(client, db):
    user = make_user(db, email="norights@example.com")
    department = Department(name="NoRightsDept")
    db.add(department)
    db.commit()

    resp = _create_document(client, auth_headers(user), department.id)
    assert resp.status_code == 403


def test_new_version_with_correct_expected_number_succeeds(client, db):
    user = make_user(db, email="editor1@example.com")
    department = Department(name="EditDept1")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(user), department.id, content=b"v1")
    doc_id = created.json()["id"]

    meta = {"expected_version_number": 1, "changelog_note": "second pass"}
    files = {"file": ("test2.txt", io.BytesIO(b"v2 content"), "text/plain")}
    resp = client.put(
        f"/api/documents/{doc_id}", data={"metadata": json.dumps(meta)}, files=files, headers=auth_headers(user)
    )
    assert resp.status_code == 200

    versions = client.get(f"/api/documents/{doc_id}/versions", headers=auth_headers(user)).json()
    assert len(versions) == 2
    assert {v["version_number"] for v in versions} == {1, 2}


def test_new_version_with_stale_expected_number_409(client, db):
    user = make_user(db, email="editor2@example.com")
    department = Department(name="EditDept2")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(user), department.id, content=b"v1")
    doc_id = created.json()["id"]

    meta = {"expected_version_number": 99}
    files = {"file": ("test2.txt", io.BytesIO(b"v2 content"), "text/plain")}
    resp = client.put(
        f"/api/documents/{doc_id}", data={"metadata": json.dumps(meta)}, files=files, headers=auth_headers(user)
    )
    assert resp.status_code == 409

    versions = client.get(f"/api/documents/{doc_id}/versions", headers=auth_headers(user)).json()
    assert len(versions) == 1  # no new row created on conflict


def test_uploader_role_cannot_edit_existing_document(client, db):
    user = make_user(db, email="uploaderonly@example.com")
    department = Department(name="UploaderOnlyDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.uploader, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(user), department.id)
    doc_id = created.json()["id"]

    meta = {"expected_version_number": 1}
    files = {"file": ("test2.txt", io.BytesIO(b"v2"), "text/plain")}
    resp = client.put(
        f"/api/documents/{doc_id}", data={"metadata": json.dumps(meta)}, files=files, headers=auth_headers(user)
    )
    assert resp.status_code == 403


def test_patch_metadata_only_no_new_version(client, db):
    user = make_user(db, email="patcher@example.com")
    department = Department(name="PatchDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(user), department.id)
    doc_id = created.json()["id"]

    resp = client.patch(f"/api/documents/{doc_id}", json={"title": "Renamed"}, headers=auth_headers(user))
    assert resp.status_code == 200
    assert resp.json()["title"] == "Renamed"

    versions = client.get(f"/api/documents/{doc_id}/versions", headers=auth_headers(user)).json()
    assert len(versions) == 1


def test_delete_sets_archived_and_deleted_at_file_stays_downloadable(client, db):
    user = make_user(db, email="deleter@example.com")
    department = Department(name="DeleteDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(user), department.id, content=b"delete me content")
    doc_id = created.json()["id"]
    version_id = created.json()["current_version_id"]

    delete_resp = client.delete(f"/api/documents/{doc_id}", headers=auth_headers(user))
    assert delete_resp.status_code == 204

    fetched = client.get(f"/api/documents/{doc_id}", headers=auth_headers(user))
    assert fetched.json()["status"] == "archived"
    assert fetched.json()["deleted_at"] is not None

    download = client.get(f"/api/documents/{doc_id}/versions/{version_id}/download", headers=auth_headers(user))
    assert download.status_code == 200
    assert download.content == b"delete me content"


def test_default_listing_excludes_archived_and_deleted(client, db):
    user = make_user(db, email="lister@example.com")
    department = Department(name="ListDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    kept = _create_document(client, auth_headers(user), department.id, title="Kept Doc")
    deleted = _create_document(client, auth_headers(user), department.id, title="Deleted Doc")
    client.delete(f"/api/documents/{deleted.json()['id']}", headers=auth_headers(user))

    listing = client.get("/api/documents", headers=auth_headers(user)).json()
    titles = {d["title"] for d in listing}
    assert "Kept Doc" in titles
    assert "Deleted Doc" not in titles

    # deleted_at is excluded from listings unconditionally (per spec: "always"),
    # even when explicitly filtering status=archived — a manually-archived doc
    # (status=archived, deleted_at NULL) would show up here, but a soft-deleted
    # one never does via the list endpoint. Direct GET by id still works
    # regardless, as covered by test_delete_sets_archived_and_deleted_at_file_stays_downloadable.
    archived_listing = client.get("/api/documents?status=archived", headers=auth_headers(user)).json()
    archived_titles = {d["title"] for d in archived_listing}
    assert "Deleted Doc" not in archived_titles

    still_fetchable = client.get(f"/api/documents/{deleted.json()['id']}", headers=auth_headers(user))
    assert still_fetchable.status_code == 200
    assert still_fetchable.json()["status"] == "archived"


def test_list_filters_by_doc_type_tag_and_q(client, db):
    user = make_user(db, email="filterer@example.com")
    department = Department(name="FilterDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    _create_document(client, auth_headers(user), department.id, title="Security Policy", doc_type="policy")
    _create_document(client, auth_headers(user), department.id, title="BPMN Diagram", doc_type="bpmn_diagram")

    by_type = client.get("/api/documents?doc_type=policy", headers=auth_headers(user)).json()
    assert {d["title"] for d in by_type} == {"Security Policy"}

    by_q = client.get("/api/documents?q=bpmn", headers=auth_headers(user)).json()
    assert {d["title"] for d in by_q} == {"BPMN Diagram"}

    by_tag = client.get("/api/documents?tag=a", headers=auth_headers(user)).json()
    assert len(by_tag) == 2  # both created with tags ["a", "b"]


def test_listing_is_rbac_filtered_for_humans(client, db):
    user = make_user(db, email="rbaclister@example.com")
    visible_dept = Department(name="VisibleDept")
    hidden_dept = Department(name="HiddenDept")
    db.add_all([visible_dept, hidden_dept])
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=visible_dept.id))

    admin = make_user(db, email="rbacadmin@example.com", superadmin=True)
    db.commit()

    _create_document(client, auth_headers(user), visible_dept.id, title="Visible Doc")
    _create_document(client, auth_headers(admin), hidden_dept.id, title="Hidden Doc")

    listing = client.get("/api/documents", headers=auth_headers(user)).json()
    titles = {d["title"] for d in listing}
    assert "Visible Doc" in titles
    assert "Hidden Doc" not in titles


def test_get_document_403_without_access(client, db):
    owner = make_user(db, email="docowner@example.com")
    outsider = make_user(db, email="outsider@example.com")
    department = Department(name="PrivateDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=owner.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(owner), department.id)
    doc_id = created.json()["id"]

    resp = client.get(f"/api/documents/{doc_id}", headers=auth_headers(outsider))
    assert resp.status_code == 403


def test_service_key_creates_document_with_acting_user_and_bypasses_rbac(client, db):
    api_key = ApiKey(name="scheduler-app", hashed_key=hash_api_key("scheduler-raw-key"), key_prefix="scheduler-r")
    department = Department(name="ServiceDept")
    db.add_all([api_key, department])
    db.commit()

    headers = {"Authorization": "Bearer scheduler-raw-key"}
    metadata = {
        "title": "Synced Doc",
        "doc_type": "standard_evidence",
        "department_id": str(department.id),
        "acting_user": "jane@ai_workforce_scheduler.internal",
    }
    files = {"file": ("synced.txt", io.BytesIO(b"synced content"), "text/plain")}
    resp = client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=headers)
    assert resp.status_code == 200

    versions = client.get(f"/api/documents/{resp.json()['id']}/versions", headers=headers).json()
    assert versions[0]["created_by"] == "jane@ai_workforce_scheduler.internal"


def test_service_key_document_create_requires_acting_user(client, db):
    api_key = ApiKey(name="strict-app", hashed_key=hash_api_key("strict-raw-key"), key_prefix="strict-raw")
    department = Department(name="StrictDept")
    db.add_all([api_key, department])
    db.commit()

    headers = {"Authorization": "Bearer strict-raw-key"}
    metadata = {"title": "No Actor Doc", "doc_type": "policy", "department_id": str(department.id)}
    files = {"file": ("f.txt", io.BytesIO(b"content"), "text/plain")}
    resp = client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=headers)
    assert resp.status_code == 400
