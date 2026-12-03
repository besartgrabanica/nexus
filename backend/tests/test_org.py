from app.models import Department, Division, Grant, GrantRole, Project, ProjectDepartment

from tests.conftest import auth_headers, make_user


def test_create_department_requires_superadmin(client, db):
    regular = make_user(db, email="reg@example.com")
    db.commit()
    resp = client.post("/api/departments", json={"name": "New Dept"}, headers=auth_headers(regular))
    assert resp.status_code == 403


def test_create_and_get_department(client, db):
    admin = make_user(db, email="orgadmin@example.com", superadmin=True)
    db.commit()

    resp = client.post("/api/departments", json={"name": "Marketing"}, headers=auth_headers(admin))
    assert resp.status_code == 200
    dept_id = resp.json()["id"]

    fetched = client.get(f"/api/departments/{dept_id}", headers=auth_headers(admin))
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Marketing"


def test_new_project_defaults_to_operations_department(client, db, operations_department):
    admin = make_user(db, email="projadmin@example.com", superadmin=True)
    db.commit()

    resp = client.post("/api/projects", json={"name": "EON"}, headers=auth_headers(admin))
    assert resp.status_code == 200
    assert str(operations_department.id) in resp.json()["department_ids"]


def test_project_can_link_multiple_departments(client, db):
    admin = make_user(db, email="multi@example.com", superadmin=True)
    dept_a = Department(name="DeptA")
    dept_b = Department(name="DeptB")
    db.add_all([dept_a, dept_b])
    db.commit()

    resp = client.post(
        "/api/projects",
        json={"name": "MultiDeptProject", "department_ids": [str(dept_a.id), str(dept_b.id)]},
        headers=auth_headers(admin),
    )
    assert resp.status_code == 200
    assert set(resp.json()["department_ids"]) == {str(dept_a.id), str(dept_b.id)}


def test_division_under_department_and_under_project(client, db):
    admin = make_user(db, email="divadmin@example.com", superadmin=True)
    department = Department(name="DivDept")
    project = Project(name="DivProject")
    db.add_all([department, project])
    db.commit()

    dept_div = client.post(
        "/api/divisions", json={"name": "DeptDiv", "department_id": str(department.id)}, headers=auth_headers(admin)
    )
    assert dept_div.status_code == 200

    proj_div = client.post(
        "/api/divisions", json={"name": "ProjDiv", "project_id": str(project.id)}, headers=auth_headers(admin)
    )
    assert proj_div.status_code == 200


def test_division_create_rejects_both_parents(client, db):
    admin = make_user(db, email="bothparents@example.com", superadmin=True)
    department = Department(name="BothDept")
    project = Project(name="BothProject")
    db.add_all([department, project])
    db.commit()

    resp = client.post(
        "/api/divisions",
        json={"name": "Bad", "department_id": str(department.id), "project_id": str(project.id)},
        headers=auth_headers(admin),
    )
    assert resp.status_code == 422


def test_delete_department_blocked_while_division_exists(client, db):
    admin = make_user(db, email="delblock@example.com", superadmin=True)
    department = Department(name="Blockable")
    db.add(department)
    db.flush()
    db.add(Division(name="Blocker", department_id=department.id))
    db.commit()

    resp = client.delete(f"/api/departments/{department.id}", headers=auth_headers(admin))
    assert resp.status_code == 409


def test_grant_admin_cannot_exceed_own_scope(client, db):
    scoped_admin = make_user(db, email="scoped2@example.com")
    other_user = make_user(db, email="othertarget@example.com")
    dept_a = Department(name="ScopeA")
    dept_b = Department(name="ScopeB")
    db.add_all([dept_a, dept_b])
    db.flush()
    db.add(Grant(user_id=scoped_admin.id, role=GrantRole.manager, department_id=dept_a.id))
    db.commit()

    # Admin of dept_a tries to grant access in dept_b — must fail.
    resp = client.post(
        "/api/grants",
        json={"user_id": str(other_user.id), "role": "viewer", "department_id": str(dept_b.id)},
        headers=auth_headers(scoped_admin),
    )
    assert resp.status_code == 403

    # But granting within their own scope works.
    resp2 = client.post(
        "/api/grants",
        json={"user_id": str(other_user.id), "role": "editor", "department_id": str(dept_a.id)},
        headers=auth_headers(scoped_admin),
    )
    assert resp2.status_code == 200


def test_grant_duplicate_scope_conflict(client, db):
    admin = make_user(db, email="dupadmin@example.com", superadmin=True)
    target = make_user(db, email="duptarget@example.com")
    department = Department(name="DupDept")
    db.add(department)
    db.commit()

    first = client.post(
        "/api/grants",
        json={"user_id": str(target.id), "role": "viewer", "department_id": str(department.id)},
        headers=auth_headers(admin),
    )
    assert first.status_code == 200

    second = client.post(
        "/api/grants",
        json={"user_id": str(target.id), "role": "editor", "department_id": str(department.id)},
        headers=auth_headers(admin),
    )
    assert second.status_code == 409
