"""Access on folders, documents and wiki pages: grants placed on an item
add to what comes down from the unit, a restricted item cuts that off, and
taking a copy is a right of its own."""
import io
import json
import uuid

from app.models import AccessEvent, Department, DocumentShare, Folder, Grant, GrantRole

from tests.conftest import auth_headers, make_user


def _dept(db, name=None):
    department = Department(name=name or f"Dept {uuid.uuid4().hex[:8]}")
    db.add(department)
    db.flush()
    return department


def _user(db, department=None, role=None, *, can_download=True, **kwargs):
    user = make_user(db, email=f"u-{uuid.uuid4().hex[:10]}@example.com", **kwargs)
    if department is not None:
        db.add(Grant(user_id=user.id, role=role, department_id=department.id, can_download=can_download))
    db.commit()
    return user


def _folder(client, user, department, name, parent=None):
    body = {"name": name, "department_id": str(department.id)}
    if parent:
        body["parent_folder_id"] = parent["id"]
    resp = client.post("/api/folders", json=body, headers=auth_headers(user))
    assert resp.status_code == 200, resp.text
    return resp.json()


def _upload(client, user, department, title, folder=None, expect=200):
    metadata = {"title": title, "doc_type": "policy", "department_id": str(department.id)}
    if folder:
        metadata["folder_id"] = folder["id"]
    files = {"file": ("f.txt", io.BytesIO(b"body of " + title.encode()), "text/plain")}
    resp = client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=auth_headers(user))
    assert resp.status_code == expect, resp.text
    return resp.json()


def _titles(client, user, **params):
    return {d["title"] for d in client.get("/api/documents", params=params, headers=auth_headers(user)).json()}


def _status(client, user, method, url, **kwargs):
    return getattr(client, method)(url, headers=auth_headers(user), **kwargs).status_code


def _grant(client, actor, kind, node_id, target, role, can_download=True, expect=200):
    resp = client.post(
        f"/api/access/{kind}/{node_id}/grants",
        json={"user_id": str(target.id), "role": role, "can_download": can_download},
        headers=auth_headers(actor),
    )
    assert resp.status_code == expect, resp.text
    return resp.json()


def _restrict(client, actor, kind, node_id, restricted=True, expect=200):
    resp = client.put(f"/api/access/{kind}/{node_id}/restricted", json={"restricted": restricted}, headers=auth_headers(actor))
    assert resp.status_code == expect, resp.text
    return resp.json()


# --- a grant on a folder ----------------------------------------------------


def test_folder_grant_opens_just_that_folder_to_an_outsider(client, db):
    department = _dept(db)
    manager = _user(db, department, GrantRole.manager)
    outsider = _user(db)
    contracts = _folder(client, manager, department, "Contracts")
    shared = _folder(client, manager, department, "Supplier A", parent=contracts)
    deeper = _folder(client, manager, department, "2026", parent=shared)
    private = _folder(client, manager, department, "Redundancies 2027")
    _upload(client, manager, department, "Top level memo")
    _upload(client, manager, department, "Contract list", folder=contracts)
    in_shared = _upload(client, manager, department, "Supplier A terms", folder=shared)
    in_deeper = _upload(client, manager, department, "Supplier A 2026 prices", folder=deeper)
    hidden = _upload(client, manager, department, "Redundancy plan", folder=private)

    assert _titles(client, outsider) == set()
    _grant(client, manager, "folder", shared["id"], outsider, "reader")

    assert _titles(client, outsider) == {"Supplier A terms", "Supplier A 2026 prices"}
    assert _status(client, outsider, "get", f"/api/documents/{in_shared['id']}") == 200
    assert _status(client, outsider, "get", f"/api/documents/{in_deeper['id']}") == 200
    assert _status(client, outsider, "get", f"/api/documents/{hidden['id']}") == 403
    folders = {f["name"] for f in client.get("/api/folders", headers=auth_headers(outsider)).json()}
    assert folders == {"Supplier A", "2026"}
    assert _status(client, outsider, "get", f"/api/folders/{contracts['id']}") == 403
    # The names of the folders above what was shared stay hidden.
    trail = client.get(f"/api/folders/{deeper['id']}/breadcrumb", headers=auth_headers(outsider)).json()
    assert [t["name"] for t in trail] == ["Supplier A", "2026"]
    # Reader on the folder: reading only.
    _upload(client, outsider, department, "Nope", folder=shared, expect=403)
    assert _titles(client, outsider, q="Redundancy") == set()
    search = client.get("/api/documents/search", params={"q": "Redundancy"}, headers=auth_headers(outsider)).json()
    assert search == []

    shared_items = client.get("/api/access/shared-with-me", headers=auth_headers(outsider)).json()
    assert [(i["kind"], i["name"], i["role"]) for i in shared_items] == [("folder", "Supplier A", "reader")]


def test_folder_grant_adds_to_the_unit_role_never_lowers_it(client, db):
    department = _dept(db)
    manager = _user(db, department, GrantRole.manager)
    editor = _user(db, department, GrantRole.editor)
    reader = _user(db, department, GrantRole.reader)
    folder = _folder(client, manager, department, "Drafts")
    doc = _upload(client, manager, department, "Draft", folder=folder)

    _grant(client, manager, "folder", folder["id"], editor, "reader")  # lower than what they have
    _grant(client, manager, "folder", folder["id"], reader, "author")  # higher than what they have
    assert _status(client, editor, "patch", f"/api/documents/{doc['id']}", json={"title": "Draft 2"}) == 200
    _upload(client, reader, department, "Reader's own", folder=folder)
    _upload(client, reader, department, "Not at top level", expect=403)


# --- restricting ------------------------------------------------------------


def test_restricted_folder_shuts_out_everyone_not_listed(client, db):
    department = _dept(db)
    manager = _user(db, department, GrantRole.manager)
    other_manager = _user(db, department, GrantRole.manager)
    reader = _user(db, department, GrantRole.reader)
    listed = _user(db, department, GrantRole.reader)
    auditor = _user(db, auditor=True)
    administrator = _user(db, superadmin=True)
    hr = _folder(client, manager, department, "Personnel files")
    sub = _folder(client, manager, department, "Warnings", parent=hr)
    doc = _upload(client, manager, department, "Warning letter", folder=sub)
    _upload(client, manager, department, "Canteen menu")

    _grant(client, manager, "folder", hr["id"], listed, "editor")
    out = _restrict(client, manager, "folder", hr["id"])
    assert out["restricted"] is True
    # The person who restricted it stays in, as a Manager, by a grant of their own.
    assert out["my_role"] == "manager"
    assert str(manager.id) in {g["user_id"] for g in out["grants"]}

    for shut_out in (reader, other_manager):
        assert _status(client, shut_out, "get", f"/api/documents/{doc['id']}") == 403
        assert _status(client, shut_out, "get", f"/api/folders/{sub['id']}") == 403
        assert _titles(client, shut_out) == {"Canteen menu"}
        assert {f["name"] for f in client.get("/api/folders", headers=auth_headers(shut_out)).json()} == set()
        _upload(client, shut_out, department, "Sneak", folder=sub, expect=403)
        version = f"/api/documents/{doc['id']}/versions/{doc['current_version_id']}"
        assert _status(client, shut_out, "get", f"{version}/download") == 403
        assert _status(client, shut_out, "get", f"{version}/text") == 403
    assert _status(client, other_manager, "put", f"/api/access/folder/{hr['id']}/restricted", json={"restricted": False}) == 403

    assert _titles(client, listed) == {"Canteen menu", "Warning letter"}
    assert _status(client, listed, "patch", f"/api/documents/{doc['id']}", json={"title": "Warning letter (final)"}) == 200
    assert "Warning letter (final)" in _titles(client, manager)
    assert "Warning letter (final)" in _titles(client, auditor)  # Auditors read restricted items too
    # An Administrator can manage who is listed, and still can't open it.
    assert _status(client, administrator, "get", f"/api/documents/{doc['id']}") == 403
    _grant(client, administrator, "folder", hr["id"], other_manager, "reader")
    assert _status(client, other_manager, "get", f"/api/documents/{doc['id']}") == 200

    _restrict(client, manager, "folder", hr["id"], restricted=False)
    assert _status(client, reader, "get", f"/api/documents/{doc['id']}") == 200
    events = [e.event_type for e in db.query(AccessEvent).order_by(AccessEvent.created_at).all()]
    assert events.count("item_restricted") == 1 and events.count("item_unrestricted") == 1


def test_restricted_subfolder_inside_a_shared_folder(client, db):
    department = _dept(db)
    manager = _user(db, department, GrantRole.manager)
    guest = _user(db)
    project = _folder(client, manager, department, "Project X")
    budget = _folder(client, manager, department, "Budget", parent=project)
    _upload(client, manager, department, "Plan", folder=project)
    _upload(client, manager, department, "Costs", folder=budget)
    _grant(client, manager, "folder", project["id"], guest, "reader")
    assert _titles(client, guest) == {"Plan", "Costs"}

    _restrict(client, manager, "folder", budget["id"])
    assert _titles(client, guest) == {"Plan"}
    assert _titles(client, manager) == {"Plan", "Costs"}


def test_restricted_document(client, db):
    department = _dept(db)
    manager = _user(db, department, GrantRole.manager)
    editor = _user(db, department, GrantRole.editor)
    chosen = _user(db)
    doc = _upload(client, manager, department, "Salary review")
    _upload(client, manager, department, "Holiday rota")

    assert _restrict(client, editor, "document", doc["id"], expect=403)
    _restrict(client, manager, "document", doc["id"])
    _grant(client, manager, "document", doc["id"], chosen, "reader")

    assert _titles(client, editor) == {"Holiday rota"}
    assert _status(client, editor, "get", f"/api/documents/{doc['id']}") == 403
    assert _titles(client, chosen) == {"Salary review"}
    assert _titles(client, manager) == {"Salary review", "Holiday rota"}
    assert client.get(f"/api/documents/{doc['id']}", headers=auth_headers(manager)).json()["restricted"] is True
    # The grant made through this API is an ordinary document share.
    assert db.query(DocumentShare).filter(DocumentShare.document_id == doc["id"], DocumentShare.user_id == chosen.id).count() == 1


def test_only_a_manager_of_the_item_changes_its_access(client, db):
    department = _dept(db)
    manager = _user(db, department, GrantRole.manager)
    editor = _user(db, department, GrantRole.editor)
    someone = _user(db)
    folder = _folder(client, manager, department, "Board")

    _grant(client, editor, "folder", folder["id"], someone, "reader", expect=403)
    _restrict(client, editor, "folder", folder["id"], expect=403)
    assert _status(client, someone, "get", f"/api/access/folder/{folder['id']}") == 403
    view = client.get(f"/api/access/folder/{folder['id']}", headers=auth_headers(editor)).json()
    assert (view["my_role"], view["can_manage"], view["inherits_from"]) == ("editor", False, f'department "{department.name}"')

    # Manager of just this folder (not of the unit) manages just this folder.
    out = _grant(client, manager, "folder", folder["id"], someone, "manager")
    grant_id = [g for g in out["grants"] if g["user_id"] == str(someone.id)][0]["id"]
    _grant(client, someone, "folder", folder["id"], editor, "manager")
    _grant(client, someone, "folder", folder["id"], editor, "manager", expect=409)
    assert _status(client, someone, "post", "/api/grants", json={"user_id": str(editor.id), "role": "manager", "department_id": str(department.id)}) == 403

    changed = client.patch(
        f"/api/access/folder/{folder['id']}/grants/{grant_id}", json={"role": "reader", "can_download": False}, headers=auth_headers(manager)
    ).json()
    assert [(g["role"], g["can_download"]) for g in changed["grants"] if g["id"] == grant_id] == [("reader", False)]
    removed = client.delete(f"/api/access/folder/{folder['id']}/grants/{grant_id}", headers=auth_headers(manager)).json()
    assert grant_id not in {g["id"] for g in removed["grants"]}
    assert _status(client, someone, "get", f"/api/folders/{folder['id']}") == 403
    summaries = [e.summary for e in db.query(AccessEvent).all()]
    assert f'{someone.email} on folder "Board": manager → reader (no download)' in summaries


# --- the download right -----------------------------------------------------


def test_reading_without_the_download_right(client, db):
    department = _dept(db)
    manager = _user(db, department, GrantRole.manager)
    reader = _user(db, department, GrantRole.reader, can_download=False)
    editor = _user(db, department, GrantRole.editor, can_download=False)
    doc = _upload(client, manager, department, "Price list")
    version = f"/api/documents/{doc['id']}/versions/{doc['current_version_id']}"

    for user in (reader, editor):
        assert _status(client, user, "get", f"/api/documents/{doc['id']}") == 200
        assert _status(client, user, "get", f"{version}/text") == 200
        resp = client.get(f"{version}/download", headers=auth_headers(user))
        assert resp.status_code == 403
        assert resp.json()["detail"]["code"] == "download_not_allowed"
        assert _status(client, user, "get", f"{version}/content") == 403
        view = client.get(f"/api/access/document/{doc['id']}", headers=auth_headers(user)).json()
        assert view["my_can_download"] is False
    # Not being allowed a copy doesn't stop an Editor from editing.
    assert _status(client, editor, "patch", f"/api/documents/{doc['id']}", json={"title": "Price list 2026"}) == 200
    assert client.get(f"{version}/download", headers=auth_headers(manager)).content == b"body of Price list"

    # A grant that carries the right adds it.
    _grant(client, manager, "document", doc["id"], reader, "reader", can_download=True)
    assert _status(client, reader, "get", f"{version}/download") == 200
    assert _status(client, editor, "get", f"{version}/download") == 403


def test_online_editor_is_told_to_block_export_for_people_without_download(client, db):
    department = _dept(db)
    manager = _user(db, department, GrantRole.manager)
    editor = _user(db, department, GrantRole.editor, can_download=False)
    doc = _upload(client, manager, department, "Offer")

    def _file_info(user):
        session = client.post(f"/api/documents/{doc['id']}/collabora/session", headers=auth_headers(user))
        assert session.status_code == 200, session.text
        token = session.json()["iframe_src"].rsplit("access_token=", 1)[1]
        return client.get(f"/wopi/files/{doc['id']}", params={"access_token": token}).json()

    limited = _file_info(editor)
    assert limited["UserCanWrite"] is True
    assert limited["DisableExport"] is True and limited["DisablePrint"] is True and limited["DisableCopy"] is True
    assert editor.email in limited["WatermarkText"]
    assert "DisableExport" not in _file_info(manager)


def test_unit_grant_download_right_can_be_changed(client, db):
    department = _dept(db)
    manager = _user(db, department, GrantRole.manager)
    reader = _user(db, department, GrantRole.reader)
    doc = _upload(client, manager, department, "Handbook")
    download = f"/api/documents/{doc['id']}/versions/{doc['current_version_id']}/download"
    grant = db.query(Grant).filter(Grant.user_id == reader.id).one()

    assert _status(client, reader, "get", download) == 200
    resp = client.patch(f"/api/grants/{grant.id}", json={"can_download": False}, headers=auth_headers(manager))
    assert resp.status_code == 200 and resp.json()["can_download"] is False
    assert _status(client, reader, "get", download) == 403
    assert _status(client, reader, "patch", f"/api/grants/{grant.id}", json={"can_download": True}) == 403


# --- wiki pages -------------------------------------------------------------


def _page(client, user, department, title, parent=None, expect=200, content="text"):
    body = {"title": title, "content": content, "department_id": str(department.id)}
    if parent:
        body["parent_page_id"] = parent["id"]
    resp = client.post("/api/wiki/pages", json=body, headers=auth_headers(user))
    assert resp.status_code == expect, resp.text
    return resp.json()


def _page_titles(client, user):
    return {p["title"] for p in client.get("/api/wiki/pages", headers=auth_headers(user)).json()}


def test_wiki_page_grant_and_restriction(client, db):
    department = _dept(db)
    manager = _user(db, department, GrantRole.manager)
    reader = _user(db, department, GrantRole.reader)
    guest = _user(db)
    handbook = _page(client, manager, department, "Handbook")
    pay = _page(client, manager, department, "Pay bands", parent=handbook, content="confidential_band_token")
    detail = _page(client, manager, department, "Band C", parent=pay)
    _page(client, manager, department, "Office map")

    # Shared sub-tree for someone outside the unit.
    _grant(client, manager, "page", pay["id"], guest, "author")
    assert _page_titles(client, guest) == {"Pay bands", "Band C"}
    fetched = client.get(f"/api/wiki/pages/{detail['id']}", headers=auth_headers(guest)).json()
    assert [b["title"] for b in fetched["breadcrumb"]] == ["Pay bands", "Band C"]  # "Handbook" stays hidden
    assert _status(client, guest, "get", f"/api/wiki/pages/{handbook['id']}") == 403
    _page(client, guest, department, "Guest note", parent=pay)
    _page(client, guest, department, "Not here", parent=handbook, expect=403)
    _page(client, guest, department, "Nor at the top", expect=403)

    # Restricting the page shuts out the unit's own readers, sub-pages included.
    _restrict(client, manager, "page", pay["id"])
    assert _page_titles(client, reader) == {"Handbook", "Office map"}
    assert _status(client, reader, "get", f"/api/wiki/pages/{detail['id']}") == 403
    hits = client.get("/api/wiki/search", params={"q": "confidential_band_token"}, headers=auth_headers(reader)).json()
    assert hits == []
    assert {"Pay bands", "Band C", "Guest note"} <= _page_titles(client, guest)
    assert {"Pay bands", "Band C"} <= _page_titles(client, manager)
    assert client.get(f"/api/wiki/pages/{pay['id']}", headers=auth_headers(manager)).json()["restricted"] is True
    shared_items = client.get("/api/access/shared-with-me", headers=auth_headers(guest)).json()
    assert [(i["kind"], i["name"], i["role"]) for i in shared_items] == [("page", "Pay bands", "author")]


def test_tree_filters_are_cheap_when_nothing_is_restricted(client, db):
    """No restrictions and no item-level grants anywhere: listing must not
    load the folder tree (the common case stays a plain unit filter)."""
    from app.core import permissions

    department = _dept(db)
    manager = _user(db, department, GrantRole.manager)
    folder = _folder(client, manager, department, "Plain")
    _upload(client, manager, department, "Plain doc", folder=folder)
    db.query(Folder).update({"restricted": False})
    db.query(Grant).filter(Grant.folder_id.isnot(None)).delete()
    db.commit()

    denied, extra = permissions._tree_exceptions(
        db, manager, set(), ({department.id: 4}, {}, {}), Folder, Folder.parent_folder_id, Grant.folder_id, 1
    )
    assert (denied, extra) == (set(), set())
    assert _titles(client, manager) == {"Plain doc"}


def test_watchers_who_lost_access_are_not_notified(client, db, caplog):
    import logging

    department = _dept(db)
    manager = _user(db, department, GrantRole.manager)
    watcher = _user(db, department, GrantRole.reader)
    folder = _folder(client, manager, department, "Watched")
    assert client.post("/api/subscriptions", json={"folder_id": folder["id"]}, headers=auth_headers(watcher)).status_code in (200, 201)

    with caplog.at_level(logging.INFO):
        _upload(client, manager, department, "Visible news", folder=folder)
    assert watcher.email in caplog.text

    _restrict(client, manager, "folder", folder["id"])
    caplog.clear()
    with caplog.at_level(logging.INFO):
        _upload(client, manager, department, "Secret news", folder=folder)
    assert watcher.email not in caplog.text and "Secret news" not in caplog.text


def test_administrator_directory_lists_names_only(client, db):
    department = _dept(db)
    manager = _user(db, department, GrantRole.manager)
    folder = _folder(client, manager, department, "Payroll")
    _restrict(client, manager, "folder", folder["id"])
    doc = _upload(client, manager, department, "Salary list", folder=folder)
    admin = make_user(db, email=f"dir-admin-{uuid.uuid4().hex[:6]}@example.com", superadmin=True)

    top = client.get(f"/api/access/directory?department_id={department.id}", headers=auth_headers(admin)).json()
    assert [(e["kind"], e["name"], e["restricted"], e["has_children"]) for e in top] == [("folder", "Payroll", True, True)]
    inside = client.get(f"/api/access/directory?folder_id={folder['id']}", headers=auth_headers(admin)).json()
    assert [(e["kind"], e["name"]) for e in inside] == [("document", "Salary list")]
    # Finding it is not opening it.
    assert client.get(f"/api/documents/{doc['id']}", headers=auth_headers(admin)).status_code == 403
    assert client.get(f"/api/access/directory?department_id={department.id}", headers=auth_headers(manager)).status_code == 403
    assert client.get("/api/access/directory", headers=auth_headers(admin)).status_code == 400
