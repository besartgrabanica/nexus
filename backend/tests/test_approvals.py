import io
import json

from app.models import Department, Grant, GrantRole

from tests.conftest import auth_headers, make_user


def _create_document(client, headers, department_id):
    metadata = {"title": "Approval Doc", "doc_type": "policy", "department_id": str(department_id)}
    files = {"file": ("test.txt", io.BytesIO(b"content"), "text/plain")}
    return client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=headers)


def _setup(db, *, n_approvers=1):
    requester = make_user(db, email="approvalrequester@example.com")
    department = Department(name=f"ApprovalDept-{n_approvers}-{id(db)}")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=requester.id, role=GrantRole.editor, department_id=department.id))
    approvers = []
    for i in range(n_approvers):
        approver = make_user(db, email=f"approver{i}-{id(db)}@example.com")
        db.add(Grant(user_id=approver.id, role=GrantRole.editor, department_id=department.id))
        approvers.append(approver)
    db.commit()
    return requester, approvers, department


def test_submit_for_approval_requires_editor_access_approvers(client, db):
    requester, approvers, department = _setup(db)
    outsider = make_user(db, email="approvaloutsider@example.com")
    db.commit()

    created = _create_document(client, auth_headers(requester), department.id)
    doc_id = created.json()["id"]

    resp = client.post(
        f"/api/documents/{doc_id}/submit-for-approval",
        json={"approver_user_ids": [str(outsider.id)]},
        headers=auth_headers(requester),
    )
    assert resp.status_code == 400


def test_non_assigned_user_cannot_decide(client, db):
    requester, approvers, department = _setup(db, n_approvers=1)
    other_editor = make_user(db, email="approvalother@example.com")
    db.add(Grant(user_id=other_editor.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    created = _create_document(client, auth_headers(requester), department.id)
    doc_id = created.json()["id"]
    submit = client.post(
        f"/api/documents/{doc_id}/submit-for-approval",
        json={"approver_user_ids": [str(approvers[0].id)]},
        headers=auth_headers(requester),
    )
    assert submit.status_code == 200
    request_id = submit.json()["id"]

    resp = client.post(
        f"/api/documents/{doc_id}/approval/{request_id}/decide",
        json={"decision": "approved"},
        headers=auth_headers(other_editor),
    )
    assert resp.status_code == 403


def test_all_approve_flips_status_to_approved(client, db):
    requester, approvers, department = _setup(db, n_approvers=2)

    created = _create_document(client, auth_headers(requester), department.id)
    doc_id = created.json()["id"]
    submit = client.post(
        f"/api/documents/{doc_id}/submit-for-approval",
        json={"approver_user_ids": [str(a.id) for a in approvers]},
        headers=auth_headers(requester),
    )
    assert submit.status_code == 200
    request_id = submit.json()["id"]

    fetched = client.get(f"/api/documents/{doc_id}", headers=auth_headers(requester))
    assert fetched.json()["status"] == "in_review"

    r1 = client.post(
        f"/api/documents/{doc_id}/approval/{request_id}/decide", json={"decision": "approved"}, headers=auth_headers(approvers[0])
    )
    assert r1.status_code == 200
    still_in_review = client.get(f"/api/documents/{doc_id}", headers=auth_headers(requester))
    assert still_in_review.json()["status"] == "in_review"  # only 1 of 2 approved so far

    r2 = client.post(
        f"/api/documents/{doc_id}/approval/{request_id}/decide", json={"decision": "approved"}, headers=auth_headers(approvers[1])
    )
    assert r2.status_code == 200
    final = client.get(f"/api/documents/{doc_id}", headers=auth_headers(requester))
    assert final.json()["status"] == "approved"


def test_one_reject_kicks_back_to_draft_with_comment(client, db):
    requester, approvers, department = _setup(db, n_approvers=2)

    created = _create_document(client, auth_headers(requester), department.id)
    doc_id = created.json()["id"]
    submit = client.post(
        f"/api/documents/{doc_id}/submit-for-approval",
        json={"approver_user_ids": [str(a.id) for a in approvers]},
        headers=auth_headers(requester),
    )
    request_id = submit.json()["id"]

    resp = client.post(
        f"/api/documents/{doc_id}/approval/{request_id}/decide",
        json={"decision": "rejected", "comment": "needs more detail"},
        headers=auth_headers(approvers[0]),
    )
    assert resp.status_code == 200

    final = client.get(f"/api/documents/{doc_id}", headers=auth_headers(requester))
    assert final.json()["status"] == "draft"

    assignments = resp.json()["assignments"]
    rejecting = next(a for a in assignments if a["approver_user_id"] == str(approvers[0].id))
    assert rejecting["comment"] == "needs more detail"


def test_cannot_decide_twice_on_same_assignment(client, db):
    requester, approvers, department = _setup(db, n_approvers=1)

    created = _create_document(client, auth_headers(requester), department.id)
    doc_id = created.json()["id"]
    submit = client.post(
        f"/api/documents/{doc_id}/submit-for-approval",
        json={"approver_user_ids": [str(approvers[0].id)]},
        headers=auth_headers(requester),
    )
    request_id = submit.json()["id"]

    client.post(
        f"/api/documents/{doc_id}/approval/{request_id}/decide", json={"decision": "approved"}, headers=auth_headers(approvers[0])
    )
    resp = client.post(
        f"/api/documents/{doc_id}/approval/{request_id}/decide", json={"decision": "rejected"}, headers=auth_headers(approvers[0])
    )
    assert resp.status_code == 409


def test_cannot_submit_while_another_request_is_pending(client, db):
    requester, approvers, department = _setup(db, n_approvers=1)

    created = _create_document(client, auth_headers(requester), department.id)
    doc_id = created.json()["id"]
    client.post(
        f"/api/documents/{doc_id}/submit-for-approval",
        json={"approver_user_ids": [str(approvers[0].id)]},
        headers=auth_headers(requester),
    )

    resp = client.post(
        f"/api/documents/{doc_id}/submit-for-approval",
        json={"approver_user_ids": [str(approvers[0].id)]},
        headers=auth_headers(requester),
    )
    assert resp.status_code == 409


def test_patch_status_now_requires_admin_not_just_editor(client, db):
    requester, approvers, department = _setup(db, n_approvers=1)

    created = _create_document(client, auth_headers(requester), department.id)
    doc_id = created.json()["id"]

    editor_resp = client.patch(f"/api/documents/{doc_id}", json={"status": "approved"}, headers=auth_headers(requester))
    assert editor_resp.status_code == 403

    admin = make_user(db, email="patchstatusadmin@example.com")
    db.add(Grant(user_id=admin.id, role=GrantRole.manager, department_id=department.id))
    db.commit()
    admin_resp = client.patch(f"/api/documents/{doc_id}", json={"status": "approved"}, headers=auth_headers(admin))
    assert admin_resp.status_code == 200


def test_approval_emails_are_dry_run_logged(client, db, caplog):
    requester, approvers, department = _setup(db, n_approvers=1)

    created = _create_document(client, auth_headers(requester), department.id)
    doc_id = created.json()["id"]

    with caplog.at_level("INFO", logger="nexus.notifications"):
        client.post(
            f"/api/documents/{doc_id}/submit-for-approval",
            json={"approver_user_ids": [str(approvers[0].id)]},
            headers=auth_headers(requester),
        )
    assert any("SMTP not configured" in r.message for r in caplog.records)
    assert any(approvers[0].email in r.message for r in caplog.records)
