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
    db.add(Grant(user_id=user.id, role=GrantRole.author, department_id=department.id))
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


def test_author_can_change_own_document_but_not_someone_elses(client, db):
    author = make_user(db, email="uploaderonly@example.com")
    colleague = make_user(db, email="uploadercolleague@example.com")
    department = Department(name="UploaderOnlyDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=author.id, role=GrantRole.author, department_id=department.id))
    db.add(Grant(user_id=colleague.id, role=GrantRole.author, department_id=department.id))
    db.commit()

    own = _create_document(client, auth_headers(author), department.id).json()["id"]
    theirs = _create_document(client, auth_headers(colleague), department.id).json()["id"]

    def _upload_v2(doc_id):
        meta = {"expected_version_number": 1}
        files = {"file": ("test2.txt", io.BytesIO(b"v2"), "text/plain")}
        return client.put(
            f"/api/documents/{doc_id}", data={"metadata": json.dumps(meta)}, files=files, headers=auth_headers(author)
        )

    assert _upload_v2(own).status_code == 200
    assert client.patch(f"/api/documents/{own}", json={"title": "Renamed"}, headers=auth_headers(author)).status_code == 200

    assert _upload_v2(theirs).status_code == 403
    assert client.patch(f"/api/documents/{theirs}", json={"title": "Hijacked"}, headers=auth_headers(author)).status_code == 403
    assert client.delete(f"/api/documents/{theirs}", headers=auth_headers(author)).status_code == 403
    # Editing your own is not controlling it: sharing stays with Managers.
    share = client.post(
        f"/api/documents/{own}/shares", json={"user_id": str(colleague.id), "role": "reader"}, headers=auth_headers(author)
    )
    assert share.status_code == 403
    assert client.delete(f"/api/documents/{own}", headers=auth_headers(author)).status_code == 204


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


def test_delete_sets_deleted_at_without_changing_status_file_stays_downloadable(client, db):
    # Soft-delete (recycle bin) is deliberately decoupled from the `status`
    # workflow field (draft/in_review/approved/archived) — see tests/test_recycle_bin.py
    # for the recycle-bin/restore/legal-hold behavior this enables.
    user = make_user(db, email="deleter@example.com")
    department = Department(name="DeleteDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(user), department.id, content=b"delete me content")
    doc_id = created.json()["id"]
    version_id = created.json()["current_version_id"]
    status_before = created.json()["status"]

    delete_resp = client.delete(f"/api/documents/{doc_id}", headers=auth_headers(user))
    assert delete_resp.status_code == 204

    fetched = client.get(f"/api/documents/{doc_id}", headers=auth_headers(user))
    assert fetched.json()["status"] == status_before
    assert fetched.json()["deleted_at"] is not None
    assert fetched.json()["deleted_by"] == "deleter@example.com"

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
    # regardless of status filter — soft-deleted docs never appear via the list
    # endpoint (status stays whatever it was; delete no longer forces "archived").
    # Direct GET by id still works regardless, as covered by
    # test_delete_sets_deleted_at_without_changing_status_file_stays_downloadable.
    draft_listing = client.get("/api/documents?status=draft", headers=auth_headers(user)).json()
    draft_titles = {d["title"] for d in draft_listing}
    assert "Deleted Doc" not in draft_titles

    still_fetchable = client.get(f"/api/documents/{deleted.json()['id']}", headers=auth_headers(user))
    assert still_fetchable.status_code == 200
    assert still_fetchable.json()["status"] == "draft"
    assert still_fetchable.json()["deleted_at"] is not None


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


def test_human_upload_does_not_auto_assign_owner(client, db):
    # Deliberate: an Uploader-only grant must stay weaker than Editor for
    # documents that grantee creates — ownership is opt-in (assigned later by
    # an admin/superadmin), never a side effect of uploading.
    user = make_user(db, email="noautoowner@example.com")
    department = Department(name="NoAutoOwnerDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.author, department_id=department.id))
    db.commit()

    resp = _create_document(client, auth_headers(user), department.id)
    assert resp.status_code == 200
    body = resp.json()
    assert body["owner_id"] is None
    assert body["owner_email"] is None


def test_service_key_upload_gets_no_owner(client, db):
    api_key = ApiKey(name="owner-test-app", hashed_key=hash_api_key("owner-test-raw-key"), key_prefix="owner-test-")
    department = Department(name="ServiceOwnerDept")
    db.add_all([api_key, department])
    db.commit()

    headers = {"Authorization": "Bearer owner-test-raw-key"}
    metadata = {"title": "No Owner Doc", "doc_type": "policy", "department_id": str(department.id), "acting_user": "svc@example.com"}
    files = {"file": ("f.txt", io.BytesIO(b"content"), "text/plain")}
    resp = client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["owner_id"] is None


def test_admin_can_assign_initial_owner(client, db):
    creator = make_user(db, email="assign-creator@example.com")
    new_owner = make_user(db, email="assign-new-owner@example.com")
    department = Department(name="AssignOwnerDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=creator.id, role=GrantRole.manager, department_id=department.id))
    db.commit()

    doc_id = _create_document(client, auth_headers(creator), department.id).json()["id"]
    assert client.get(f"/api/documents/{doc_id}", headers=auth_headers(creator)).json()["owner_id"] is None

    resp = client.patch(f"/api/documents/{doc_id}", json={"owner_id": str(new_owner.id)}, headers=auth_headers(creator))
    assert resp.status_code == 200
    assert resp.json()["owner_id"] == str(new_owner.id)


def test_owner_can_reassign_ownership(client, db):
    admin = make_user(db, email="reassign-admin@example.com")
    owner = make_user(db, email="reassign-owner@example.com")
    new_owner = make_user(db, email="reassign-new-owner@example.com")
    department = Department(name="ReassignDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=admin.id, role=GrantRole.manager, department_id=department.id))
    db.commit()

    doc_id = _create_document(client, auth_headers(admin), department.id).json()["id"]
    client.patch(f"/api/documents/{doc_id}", json={"owner_id": str(owner.id)}, headers=auth_headers(admin))

    # `owner` holds no scope grant at all here — only ownership itself grants
    # them enough access (admin, per resolve_document_role) to reassign further.
    resp = client.patch(f"/api/documents/{doc_id}", json={"owner_id": str(new_owner.id)}, headers=auth_headers(owner))
    assert resp.status_code == 200
    assert resp.json()["owner_id"] == str(new_owner.id)


def test_unrelated_editor_cannot_assign_ownership(client, db):
    admin = make_user(db, email="unrel-admin@example.com")
    editor = make_user(db, email="unrel-editor@example.com")
    department = Department(name="UnrelatedReassignDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=admin.id, role=GrantRole.manager, department_id=department.id))
    db.add(Grant(user_id=editor.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    doc_id = _create_document(client, auth_headers(admin), department.id).json()["id"]

    resp = client.patch(f"/api/documents/{doc_id}", json={"owner_id": str(editor.id)}, headers=auth_headers(editor))
    assert resp.status_code == 403


def test_document_admin_can_reassign_ownership(client, db):
    admin = make_user(db, email="admin-reassign-admin@example.com")
    first_owner = make_user(db, email="admin-reassign-first@example.com")
    department = Department(name="AdminReassignDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=admin.id, role=GrantRole.manager, department_id=department.id))
    db.commit()

    doc_id = _create_document(client, auth_headers(admin), department.id).json()["id"]
    client.patch(f"/api/documents/{doc_id}", json={"owner_id": str(first_owner.id)}, headers=auth_headers(admin))

    resp = client.patch(f"/api/documents/{doc_id}", json={"owner_id": str(admin.id)}, headers=auth_headers(admin))
    assert resp.status_code == 200
    assert resp.json()["owner_id"] == str(admin.id)


def test_reassign_to_nonexistent_user_404s(client, db):
    admin = make_user(db, email="ghost-admin@example.com")
    department = Department(name="GhostOwnerDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=admin.id, role=GrantRole.manager, department_id=department.id))
    db.commit()

    doc_id = _create_document(client, auth_headers(admin), department.id).json()["id"]

    resp = client.patch(
        f"/api/documents/{doc_id}", json={"owner_id": "00000000-0000-0000-0000-000000000000"}, headers=auth_headers(admin)
    )
    assert resp.status_code == 404
