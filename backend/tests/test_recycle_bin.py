import io
import json

from app.models import Department, Grant, GrantRole, PlatformSetting

from tests.conftest import auth_headers, make_user


def _create_document(client, headers, department_id, title="Doc"):
    metadata = {"title": title, "doc_type": "policy", "department_id": str(department_id)}
    files = {"file": ("test.txt", io.BytesIO(b"content"), "text/plain")}
    return client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=headers)


def test_restore_clears_deleted_fields(client, db):
    user = make_user(db, email="restoreuser@example.com")
    department = Department(name="RecycleDept1")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    created = _create_document(client, headers, department.id)
    doc_id = created.json()["id"]
    client.delete(f"/api/documents/{doc_id}", headers=headers)

    resp = client.post(f"/api/documents/{doc_id}/restore", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["deleted_at"] is None
    assert resp.json()["deleted_by"] is None
    assert resp.json()["purge_after"] is None

    listing = client.get("/api/documents", headers=headers).json()
    assert doc_id in {d["id"] for d in listing}


def test_recycle_bin_listing_shows_deleted_rbac_filtered(client, db):
    user = make_user(db, email="recyclelister@example.com")
    visible_dept = Department(name="RecycleDeptVisible")
    hidden_dept = Department(name="RecycleDeptHidden")
    db.add_all([visible_dept, hidden_dept])
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=visible_dept.id))
    admin = make_user(db, email="recycleadmin@example.com")
    db.add(Grant(user_id=admin.id, role=GrantRole.editor, department_id=hidden_dept.id))
    db.commit()

    visible_doc = _create_document(client, auth_headers(user), visible_dept.id, title="Visible Recycled").json()
    hidden_doc = _create_document(client, auth_headers(admin), hidden_dept.id, title="Hidden Recycled").json()
    client.delete(f"/api/documents/{visible_doc['id']}", headers=auth_headers(user))
    client.delete(f"/api/documents/{hidden_doc['id']}", headers=auth_headers(admin))

    resp = client.get("/api/documents/recycle-bin", headers=auth_headers(user))
    assert resp.status_code == 200
    titles = {d["title"] for d in resp.json()}
    assert "Visible Recycled" in titles
    assert "Hidden Recycled" not in titles

    not_in_normal_listing = client.get("/api/documents", headers=auth_headers(user)).json()
    assert "Visible Recycled" not in {d["title"] for d in not_in_normal_listing}


def test_purge_after_uses_platform_setting_retention_window(client, db):
    db.add(PlatformSetting(key="recycle_bin_retention_days", value_json=5))
    db.commit()

    user = make_user(db, email="purgesettinguser@example.com")
    department = Department(name="RecycleDept2")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    created = _create_document(client, headers, department.id)
    doc_id = created.json()["id"]
    client.delete(f"/api/documents/{doc_id}", headers=headers)

    fetched = client.get(f"/api/documents/{doc_id}", headers=headers).json()
    from datetime import datetime

    deleted_at = datetime.fromisoformat(fetched["deleted_at"])
    purge_after = datetime.fromisoformat(fetched["purge_after"])
    assert (purge_after - deleted_at).days == 5


def test_purge_script_removes_eligible_documents_and_skips_legal_hold(client, db):
    from datetime import datetime, timedelta, timezone

    from app.core.auth_deps import hash_api_key
    from app.models import ApiKey, Document
    from app.scripts.purge_recycle_bin import run as purge_run

    superadmin = make_user(db, email="purgescriptadmin@example.com", superadmin=True)
    department = Department(name="RecycleDept3")
    api_key = ApiKey(name="purge-test-key", hashed_key=hash_api_key("purge-raw-key"), key_prefix="purge-raw-k")
    db.add_all([department, api_key])
    db.flush()
    db.add(Grant(user_id=superadmin.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(superadmin)

    eligible = _create_document(client, headers, department.id, title="Eligible for purge").json()
    on_hold = _create_document(client, headers, department.id, title="On legal hold").json()

    client.delete(f"/api/documents/{eligible['id']}", headers=headers)
    client.delete(f"/api/documents/{on_hold['id']}", headers=headers)
    client.post(f"/api/documents/{on_hold['id']}/legal-hold", json={"reason": "litigation"}, headers=headers)

    # Force both into the past purge window directly (bypassing the API, which
    # always sets purge_after in the future based on the retention setting).
    past = datetime.now(timezone.utc) - timedelta(days=1)
    for doc_id in (eligible["id"], on_hold["id"]):
        doc = db.get(Document, doc_id)
        doc.purge_after = past
    db.commit()

    purged_count = purge_run(db=db)
    assert purged_count == 1

    still_there = client.get(f"/api/documents/{on_hold['id']}", headers=headers)
    assert still_there.status_code == 200

    gone = client.get(f"/api/documents/{eligible['id']}", headers=headers)
    assert gone.status_code == 404
