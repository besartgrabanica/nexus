"""One file in many folders (links), and files stored once by content."""
import hashlib
import io
import json
import os
import uuid

from app.models import AccessEvent, Department, Document, DocumentVersion, Grant, GrantRole

from tests.conftest import auth_headers, make_user


def _dept(db, name):
    department = Department(name=f"{name} {uuid.uuid4().hex[:6]}")
    db.add(department)
    db.flush()
    return department


def _user(db, department=None, role=None, *, can_download=True, **kwargs):
    user = make_user(db, email=f"l-{uuid.uuid4().hex[:10]}@example.com", **kwargs)
    if department is not None:
        db.add(Grant(user_id=user.id, role=role, department_id=department.id, can_download=can_download))
    db.commit()
    return user


def _folder(client, user, department, name):
    resp = client.post("/api/folders", json={"name": name, "department_id": str(department.id)}, headers=auth_headers(user))
    assert resp.status_code == 200, resp.text
    return resp.json()


def _upload(client, user, department, title, body=b"contract text", folder=None, filename="contract.txt", expect=200):
    metadata = {"title": title, "doc_type": "policy", "department_id": str(department.id)}
    if folder:
        metadata["folder_id"] = folder["id"]
    files = {"file": (filename, io.BytesIO(body), "text/plain")}
    resp = client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=auth_headers(user))
    assert resp.status_code == expect, resp.text
    return resp.json()


def _list(client, user, **params):
    return client.get("/api/documents", params=params, headers=auth_headers(user)).json()


def _link(client, user, doc, expect=200, **body):
    resp = client.post(f"/api/documents/{doc['id']}/links", json=body, headers=auth_headers(user))
    assert resp.status_code == expect, resp.text
    return resp.json()


def _status(client, user, method, url, **kwargs):
    return getattr(client, method)(url, headers=auth_headers(user), **kwargs).status_code


def _setup(client, db):
    legal, sales = _dept(db, "Legal"), _dept(db, "Sales")
    # Manager of Legal who may also add things in Sales.
    owner = _user(db, legal, GrantRole.manager)
    db.add(Grant(user_id=owner.id, role=GrantRole.author, department_id=sales.id))
    db.commit()
    doc = _upload(client, owner, legal, "Master agreement")
    deals = _folder(client, owner, sales, "Deals")
    return legal, sales, owner, doc, deals


def test_linked_document_appears_in_the_other_folder_with_capped_access(client, db):
    legal, sales, owner, doc, deals = _setup(client, db)
    sales_editor = _user(db, sales, GrantRole.editor)
    sales_reader = _user(db, sales, GrantRole.reader)
    version = f"/api/documents/{doc['id']}/versions/{doc['current_version_id']}"

    assert _status(client, sales_editor, "get", f"/api/documents/{doc['id']}") == 403
    link = _link(client, owner, doc, folder_id=deals["id"], max_role="reader", can_download=False)
    assert "Deals" in link["place"]

    listed = _list(client, sales_editor, folder_id=deals["id"])
    assert [(d["title"], d["link"]["max_role"], d["link"]["can_download"]) for d in listed] == [("Master agreement", "reader", False)]
    assert [d["link"] for d in _list(client, owner, department_id=str(legal.id))] == [None]  # at home it is no link
    assert [d["title"] for d in _list(client, sales_editor, department_id=str(sales.id), root_only=True)] == []

    # Editor in Sales, but the link passes on Reader and no download.
    assert _status(client, sales_editor, "get", f"/api/documents/{doc['id']}") == 200
    assert _status(client, sales_editor, "patch", f"/api/documents/{doc['id']}", json={"title": "x"}) == 403
    assert _status(client, sales_editor, "get", f"{version}/download") == 403
    assert _status(client, sales_editor, "get", f"{version}/text") == 200
    assert _status(client, sales_reader, "get", f"/api/documents/{doc['id']}") == 200
    assert [d["title"] for d in _list(client, sales_reader, q="Master")] == ["Master agreement"]

    # The home department raises what the link passes on.
    patched = client.patch(
        f"/api/documents/{doc['id']}/links/{link['id']}", json={"max_role": "editor", "can_download": True}, headers=auth_headers(owner)
    )
    assert patched.status_code == 200
    assert _status(client, sales_editor, "patch", f"/api/documents/{doc['id']}", json={"title": "Master agreement v2"}) == 200
    assert _status(client, sales_editor, "get", f"{version}/download") == 200
    assert _status(client, sales_reader, "patch", f"/api/documents/{doc['id']}", json={"title": "x"}) == 403  # still only a Reader there
    # Never more than Editor: sharing/managing stays with the home.
    assert _status(client, sales_editor, "post", f"/api/documents/{doc['id']}/shares", json={"user_id": str(sales_reader.id), "role": "reader"}) == 403
    assert _status(client, owner, "patch", f"/api/documents/{doc['id']}/links/{link['id']}", json={"max_role": "manager"}) == 422

    # Same document everywhere: one history.
    assert client.get(f"/api/documents/{doc['id']}", headers=auth_headers(owner)).json()["title"] == "Master agreement v2"

    # Removing the link ends the access at once.
    assert _status(client, owner, "delete", f"/api/documents/{doc['id']}/links/{link['id']}") == 204
    assert _status(client, sales_editor, "get", f"/api/documents/{doc['id']}") == 403
    assert _list(client, sales_editor, folder_id=deals["id"]) == []
    events = [e.event_type for e in db.query(AccessEvent).all()]
    assert {"link_created", "link_changed", "link_removed"} <= set(events)


def test_who_may_link_and_unlink(client, db):
    legal, sales, owner, doc, deals = _setup(client, db)
    legal_editor = _user(db, legal, GrantRole.editor)
    db.add(Grant(user_id=legal_editor.id, role=GrantRole.manager, department_id=sales.id))
    legal_only_manager = _user(db, legal, GrantRole.manager)
    sales_editor = _user(db, sales, GrantRole.editor)
    sales_author = _user(db, sales, GrantRole.author)
    db.commit()

    _link(client, legal_editor, doc, folder_id=deals["id"], expect=403)        # not a Manager of the document
    _link(client, legal_only_manager, doc, folder_id=deals["id"], expect=403)  # may not add things in Sales
    _link(client, owner, doc, department_id=str(legal.id), expect=400)         # it already lives there
    link = _link(client, owner, doc, folder_id=deals["id"])
    _link(client, owner, doc, folder_id=deals["id"], expect=409)
    root_link = _link(client, owner, doc, department_id=str(sales.id))
    assert "top level" in root_link["place"]
    assert [d["title"] for d in _list(client, sales_author, department_id=str(sales.id), root_only=True)] == ["Master agreement"]

    # Managers of the document see every place; others only places they can open.
    assert len(client.get(f"/api/documents/{doc['id']}/links", headers=auth_headers(owner)).json()) == 2
    assert _status(client, sales_author, "delete", f"/api/documents/{doc['id']}/links/{link['id']}") == 403
    # An Editor of the destination can take it out of their folder — the document itself stays.
    assert _status(client, sales_editor, "delete", f"/api/documents/{doc['id']}/links/{link['id']}") == 204
    assert _status(client, owner, "get", f"/api/documents/{doc['id']}") == 200
    assert _status(client, sales_editor, "delete", f"/api/documents/{doc['id']}") == 403


def test_link_into_restricted_folder_follows_that_folders_list(client, db):
    legal, sales, owner, doc, deals = _setup(client, db)
    sales_manager = _user(db, sales, GrantRole.manager)
    sales_reader = _user(db, sales, GrantRole.reader)
    listed = _user(db)
    _link(client, owner, doc, folder_id=deals["id"])
    assert _status(client, sales_reader, "get", f"/api/documents/{doc['id']}") == 200

    assert _status(client, sales_manager, "put", f"/api/access/folder/{deals['id']}/restricted", json={"restricted": True}) == 200
    client.post(f"/api/access/folder/{deals['id']}/grants", json={"user_id": str(listed.id), "role": "reader"}, headers=auth_headers(sales_manager))
    assert _status(client, sales_reader, "get", f"/api/documents/{doc['id']}") == 403
    assert _status(client, listed, "get", f"/api/documents/{doc['id']}") == 200
    assert [d["title"] for d in _list(client, listed)] == ["Master agreement"]


def test_deleting_at_home_removes_it_everywhere_and_links_survive_restore(client, db):
    legal, sales, owner, doc, deals = _setup(client, db)
    sales_reader = _user(db, sales, GrantRole.reader)
    _link(client, owner, doc, folder_id=deals["id"])

    assert _status(client, owner, "delete", f"/api/documents/{doc['id']}") == 204
    assert _list(client, sales_reader, folder_id=deals["id"]) == []
    assert _status(client, owner, "post", f"/api/documents/{doc['id']}/restore") == 200
    assert [d["title"] for d in _list(client, sales_reader, folder_id=deals["id"])] == ["Master agreement"]


def test_same_bytes_are_stored_once(client, db):
    legal, sales = _dept(db, "Legal"), _dept(db, "Sales")
    a = _user(db, legal, GrantRole.manager)
    b = _user(db, sales, GrantRole.manager)
    body = b"identical bytes " + uuid.uuid4().hex.encode()

    first = _upload(client, a, legal, "Copy in Legal", body=body, filename="Terms 2026.txt")
    second = _upload(client, b, sales, "Copy in Sales", body=body, filename="terms-final.TXT")
    v1 = db.get(DocumentVersion, first["current_version_id"])
    v2 = db.get(DocumentVersion, second["current_version_id"])

    assert v1.file_path == v2.file_path
    assert hashlib.sha256(body).hexdigest() in v1.file_path and v1.file_path.endswith(".txt")
    assert os.path.exists(v1.file_path)
    # Each keeps its own name for downloads.
    for user, doc, name in ((a, first, "Terms_2026.txt"), (b, second, "terms-final.TXT")):
        resp = client.get(f"/api/documents/{doc['id']}/versions/{doc['current_version_id']}/download", headers=auth_headers(user))
        assert resp.content == body
        assert name in resp.headers["content-disposition"]
    # Text extraction still recognises the type.
    from app.services.text_extraction import extract_text, is_extractable

    assert is_extractable(v1.file_path) and extract_text(v1.file_path).startswith("identical bytes")


def test_purge_removes_a_shared_file_only_with_its_last_user(client, db):
    from datetime import datetime, timedelta, timezone

    from app.scripts.purge_recycle_bin import run as purge_run

    department = _dept(db, "Archive")
    user = _user(db, department, GrantRole.manager)
    body = b"shared bytes " + uuid.uuid4().hex.encode()
    first = _upload(client, user, department, "First", body=body)
    second = _upload(client, user, department, "Second", body=body)
    path = db.get(DocumentVersion, first["current_version_id"]).file_path

    def _purge(doc):
        client.delete(f"/api/documents/{doc['id']}", headers=auth_headers(user))
        db.query(Document).filter(Document.id == doc["id"]).update({"purge_after": datetime.now(timezone.utc) - timedelta(days=1)})
        db.commit()
        purge_run(db)

    _purge(first)
    assert os.path.exists(path)  # "Second" still uses it
    assert client.get(f"/api/documents/{second['id']}/versions/{second['current_version_id']}/download", headers=auth_headers(user)).content == body
    _purge(second)
    assert not os.path.exists(path)


def test_duplicate_check_only_reveals_what_the_caller_can_see(client, db):
    legal, sales = _dept(db, "Legal"), _dept(db, "Sales")
    legal_manager = _user(db, legal, GrantRole.manager)
    legal_reader = _user(db, legal, GrantRole.reader)
    sales_manager = _user(db, sales, GrantRole.manager)
    body = b"nda template " + uuid.uuid4().hex.encode()
    doc = _upload(client, legal_manager, legal, "NDA template", body=body)
    checksum = hashlib.sha256(body).hexdigest()

    def _check(user, value=checksum):
        return client.post("/api/documents/check-duplicate", json={"checksum": value}, headers=auth_headers(user))

    found = _check(legal_manager).json()
    assert [(d["document_id"], d["title"], d["can_link"], d["is_current_version"]) for d in found] == [(doc["id"], "NDA template", True, True)]
    assert [d["can_link"] for d in _check(legal_reader).json()] == [False]
    assert _check(sales_manager).json() == []  # exists, but not for them to know
    assert _check(legal_manager, "0" * 64).json() == []
    assert _check(legal_manager, "abc").status_code == 422
