"""Direct regression coverage for the bug this feature set fixes: before the
check_access -> check_document_access migration, someone granted access only
via a direct DocumentShare (zero department/project/division grant) could
view/download a document but was inexplicably blocked from every other
document-scoped action. One test per migrated router, proving a share-only
user can now perform the gated action."""

import io
import json

from app.models import Department, Grant, GrantRole

from tests.conftest import auth_headers, make_user


def _create_document(client, headers, department_id, title="Router Coverage Doc"):
    metadata = {"title": title, "doc_type": "policy", "department_id": str(department_id)}
    files = {"file": ("test.txt", io.BytesIO(b"content"), "text/plain")}
    return client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=headers)


def _make_owner_and_document(client, db, dept_name):
    owner = make_user(db, email=f"{dept_name.lower()}-owner@example.com")
    department = Department(name=dept_name)
    db.add(department)
    db.flush()
    db.add(Grant(user_id=owner.id, role=GrantRole.manager, department_id=department.id))
    db.commit()
    doc_id = _create_document(client, auth_headers(owner), department.id).json()["id"]
    return owner, doc_id


def _share(client, owner, doc_id, target, role):
    resp = client.post(f"/api/documents/{doc_id}/shares", json={"user_id": str(target.id), "role": role}, headers=auth_headers(owner))
    assert resp.status_code == 200


def test_checkout_reachable_via_share_only(client, db):
    owner, doc_id = _make_owner_and_document(client, db, "CheckoutCoverageDept")
    share_user = make_user(db, email="checkout-share-only@example.com")
    _share(client, owner, doc_id, share_user, "editor")

    assert client.get(f"/api/documents/{doc_id}/checkout-status", headers=auth_headers(share_user)).status_code == 200
    assert client.post(f"/api/documents/{doc_id}/checkout", headers=auth_headers(share_user)).status_code == 200
    assert client.post(f"/api/documents/{doc_id}/checkin", headers=auth_headers(share_user)).status_code == 200


def test_share_link_creation_reachable_via_share_only(client, db):
    owner, doc_id = _make_owner_and_document(client, db, "ShareLinkCoverageDept")
    share_user = make_user(db, email="sharelink-share-only@example.com")
    _share(client, owner, doc_id, share_user, "editor")

    resp = client.post(f"/api/documents/{doc_id}/share-links", json={}, headers=auth_headers(share_user))
    assert resp.status_code == 200
    link_id = resp.json()["id"]

    assert client.get(f"/api/documents/{doc_id}/share-links", headers=auth_headers(share_user)).status_code == 200
    assert client.delete(f"/api/documents/{doc_id}/share-links/{link_id}", headers=auth_headers(share_user)).status_code == 204


def test_collabora_session_reachable_via_share_only(client, db):
    owner, doc_id = _make_owner_and_document(client, db, "CollaboraCoverageDept")
    share_user = make_user(db, email="collabora-share-only@example.com")
    _share(client, owner, doc_id, share_user, "editor")

    resp = client.post(f"/api/documents/{doc_id}/collabora/session", headers=auth_headers(share_user))
    assert resp.status_code == 200
    assert "iframe_src" in resp.json()


def test_approval_eligibility_reachable_via_share_only(client, db):
    """Exercises the non-mechanical fix in approvals.py: the approver-
    eligibility loop must use resolve_document_role, not raw
    resolve_effective_role, or a share-only approver candidate is wrongly
    rejected even though they hold editor+ access to the document."""
    owner, doc_id = _make_owner_and_document(client, db, "ApprovalCoverageDept")
    share_approver = make_user(db, email="approval-share-only@example.com")
    _share(client, owner, doc_id, share_approver, "editor")

    resp = client.post(
        f"/api/documents/{doc_id}/submit-for-approval",
        json={"approver_user_ids": [str(share_approver.id)]},
        headers=auth_headers(owner),
    )
    assert resp.status_code == 200

    assert client.get(f"/api/documents/{doc_id}/approvals", headers=auth_headers(share_approver)).status_code == 200


def test_metadata_reachable_via_share_only(client, db):
    owner, doc_id = _make_owner_and_document(client, db, "MetadataCoverageDept")
    share_user = make_user(db, email="metadata-share-only@example.com")
    _share(client, owner, doc_id, share_user, "editor")

    assert client.get(f"/api/documents/{doc_id}/metadata", headers=auth_headers(share_user)).status_code == 200
    assert client.put(f"/api/documents/{doc_id}/metadata", json=[], headers=auth_headers(share_user)).status_code == 200


def test_audit_reachable_via_share_only(client, db):
    owner, doc_id = _make_owner_and_document(client, db, "AuditCoverageDept")
    share_user = make_user(db, email="audit-share-only@example.com")
    _share(client, owner, doc_id, share_user, "editor")

    resp = client.get(f"/api/documents/{doc_id}/audit", headers=auth_headers(share_user))
    assert resp.status_code == 200
