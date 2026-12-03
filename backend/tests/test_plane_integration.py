from app.models import Department, Grant, GrantRole, PlaneConnection, PlannerTask, PlannerTaskPlaneLink

from tests.conftest import auth_headers, make_user


class FakePlaneClient:
    """Records calls for assertions instead of hitting a real Plane instance."""

    calls: list = []

    def __init__(self, base_url, workspace_slug, api_token):
        self.base_url = base_url
        self.workspace_slug = workspace_slug
        self.api_token = api_token

    def list_projects(self):
        return [{"id": "proj-1", "name": "Test Project", "identifier": "TEST"}]

    def create_project(self, name, identifier, module_view=True):
        FakePlaneClient.calls.append(("create_project", name, identifier, module_view))
        return {"id": "proj-new", "name": name, "identifier": identifier}

    def list_modules(self, project_id):
        return [{"id": "mod-1", "name": "Test Module"}]

    def create_module(self, project_id, name):
        return {"id": "mod-new", "name": name}

    def list_states(self, project_id):
        return [
            {"id": "state-unstarted", "name": "Todo", "group": "unstarted"},
            {"id": "state-started", "name": "In Progress", "group": "started"},
            {"id": "state-completed", "name": "Done", "group": "completed"},
            {"id": "state-cancelled", "name": "Cancelled", "group": "cancelled"},
        ]

    def create_issue(self, project_id, **fields):
        FakePlaneClient.calls.append(("create_issue", project_id, fields))
        return {"id": "issue-1", **fields}

    def update_issue(self, project_id, issue_id, **fields):
        FakePlaneClient.calls.append(("update_issue", project_id, issue_id, fields))
        return {"id": issue_id, **fields}

    def link_issue_to_module(self, project_id, module_id, issue_id):
        FakePlaneClient.calls.append(("link_issue_to_module", project_id, module_id, issue_id))


def _patch_plane_client(monkeypatch):
    FakePlaneClient.calls = []
    monkeypatch.setattr("app.routers.plane_integration.PlaneClient", FakePlaneClient)


def _make_department(db, name="PlaneDept"):
    department = Department(name=name)
    db.add(department)
    db.flush()
    return department


def _connect_and_select_project(client, headers, *, module=False):
    client.post(
        "/api/plane/connection",
        json={"base_url": "https://plane.example.com", "workspace_slug": "acme", "api_token": "fake-token"},
        headers=headers,
    )
    client.post("/api/plane/connection/projects", json={"name": "My Project", "identifier": "MYPROJ"}, headers=headers)
    if module:
        client.post("/api/plane/connection/modules", json={"name": "My Module"}, headers=headers)


def test_connection_token_never_returned(client, db, monkeypatch):
    _patch_plane_client(monkeypatch)
    user = make_user(db, email="plane-token1@example.com")
    db.commit()
    headers = auth_headers(user)

    resp = client.post(
        "/api/plane/connection",
        json={"base_url": "https://plane.example.com", "workspace_slug": "acme", "api_token": "super-secret-token"},
        headers=headers,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "api_token" not in body
    assert "encrypted_api_token" not in body
    assert "super-secret-token" not in str(body)

    get_resp = client.get("/api/plane/connection", headers=headers)
    assert "super-secret-token" not in str(get_resp.json())


def test_connection_is_private_per_user(client, db, monkeypatch):
    _patch_plane_client(monkeypatch)
    user_a = make_user(db, email="plane-private-a@example.com")
    user_b = make_user(db, email="plane-private-b@example.com")
    db.commit()

    client.post(
        "/api/plane/connection",
        json={"base_url": "https://plane.example.com", "workspace_slug": "acme", "api_token": "a-token"},
        headers=auth_headers(user_a),
    )

    resp_a = client.get("/api/plane/connection", headers=auth_headers(user_a))
    assert resp_a.json() is not None

    resp_b = client.get("/api/plane/connection", headers=auth_headers(user_b))
    assert resp_b.json() is None


def test_create_connection_validates_token_live(client, db, monkeypatch):
    class FailingClient(FakePlaneClient):
        def list_projects(self):
            import httpx

            request = httpx.Request("GET", "https://plane.example.com")
            raise httpx.HTTPStatusError("unauthorized", request=request, response=httpx.Response(401, request=request))

    monkeypatch.setattr("app.routers.plane_integration.PlaneClient", FailingClient)
    user = make_user(db, email="plane-badtoken@example.com")
    db.commit()

    resp = client.post(
        "/api/plane/connection",
        json={"base_url": "https://plane.example.com", "workspace_slug": "acme", "api_token": "bad-token"},
        headers=auth_headers(user),
    )
    assert resp.status_code == 502
    assert db.query(PlaneConnection).filter(PlaneConnection.user_id == user.id).first() is None


def test_push_creates_then_updates_same_issue(client, db, monkeypatch):
    _patch_plane_client(monkeypatch)
    user = make_user(db, email="plane-push1@example.com")
    department = _make_department(db, "PlanePushDept1")
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    _connect_and_select_project(client, headers)

    task_id = client.post(
        "/api/planner/tasks",
        json={"title": "Push me", "task_type": "review", "status": "in_progress", "department_id": str(department.id)},
        headers=headers,
    ).json()["id"]

    resp1 = client.post(f"/api/plane/planner/tasks/{task_id}/push", headers=headers)
    assert resp1.status_code == 200
    assert resp1.json()["plane_issue_id"] == "issue-1"
    assert db.query(PlannerTaskPlaneLink).filter(PlannerTaskPlaneLink.task_id == task_id).count() == 1

    resp2 = client.post(f"/api/plane/planner/tasks/{task_id}/push", headers=headers)
    assert resp2.status_code == 200
    assert resp2.json()["plane_issue_id"] == "issue-1"
    # still exactly one link row — second push updated, didn't duplicate
    assert db.query(PlannerTaskPlaneLink).filter(PlannerTaskPlaneLink.task_id == task_id).count() == 1

    call_kinds = [c[0] for c in FakePlaneClient.calls]
    assert call_kinds.count("create_issue") == 1
    assert call_kinds.count("update_issue") == 1


def test_push_links_module_only_on_create(client, db, monkeypatch):
    _patch_plane_client(monkeypatch)
    user = make_user(db, email="plane-push-module1@example.com")
    department = _make_department(db, "PlanePushDept2")
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    _connect_and_select_project(client, headers, module=True)

    task_id = client.post(
        "/api/planner/tasks",
        json={"title": "Module task", "task_type": "review", "department_id": str(department.id)},
        headers=headers,
    ).json()["id"]

    client.post(f"/api/plane/planner/tasks/{task_id}/push", headers=headers)
    client.post(f"/api/plane/planner/tasks/{task_id}/push", headers=headers)

    link_calls = [c for c in FakePlaneClient.calls if c[0] == "link_issue_to_module"]
    assert len(link_calls) == 1


def test_push_status_maps_to_correct_plane_state(client, db, monkeypatch):
    _patch_plane_client(monkeypatch)
    user = make_user(db, email="plane-push-status1@example.com")
    department = _make_department(db, "PlanePushDept3")
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    _connect_and_select_project(client, headers)

    task_id = client.post(
        "/api/planner/tasks",
        json={"title": "Done task", "task_type": "review", "status": "done", "department_id": str(department.id)},
        headers=headers,
    ).json()["id"]

    client.post(f"/api/plane/planner/tasks/{task_id}/push", headers=headers)

    create_call = next(c for c in FakePlaneClient.calls if c[0] == "create_issue")
    assert create_call[2]["state"] == "state-completed"


def test_push_task_without_description_succeeds(client, db, monkeypatch):
    """Regression: Plane rejects an empty-string description_html as invalid
    HTML — a task with no description must still push successfully."""
    _patch_plane_client(monkeypatch)
    user = make_user(db, email="plane-push-nodesc@example.com")
    department = _make_department(db, "PlanePushDept7")
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    _connect_and_select_project(client, headers)

    task_id = client.post(
        "/api/planner/tasks",
        json={"title": "No description task", "task_type": "create", "department_id": str(department.id)},
        headers=headers,
    ).json()["id"]

    resp = client.post(f"/api/plane/planner/tasks/{task_id}/push", headers=headers)
    assert resp.status_code == 200
    create_call = next(c for c in FakePlaneClient.calls if c[0] == "create_issue")
    assert create_call[2]["description_html"] == "<p></p>"


def test_push_requires_editor_access(client, db, monkeypatch):
    _patch_plane_client(monkeypatch)
    creator = make_user(db, email="plane-push-viewer-creator@example.com")
    viewer = make_user(db, email="plane-push-viewer@example.com")
    department = _make_department(db, "PlanePushDept4")
    db.add(Grant(user_id=creator.id, role=GrantRole.editor, department_id=department.id))
    db.add(Grant(user_id=viewer.id, role=GrantRole.reader, department_id=department.id))
    db.commit()

    task_id = client.post(
        "/api/planner/tasks",
        json={"title": "Task", "task_type": "review", "department_id": str(department.id)},
        headers=auth_headers(creator),
    ).json()["id"]

    _connect_and_select_project(client, auth_headers(viewer))
    resp = client.post(f"/api/plane/planner/tasks/{task_id}/push", headers=auth_headers(viewer))
    assert resp.status_code == 403


def test_push_without_connection_returns_404(client, db):
    user = make_user(db, email="plane-push-noconn@example.com")
    department = _make_department(db, "PlanePushDept5")
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    task_id = client.post(
        "/api/planner/tasks",
        json={"title": "Task", "task_type": "review", "department_id": str(department.id)},
        headers=headers,
    ).json()["id"]

    resp = client.post(f"/api/plane/planner/tasks/{task_id}/push", headers=headers)
    assert resp.status_code == 404


def test_create_project_defaults_to_modules_enabled(client, db, monkeypatch):
    _patch_plane_client(monkeypatch)
    user = make_user(db, email="plane-createproj1@example.com")
    db.commit()
    headers = auth_headers(user)

    client.post(
        "/api/plane/connection",
        json={"base_url": "https://plane.example.com", "workspace_slug": "acme", "api_token": "fake-token"},
        headers=headers,
    )
    client.post("/api/plane/connection/projects", json={"name": "My Project", "identifier": "MYPROJ"}, headers=headers)

    create_call = next(c for c in FakePlaneClient.calls if c[0] == "create_project")
    assert create_call[3] is True  # module_view defaults True unless explicitly disabled

    client.post(
        "/api/plane/connection/projects",
        json={"name": "No Modules Project", "identifier": "NOMOD", "enable_modules": False},
        headers=headers,
    )
    second_call = [c for c in FakePlaneClient.calls if c[0] == "create_project"][-1]
    assert second_call[3] is False


def test_clear_module_and_project(client, db, monkeypatch):
    _patch_plane_client(monkeypatch)
    user = make_user(db, email="plane-clear1@example.com")
    db.commit()
    headers = auth_headers(user)

    _connect_and_select_project(client, headers, module=True)

    resp = client.delete("/api/plane/connection/module", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["plane_module_id"] is None
    assert body["plane_project_id"] is not None  # clearing module doesn't touch project

    resp = client.delete("/api/plane/connection/project", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["plane_project_id"] is None
    assert body["plane_module_id"] is None  # clearing project cascades to module


def test_push_without_project_selected_returns_400(client, db, monkeypatch):
    _patch_plane_client(monkeypatch)
    user = make_user(db, email="plane-push-noproj@example.com")
    department = _make_department(db, "PlanePushDept6")
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    client.post(
        "/api/plane/connection",
        json={"base_url": "https://plane.example.com", "workspace_slug": "acme", "api_token": "fake-token"},
        headers=headers,
    )

    task_id = client.post(
        "/api/planner/tasks",
        json={"title": "Task", "task_type": "review", "department_id": str(department.id)},
        headers=headers,
    ).json()["id"]

    resp = client.post(f"/api/plane/planner/tasks/{task_id}/push", headers=headers)
    assert resp.status_code == 400
