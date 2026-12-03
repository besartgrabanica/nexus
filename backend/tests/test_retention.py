import io
import json
from datetime import datetime, timedelta, timezone

from app.models import Department, Document, Grant, GrantRole, RetentionPolicy

from tests.conftest import auth_headers, make_user


def _create_document(client, headers, department_id, title="Doc"):
    metadata = {"title": title, "doc_type": "policy", "department_id": str(department_id)}
    files = {"file": ("test.txt", io.BytesIO(b"content"), "text/plain")}
    return client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=headers)


def test_legal_hold_blocks_delete_even_for_manager(client, db):
    """The single most important test in this feature set: legal_hold is the
    one control no role overrides — not even the unit's own Manager."""
    superadmin = make_user(db, email="legalholdsuperadmin@example.com", superadmin=True)
    department = Department(name="RetentionDept1")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=superadmin.id, role=GrantRole.manager, department_id=department.id))
    db.commit()
    headers = auth_headers(superadmin)

    created = _create_document(client, headers, department.id)
    doc_id = created.json()["id"]

    hold_resp = client.post(f"/api/documents/{doc_id}/legal-hold", json={"reason": "active litigation"}, headers=headers)
    assert hold_resp.status_code == 200
    assert hold_resp.json()["legal_hold"] is True

    delete_resp = client.delete(f"/api/documents/{doc_id}", headers=headers)
    assert delete_resp.status_code == 403

    still_there = client.get(f"/api/documents/{doc_id}", headers=headers)
    assert still_there.json()["deleted_at"] is None


def test_legal_hold_is_superadmin_only(client, db):
    editor = make_user(db, email="legalholdeditor@example.com")
    department = Department(name="RetentionDept2")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=editor.id, role=GrantRole.manager, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(editor), department.id)
    doc_id = created.json()["id"]

    resp = client.post(f"/api/documents/{doc_id}/legal-hold", json={"reason": "x"}, headers=auth_headers(editor))
    assert resp.status_code == 403


def test_clear_legal_hold_allows_delete_again(client, db):
    superadmin = make_user(db, email="legalholdclear@example.com", superadmin=True)
    department = Department(name="RetentionDept3")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=superadmin.id, role=GrantRole.manager, department_id=department.id))
    db.commit()
    headers = auth_headers(superadmin)

    created = _create_document(client, headers, department.id)
    doc_id = created.json()["id"]
    client.post(f"/api/documents/{doc_id}/legal-hold", json={"reason": "x"}, headers=headers)

    clear_resp = client.delete(f"/api/documents/{doc_id}/legal-hold", headers=headers)
    assert clear_resp.status_code == 200
    assert clear_resp.json()["legal_hold"] is False

    delete_resp = client.delete(f"/api/documents/{doc_id}", headers=headers)
    assert delete_resp.status_code == 204


def test_retention_policy_scoped_crud_requires_admin(client, db):
    admin = make_user(db, email="retentionpolicyadmin@example.com")
    editor = make_user(db, email="retentionpolicyeditor@example.com")
    department = Department(name="RetentionDept4")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=admin.id, role=GrantRole.manager, department_id=department.id))
    db.add(Grant(user_id=editor.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    ok = client.post(
        "/api/retention-policies",
        json={"name": "3yr", "department_id": str(department.id), "retire_after_days": 365, "delete_after_days": 730},
        headers=auth_headers(admin),
    )
    assert ok.status_code == 200

    forbidden = client.post(
        "/api/retention-policies",
        json={"name": "other", "department_id": str(department.id)},
        headers=auth_headers(editor),
    )
    assert forbidden.status_code == 403


def test_global_retention_policy_is_superadmin_only(client, db):
    admin = make_user(db, email="globalretentionadmin@example.com")
    superadmin = make_user(db, email="globalretentionsuperadmin@example.com", superadmin=True)
    department = Department(name="RetentionDept5")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=admin.id, role=GrantRole.manager, department_id=department.id))
    db.commit()

    forbidden = client.post("/api/retention-policies", json={"name": "GlobalPolicy"}, headers=auth_headers(admin))
    assert forbidden.status_code == 403

    ok = client.post("/api/retention-policies", json={"name": "GlobalPolicy"}, headers=auth_headers(superadmin))
    assert ok.status_code == 200


def test_retention_script_retires_then_recycles_and_skips_legal_hold(client, db):
    from app.scripts.apply_retention_policies import run as retention_run

    superadmin = make_user(db, email="retentionscript@example.com", superadmin=True)
    department = Department(name="RetentionDept6")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=superadmin.id, role=GrantRole.manager, department_id=department.id))
    db.commit()
    headers = auth_headers(superadmin)

    policy = RetentionPolicy(name="fast", department_id=department.id, retire_after_days=0, delete_after_days=0)
    db.add(policy)
    db.commit()

    to_retire = _create_document(client, headers, department.id, title="To Retire").json()
    held = _create_document(client, headers, department.id, title="Held").json()
    client.post(f"/api/documents/{held['id']}/legal-hold", json={"reason": "x"}, headers=headers)

    # Backdate created_at/updated_at so the zero-day policy is immediately eligible.
    past = datetime.now(timezone.utc) - timedelta(days=1)
    for doc_id in (to_retire["id"], held["id"]):
        doc = db.get(Document, doc_id)
        doc.created_at = past
        doc.updated_at = past
    db.commit()

    retired, recycled = retention_run(db=db)
    assert retired == 1  # only "To Retire" — "Held" is skipped entirely due to legal_hold

    fetched = client.get(f"/api/documents/{to_retire['id']}", headers=headers).json()
    assert fetched["status"] == "archived"

    held_fetched = client.get(f"/api/documents/{held['id']}", headers=headers).json()
    assert held_fetched["status"] != "archived"
    assert held_fetched["deleted_at"] is None


def test_retention_script_prefers_scoped_policy_over_global(client, db):
    """A document in a department with its own policy must NOT also be
    retired by an unrelated global policy with different timing."""
    from app.scripts.apply_retention_policies import run as retention_run

    superadmin = make_user(db, email="retentionscopepreference@example.com", superadmin=True)
    department = Department(name="RetentionDept7")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=superadmin.id, role=GrantRole.manager, department_id=department.id))
    db.commit()
    headers = auth_headers(superadmin)

    # Global policy would retire immediately; the department's own policy never retires.
    db.add(RetentionPolicy(name="global-fast", retire_after_days=0, delete_after_days=0))
    db.add(RetentionPolicy(name="dept-never", department_id=department.id, retire_after_days=None, delete_after_days=None))
    db.commit()

    doc = _create_document(client, headers, department.id, title="Scoped Doc").json()
    past = datetime.now(timezone.utc) - timedelta(days=1)
    row = db.get(Document, doc["id"])
    row.created_at = past
    row.updated_at = past
    db.commit()

    retired, _recycled = retention_run(db=db)
    assert retired == 0

    fetched = client.get(f"/api/documents/{doc['id']}", headers=headers).json()
    assert fetched["status"] != "archived"
