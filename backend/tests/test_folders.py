import io
import json

from app.models import Department, Division, Grant, GrantRole, Project

from tests.conftest import auth_headers, make_user


def _create_document(client, headers, department_id, folder_id=None, title="Doc"):
    metadata = {"title": title, "doc_type": "policy", "department_id": str(department_id)}
    if folder_id is not None:
        metadata["folder_id"] = str(folder_id)
    files = {"file": ("test.txt", io.BytesIO(b"content"), "text/plain")}
    return client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=headers)


def test_uploader_can_create_folder(client, db):
    user = make_user(db, email="folderuploader@example.com")
    department = Department(name="FolderDept1")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.uploader, department_id=department.id))
    db.commit()

    resp = client.post(
        "/api/folders", json={"name": "HR Policies", "department_id": str(department.id)}, headers=auth_headers(user)
    )
    assert resp.status_code == 200
    assert resp.json()["parent_folder_id"] is None


def test_viewer_cannot_create_folder(client, db):
    user = make_user(db, email="folderviewer@example.com")
    department = Department(name="FolderDept2")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.viewer, department_id=department.id))
    db.commit()

    resp = client.post(
        "/api/folders", json={"name": "X", "department_id": str(department.id)}, headers=auth_headers(user)
    )
    assert resp.status_code == 403


def test_nested_folder_and_breadcrumb(client, db):
    user = make_user(db, email="foldernest@example.com")
    department = Department(name="FolderDept3")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.uploader, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    root = client.post("/api/folders", json={"name": "Root", "department_id": str(department.id)}, headers=headers).json()
    child = client.post(
        "/api/folders",
        json={"name": "Child", "department_id": str(department.id), "parent_folder_id": root["id"]},
        headers=headers,
    ).json()

    crumbs = client.get(f"/api/folders/{child['id']}/breadcrumb", headers=headers).json()
    assert [c["name"] for c in crumbs] == ["Root", "Child"]


def test_cannot_move_folder_into_its_own_descendant(client, db):
    user = make_user(db, email="foldercycle@example.com")
    department = Department(name="FolderDept4")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    root = client.post("/api/folders", json={"name": "Root", "department_id": str(department.id)}, headers=headers).json()
    child = client.post(
        "/api/folders",
        json={"name": "Child", "department_id": str(department.id), "parent_folder_id": root["id"]},
        headers=headers,
    ).json()

    resp = client.patch(f"/api/folders/{root['id']}", json={"parent_folder_id": child["id"]}, headers=headers)
    assert resp.status_code == 400


def test_cannot_move_folder_cross_scope(client, db):
    user = make_user(db, email="foldercross@example.com")
    department = Department(name="FolderDept5")
    project = Project(name="FolderProj5")
    db.add_all([department, project])
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.add(Grant(user_id=user.id, role=GrantRole.editor, project_id=project.id))
    db.commit()
    headers = auth_headers(user)

    dept_folder = client.post(
        "/api/folders", json={"name": "DeptFolder", "department_id": str(department.id)}, headers=headers
    ).json()
    proj_folder = client.post(
        "/api/folders", json={"name": "ProjFolder", "project_id": str(project.id)}, headers=headers
    ).json()

    resp = client.patch(
        f"/api/folders/{dept_folder['id']}", json={"parent_folder_id": proj_folder["id"]}, headers=headers
    )
    assert resp.status_code == 400


def test_document_folder_id_filter_and_root_only(client, db):
    user = make_user(db, email="folderdocs@example.com")
    department = Department(name="FolderDept6")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.uploader, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    folder = client.post(
        "/api/folders", json={"name": "Sub", "department_id": str(department.id)}, headers=headers
    ).json()

    _create_document(client, headers, department.id, folder_id=folder["id"], title="In Folder")
    _create_document(client, headers, department.id, title="At Root")

    root_listing = client.get("/api/documents?root_only=true", headers=headers).json()
    assert {d["title"] for d in root_listing} == {"At Root"}

    folder_listing = client.get(f"/api/documents?folder_id={folder['id']}", headers=headers).json()
    assert {d["title"] for d in folder_listing} == {"In Folder"}


def test_create_document_folder_must_match_scope(client, db):
    user = make_user(db, email="foldermismatch@example.com")
    department = Department(name="FolderDept7")
    other_department = Department(name="FolderDept7Other")
    db.add_all([department, other_department])
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.uploader, department_id=department.id))
    db.add(Grant(user_id=user.id, role=GrantRole.uploader, department_id=other_department.id))
    db.commit()
    headers = auth_headers(user)

    other_folder = client.post(
        "/api/folders", json={"name": "OtherFolder", "department_id": str(other_department.id)}, headers=headers
    ).json()

    resp = _create_document(client, headers, department.id, folder_id=other_folder["id"])
    assert resp.status_code == 400


def test_delete_nonempty_folder_requires_move_contents_to(client, db):
    user = make_user(db, email="folderdelete@example.com")
    department = Department(name="FolderDept8")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    folder = client.post(
        "/api/folders", json={"name": "NonEmpty", "department_id": str(department.id)}, headers=headers
    ).json()
    _create_document(client, headers, department.id, folder_id=folder["id"])

    resp = client.delete(f"/api/folders/{folder['id']}", headers=headers)
    assert resp.status_code == 409


def test_folder_rbac_resolves_via_division_inheritance(client, db):
    user = make_user(db, email="folderdivision@example.com")
    department = Department(name="FolderDept9")
    db.add(department)
    db.flush()
    division = Division(name="DivA", department_id=department.id)
    db.add(division)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.uploader, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    resp = client.post("/api/folders", json={"name": "DivFolder", "division_id": str(division.id)}, headers=headers)
    assert resp.status_code == 200
