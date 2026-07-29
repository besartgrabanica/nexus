import io
import json
import uuid

from app.models import Department, Document, DocumentVersion, Grant, GrantRole

from tests.conftest import auth_headers, make_user


def _document_with_extracted_content(db, department_id, *, title, content_text, extraction_status="done"):
    document = Document(title=title, doc_type="policy", department_id=department_id)
    db.add(document)
    db.flush()
    version = DocumentVersion(
        id=uuid.uuid4(),
        document_id=document.id,
        version_number=1,
        file_path="/dev/null",
        mime_type="text/plain",
        checksum="x" * 64,
        size_bytes=len(content_text or ""),
        created_by="seed@example.com",
        content_text=content_text,
        extraction_status=extraction_status,
    )
    db.add(version)
    db.flush()
    document.current_version_id = version.id
    db.commit()
    return document


def test_search_matches_content_not_just_title(client, db):
    user = make_user(db, email="searcher@example.com")
    department = Department(name="SearchDept1")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.viewer, department_id=department.id))
    db.commit()

    _document_with_extracted_content(
        db, department.id, title="Unrelated Title", content_text="this file discusses quarterly compliance audits"
    )
    db.commit()

    resp = client.get("/api/documents/search?q=compliance+audits", headers=auth_headers(user))
    assert resp.status_code == 200
    titles = {d["title"] for d in resp.json()}
    assert "Unrelated Title" in titles


def test_search_no_match_returns_empty(client, db):
    user = make_user(db, email="searcher2@example.com")
    department = Department(name="SearchDept2")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.viewer, department_id=department.id))
    db.commit()

    _document_with_extracted_content(db, department.id, title="Doc", content_text="nothing relevant here")
    db.commit()

    resp = client.get("/api/documents/search?q=zephyr_nonexistent_term", headers=auth_headers(user))
    assert resp.status_code == 200
    assert resp.json() == []


def test_search_is_rbac_filtered(client, db):
    user = make_user(db, email="searcher3@example.com")
    visible_dept = Department(name="SearchDeptVisible")
    hidden_dept = Department(name="SearchDeptHidden")
    db.add_all([visible_dept, hidden_dept])
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.viewer, department_id=visible_dept.id))
    db.commit()

    _document_with_extracted_content(db, visible_dept.id, title="Visible Match", content_text="unique_search_token")
    _document_with_extracted_content(db, hidden_dept.id, title="Hidden Match", content_text="unique_search_token")
    db.commit()

    resp = client.get("/api/documents/search?q=unique_search_token", headers=auth_headers(user))
    titles = {d["title"] for d in resp.json()}
    assert "Visible Match" in titles
    assert "Hidden Match" not in titles


def test_upload_with_unextractable_or_corrupt_file_still_succeeds(client, db):
    # Extraction happens in a background task after the response is sent — a
    # corrupt/unsupported file must never fail the upload request itself.
    user = make_user(db, email="uploader-corrupt@example.com")
    department = Department(name="SearchDept4")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.uploader, department_id=department.id))
    db.commit()

    metadata = {"title": "Broken PDF", "doc_type": "policy", "department_id": str(department.id)}
    files = {"file": ("broken.pdf", io.BytesIO(b"not a real pdf"), "application/pdf")}
    resp = client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=auth_headers(user))
    assert resp.status_code == 200
