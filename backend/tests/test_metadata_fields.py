import io
import json

from app.models import Department, Division, Grant, GrantRole

from tests.conftest import auth_headers, make_user


def _create_document(client, headers, department_id):
    metadata = {"title": "Meta Doc", "doc_type": "policy", "department_id": str(department_id)}
    files = {"file": ("test.txt", io.BytesIO(b"content"), "text/plain")}
    return client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=headers)


def test_admin_can_create_field_editor_cannot(client, db):
    admin = make_user(db, email="metaadmin@example.com")
    editor = make_user(db, email="metaeditor@example.com")
    department = Department(name="MetaDept1")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=admin.id, role=GrantRole.manager, department_id=department.id))
    db.add(Grant(user_id=editor.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    payload = {"department_id": str(department.id), "field_key": "expiry_date", "label": "Expiry Date", "field_type": "date"}
    ok = client.post("/api/metadata-fields", json=payload, headers=auth_headers(admin))
    assert ok.status_code == 200

    forbidden = client.post(
        "/api/metadata-fields",
        json={**payload, "field_key": "other_key"},
        headers=auth_headers(editor),
    )
    assert forbidden.status_code == 403


def test_division_inherits_department_field_definitions(client, db):
    admin = make_user(db, email="metadivadmin@example.com")
    department = Department(name="MetaDept2")
    db.add(department)
    db.flush()
    division = Division(name="MetaDiv", department_id=department.id)
    db.add(division)
    db.flush()
    db.add(Grant(user_id=admin.id, role=GrantRole.manager, department_id=department.id))
    db.commit()

    client.post(
        "/api/metadata-fields",
        json={"department_id": str(department.id), "field_key": "approver", "label": "Approver", "field_type": "text"},
        headers=auth_headers(admin),
    )

    resp = client.get(f"/api/metadata-fields?division_id={division.id}", headers=auth_headers(admin))
    assert resp.status_code == 200
    assert {f["field_key"] for f in resp.json()} == {"approver"}


def test_set_metadata_value_type_mismatch_returns_422(client, db):
    user = make_user(db, email="metatypeuser@example.com")
    department = Department(name="MetaDept3")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.manager, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    field = client.post(
        "/api/metadata-fields",
        json={"department_id": str(department.id), "field_key": "num_field", "label": "A Number", "field_type": "number"},
        headers=headers,
    ).json()

    created = _create_document(client, headers, department.id)
    doc_id = created.json()["id"]

    resp = client.put(
        f"/api/documents/{doc_id}/metadata",
        json=[{"field_definition_id": field["id"], "value": "not a number"}],
        headers=headers,
    )
    assert resp.status_code == 422


def test_set_and_get_metadata_value_round_trip(client, db):
    user = make_user(db, email="metaroundtrip@example.com")
    department = Department(name="MetaDept4")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.manager, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    field = client.post(
        "/api/metadata-fields",
        json={
            "department_id": str(department.id),
            "field_key": "risk_level",
            "label": "Risk Level",
            "field_type": "select",
            "select_options": ["low", "medium", "high"],
        },
        headers=headers,
    ).json()

    created = _create_document(client, headers, department.id)
    doc_id = created.json()["id"]

    put_resp = client.put(
        f"/api/documents/{doc_id}/metadata",
        json=[{"field_definition_id": field["id"], "value": "medium"}],
        headers=headers,
    )
    assert put_resp.status_code == 200

    get_resp = client.get(f"/api/documents/{doc_id}/metadata", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()[0]["value"] == "medium"


def test_select_value_not_in_options_rejected(client, db):
    user = make_user(db, email="metaselectuser@example.com")
    department = Department(name="MetaDept5")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.manager, department_id=department.id))
    db.commit()
    headers = auth_headers(user)

    field = client.post(
        "/api/metadata-fields",
        json={
            "department_id": str(department.id),
            "field_key": "risk_level2",
            "label": "Risk Level",
            "field_type": "select",
            "select_options": ["low", "medium", "high"],
        },
        headers=headers,
    ).json()

    created = _create_document(client, headers, department.id)
    doc_id = created.json()["id"]

    resp = client.put(
        f"/api/documents/{doc_id}/metadata",
        json=[{"field_definition_id": field["id"], "value": "extreme"}],
        headers=headers,
    )
    assert resp.status_code == 422
