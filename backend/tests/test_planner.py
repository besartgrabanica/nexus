from app.models import Department, Document, Grant, GrantRole, PlannerTask, Team, TeamMembership

from tests.conftest import auth_headers, make_user


def _make_department(db, name="PlannerDept"):
    department = Department(name=name)
    db.add(department)
    db.flush()
    return department


def _make_document(db, *, department_id, title="Doc"):
    document = Document(title=title, doc_type="policy", department_id=department_id)
    db.add(document)
    db.flush()
    return document


def _make_team(db, name, *members):
    team = Team(name=name)
    db.add(team)
    db.flush()
    for user in members:
        db.add(TeamMembership(team_id=team.id, user_id=user.id))
    db.flush()
    return team


def test_uploader_can_create_task(client, db):
    user = make_user(db, email="planner-uploader1@example.com")
    department = _make_department(db, "PlannerDept1")
    db.add(Grant(user_id=user.id, role=GrantRole.uploader, department_id=department.id))
    db.commit()

    resp = client.post(
        "/api/planner/tasks",
        json={"title": "Review policy", "task_type": "review", "department_id": str(department.id)},
        headers=auth_headers(user),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "not_started"
    assert body["created_by"] == str(user.id)


def test_viewer_cannot_create_task(client, db):
    user = make_user(db, email="planner-viewer1@example.com")
    department = _make_department(db, "PlannerDept2")
    db.add(Grant(user_id=user.id, role=GrantRole.viewer, department_id=department.id))
    db.commit()

    resp = client.post(
        "/api/planner/tasks",
        json={"title": "X", "task_type": "review", "department_id": str(department.id)},
        headers=auth_headers(user),
    )
    assert resp.status_code == 403


def test_viewer_can_read_but_not_edit(client, db):
    creator = make_user(db, email="planner-creator2@example.com")
    viewer = make_user(db, email="planner-viewer2@example.com")
    department = _make_department(db, "PlannerDept3")
    db.add(Grant(user_id=creator.id, role=GrantRole.uploader, department_id=department.id))
    db.add(Grant(user_id=viewer.id, role=GrantRole.viewer, department_id=department.id))
    db.commit()

    task_id = client.post(
        "/api/planner/tasks",
        json={"title": "Task", "task_type": "upload", "department_id": str(department.id)},
        headers=auth_headers(creator),
    ).json()["id"]

    assert client.get(f"/api/planner/tasks/{task_id}", headers=auth_headers(viewer)).status_code == 200
    resp = client.patch(f"/api/planner/tasks/{task_id}", json={"title": "Renamed"}, headers=auth_headers(viewer))
    assert resp.status_code == 403


def test_editor_can_update_task(client, db):
    user = make_user(db, email="planner-editor1@example.com")
    department = _make_department(db, "PlannerDept4")
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    task_id = client.post(
        "/api/planner/tasks", json={"title": "Task", "task_type": "revise", "department_id": str(department.id)}, headers=headers
    ).json()["id"]

    resp = client.patch(f"/api/planner/tasks/{task_id}", json={"status": "in_progress"}, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "in_progress"


def test_exactly_one_scope_enforced(client, db):
    user = make_user(db, email="planner-scope1@example.com")
    department = _make_department(db, "PlannerDept5")
    db.add(Grant(user_id=user.id, role=GrantRole.uploader, department_id=department.id))
    db.commit()

    resp = client.post("/api/planner/tasks", json={"title": "X", "task_type": "review"}, headers=auth_headers(user))
    assert resp.status_code == 422


def test_subtask_created_and_appears_under_parent(client, db):
    user = make_user(db, email="planner-subtask1@example.com")
    department = _make_department(db, "PlannerDept6")
    db.add(Grant(user_id=user.id, role=GrantRole.uploader, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    parent = client.post(
        "/api/planner/tasks", json={"title": "Parent", "task_type": "review", "department_id": str(department.id)}, headers=headers
    ).json()
    child = client.post(
        "/api/planner/tasks",
        json={
            "title": "Child",
            "task_type": "revise",
            "department_id": str(department.id),
            "parent_task_id": parent["id"],
        },
        headers=headers,
    )
    assert child.status_code == 200
    assert child.json()["parent_task_id"] == parent["id"]

    listing = client.get(f"/api/planner/tasks?parent_task_id={parent['id']}", headers=headers).json()
    assert {t["id"] for t in listing} == {child.json()["id"]}


def test_deleting_parent_task_cascades_to_subtask(client, db):
    user = make_user(db, email="planner-cascade1@example.com")
    department = _make_department(db, "PlannerDept7")
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    parent = client.post(
        "/api/planner/tasks", json={"title": "Parent", "task_type": "review", "department_id": str(department.id)}, headers=headers
    ).json()
    child = client.post(
        "/api/planner/tasks",
        json={"title": "Child", "task_type": "revise", "department_id": str(department.id), "parent_task_id": parent["id"]},
        headers=headers,
    ).json()

    resp = client.delete(f"/api/planner/tasks/{parent['id']}", headers=headers)
    assert resp.status_code == 204

    assert client.get(f"/api/planner/tasks/{parent['id']}", headers=headers).status_code == 404
    assert client.get(f"/api/planner/tasks/{child['id']}", headers=headers).status_code == 404
    assert db.get(PlannerTask, child["id"]) is None


def test_cannot_move_task_into_its_own_descendant(client, db):
    user = make_user(db, email="planner-cycle1@example.com")
    department = _make_department(db, "PlannerDept8")
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    root = client.post(
        "/api/planner/tasks", json={"title": "Root", "task_type": "review", "department_id": str(department.id)}, headers=headers
    ).json()
    child = client.post(
        "/api/planner/tasks",
        json={"title": "Child", "task_type": "revise", "department_id": str(department.id), "parent_task_id": root["id"]},
        headers=headers,
    ).json()

    resp = client.patch(f"/api/planner/tasks/{root['id']}", json={"parent_task_id": child["id"]}, headers=headers)
    assert resp.status_code == 400


def test_task_requires_viewer_access_to_linked_document(client, db):
    user = make_user(db, email="planner-doclink1@example.com")
    visible_department = _make_department(db, "PlannerDocVisibleDept")
    hidden_department = _make_department(db, "PlannerDocHiddenDept")
    visible_doc = _make_document(db, department_id=visible_department.id, title="Visible")
    hidden_doc = _make_document(db, department_id=hidden_department.id, title="Hidden")
    db.add(Grant(user_id=user.id, role=GrantRole.uploader, department_id=visible_department.id))
    db.commit()

    resp = client.post(
        "/api/planner/tasks",
        json={
            "title": "Task",
            "task_type": "review",
            "department_id": str(visible_department.id),
            "document_ids": [str(visible_doc.id)],
        },
        headers=auth_headers(user),
    )
    assert resp.status_code == 200

    resp = client.post(
        "/api/planner/tasks",
        json={
            "title": "Task2",
            "task_type": "review",
            "department_id": str(visible_department.id),
            "document_ids": [str(hidden_doc.id)],
        },
        headers=auth_headers(user),
    )
    assert resp.status_code == 403


def test_add_document_link_requires_viewer_access(client, db):
    user = make_user(db, email="planner-doclink2@example.com")
    department = _make_department(db, "PlannerDocLinkDept")
    hidden_department = _make_department(db, "PlannerDocLinkHiddenDept")
    hidden_doc = _make_document(db, department_id=hidden_department.id, title="Hidden")
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    task_id = client.post(
        "/api/planner/tasks", json={"title": "Task", "task_type": "review", "department_id": str(department.id)}, headers=headers
    ).json()["id"]

    resp = client.post(f"/api/planner/tasks/{task_id}/documents", json={"document_id": str(hidden_doc.id)}, headers=headers)
    assert resp.status_code == 403


def test_duplicate_document_link_rejected(client, db):
    user = make_user(db, email="planner-doclink3@example.com")
    department = _make_department(db, "PlannerDocDupDept")
    document = _make_document(db, department_id=department.id)
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    task_id = client.post(
        "/api/planner/tasks", json={"title": "Task", "task_type": "review", "department_id": str(department.id)}, headers=headers
    ).json()["id"]

    resp1 = client.post(f"/api/planner/tasks/{task_id}/documents", json={"document_id": str(document.id)}, headers=headers)
    assert resp1.status_code == 200
    resp2 = client.post(f"/api/planner/tasks/{task_id}/documents", json={"document_id": str(document.id)}, headers=headers)
    assert resp2.status_code == 409


def test_duplicate_assignee_rejected(client, db):
    user = make_user(db, email="planner-assignee1@example.com")
    assignee = make_user(db, email="planner-assignee1-target@example.com")
    department = _make_department(db, "PlannerAssigneeDept")
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    task_id = client.post(
        "/api/planner/tasks", json={"title": "Task", "task_type": "review", "department_id": str(department.id)}, headers=headers
    ).json()["id"]

    resp1 = client.post(
        f"/api/planner/tasks/{task_id}/assignees",
        json={"user_id": str(assignee.id), "raci_role": "responsible"},
        headers=headers,
    )
    assert resp1.status_code == 200
    resp2 = client.post(
        f"/api/planner/tasks/{task_id}/assignees",
        json={"user_id": str(assignee.id), "raci_role": "accountable"},
        headers=headers,
    )
    assert resp2.status_code == 409


def test_user_and_team_assignee_coexist_on_same_task(client, db):
    user = make_user(db, email="planner-assignee2@example.com")
    member = make_user(db, email="planner-assignee2-member@example.com")
    department = _make_department(db, "PlannerAssigneeTeamDept")
    team = _make_team(db, "Planner Assignee Team", member)
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    task_id = client.post(
        "/api/planner/tasks", json={"title": "Task", "task_type": "review", "department_id": str(department.id)}, headers=headers
    ).json()["id"]

    resp1 = client.post(f"/api/planner/tasks/{task_id}/assignees", json={"user_id": str(user.id)}, headers=headers)
    assert resp1.status_code == 200
    resp2 = client.post(f"/api/planner/tasks/{task_id}/assignees", json={"team_id": str(team.id)}, headers=headers)
    assert resp2.status_code == 200

    assignees = client.get(f"/api/planner/tasks/{task_id}/assignees", headers=headers).json()
    assert len(assignees) == 2


def test_task_created_with_embedded_documents_and_assignees_response_complete(client, db):
    user = make_user(db, email="planner-embed1@example.com")
    department = _make_department(db, "PlannerEmbedDept")
    document = _make_document(db, department_id=department.id, title="Embedded Doc")
    db.add(Grant(user_id=user.id, role=GrantRole.uploader, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    resp = client.post(
        "/api/planner/tasks",
        json={
            "title": "Task",
            "task_type": "review",
            "department_id": str(department.id),
            "document_ids": [str(document.id)],
            "assignees": [{"user_id": str(user.id), "raci_role": "accountable"}],
        },
        headers=headers,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["documents"]) == 1
    assert body["documents"][0]["document_title"] == "Embedded Doc"
    assert len(body["assignees"]) == 1
    assert body["assignees"][0]["raci_role"] == "accountable"
    assert body["assignees"][0]["user_email"] == user.email

    # GET /tasks must return the same fully-populated shape without a second round-trip.
    listing = client.get(f"/api/planner/tasks?department_id={department.id}", headers=headers).json()
    listed = next(t for t in listing if t["id"] == body["id"])
    assert len(listed["documents"]) == 1
    assert len(listed["assignees"]) == 1


def test_document_scope_isolation_in_list(client, db):
    user = make_user(db, email="planner-isolation1@example.com")
    visible_department = _make_department(db, "PlannerIsolationVisibleDept")
    hidden_department = _make_department(db, "PlannerIsolationHiddenDept")
    db.add(Grant(user_id=user.id, role=GrantRole.uploader, department_id=visible_department.id))
    db.add(Grant(user_id=user.id, role=GrantRole.admin, department_id=hidden_department.id))
    db.commit()
    headers = auth_headers(user)

    visible_task = client.post(
        "/api/planner/tasks",
        json={"title": "Visible", "task_type": "review", "department_id": str(visible_department.id)},
        headers=headers,
    ).json()

    other_user = make_user(db, email="planner-isolation1-other@example.com")
    db.add(Grant(user_id=other_user.id, role=GrantRole.viewer, department_id=hidden_department.id))
    db.commit()

    resp = client.get("/api/planner/tasks", headers=auth_headers(other_user))
    ids = {t["id"] for t in resp.json()}
    assert visible_task["id"] not in ids
