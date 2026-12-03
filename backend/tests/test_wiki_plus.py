"""Wiki comments, labels, templates, watching, PDF export, embedded files and
child pages — each with the access rules it has to respect."""
import io
import json
import uuid

import pytest
from pypdf import PdfReader

from app.models import Department, Grant, GrantRole, WikiPage, WikiPageLink, WikiPageWatch
from app.services.wiki_indexing import extract_embeds, extract_link_targets

from tests.conftest import auth_headers, make_user


def _dept(db, name=None):
    department = Department(name=name or f"WikiPlus {uuid.uuid4().hex[:8]}")
    db.add(department)
    db.flush()
    return department


def _user(db, department=None, role=None, *, can_download=True, **kwargs):
    user = make_user(db, email=f"wp-{uuid.uuid4().hex[:10]}@example.com", **kwargs)
    if department is not None:
        db.add(Grant(user_id=user.id, role=role, department_id=department.id, can_download=can_download))
    db.commit()
    return user


def _page(client, user, department, title="Page", content="text", parent=None, expect=200, **extra):
    body = {"title": title, "content": content, "department_id": str(department.id), **extra}
    if parent:
        body["parent_page_id"] = parent["id"]
    resp = client.post("/api/wiki/pages", json=body, headers=auth_headers(user))
    assert resp.status_code == expect, resp.text
    return resp.json()


def _save(client, user, page, **changes):
    current = client.get(f"/api/wiki/pages/{page['id']}", headers=auth_headers(user)).json()
    body = {"title": current["title"], "content": current["content"], "base_revision": current["revision_number"], **changes}
    return client.put(f"/api/wiki/pages/{page['id']}", json=body, headers=auth_headers(user))


def _call(client, user, method, url, **kwargs):
    return getattr(client, method)(url, headers=auth_headers(user), **kwargs)


def _status(client, user, method, url, **kwargs):
    return _call(client, user, method, url, **kwargs).status_code


def _restrict(client, actor, page):
    resp = client.put(f"/api/access/page/{page['id']}/restricted", json={"restricted": True}, headers=auth_headers(actor))
    assert resp.status_code == 200, resp.text


def _upload(client, user, department, title, body=b"file body"):
    metadata = {"title": title, "doc_type": "policy", "department_id": str(department.id)}
    files = {"file": ("f.txt", io.BytesIO(body), "text/plain")}
    resp = client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=auth_headers(user))
    assert resp.status_code == 200, resp.text
    return resp.json()


def _comment(client, user, page, body="A comment", expect=200, **extra):
    resp = client.post(f"/api/wiki/pages/{page['id']}/comments", json={"body": body, **extra}, headers=auth_headers(user))
    assert resp.status_code == expect, resp.text
    return resp.json()


def _threads(client, user, page, **params):
    resp = client.get(f"/api/wiki/pages/{page['id']}/comments", params=params, headers=auth_headers(user))
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.fixture()
def sent(monkeypatch):
    """Collects (to, subject, body) of every watch notification instead of sending it."""
    outbox = []
    monkeypatch.setattr("app.services.wiki_watch.send_subscription_email", lambda to, subject, body: outbox.append((to, subject, body)))
    return outbox


# --- comments ---------------------------------------------------------------


def test_readers_comment_and_reply_in_one_level_threads(client, db):
    department = _dept(db)
    editor = _user(db, department, GrantRole.editor)
    reader = _user(db, department, GrantRole.reader)
    other = _user(db, department, GrantRole.reader)
    page = _page(client, editor, department)

    thread = _comment(client, reader, page, "  Is this still right?  ", anchor_text="  the second step ")
    assert (thread["body"], thread["anchor_text"]) == ("Is this still right?", "the second step")
    assert thread["author_name"] == "Test User" and thread["author_id"] == str(reader.id)
    assert (thread["resolved"], thread["replies"], thread["deleted"], thread["edited_at"]) == (False, [], False, None)
    assert (thread["can_edit"], thread["can_delete"], thread["can_resolve"]) == (True, True, True)

    reply = _comment(client, other, page, "Yes, checked today", parent_comment_id=thread["id"])
    assert reply["id"] == thread["id"]  # the thread comes back
    first_reply = reply["replies"][0]
    assert (first_reply["body"], first_reply["parent_comment_id"]) == ("Yes, checked today", thread["id"])
    # A reply to a reply joins the same thread; an anchor only belongs to the thread itself.
    nested = _comment(client, editor, page, "Thanks", parent_comment_id=first_reply["id"], anchor_text="ignored")
    assert [r["body"] for r in nested["replies"]] == ["Yes, checked today", "Thanks"]
    assert {r["parent_comment_id"] for r in nested["replies"]} == {thread["id"]}

    listed = _threads(client, other, page)
    assert len(listed) == 1 and len(listed[0]["replies"]) == 2
    # Seen by someone else: not theirs to edit, delete or resolve.
    assert (listed[0]["can_edit"], listed[0]["can_delete"], listed[0]["can_resolve"]) == (False, False, False)
    assert [r["can_edit"] for r in listed[0]["replies"]] == [True, False]

    assert _status(client, reader, "post", f"/api/wiki/pages/{page['id']}/comments", json={"body": "   "}) == 422
    assert _status(client, reader, "post", f"/api/wiki/pages/{page['id']}/comments", json={"body": "x", "parent_comment_id": str(uuid.uuid4())}) == 404


def test_comment_edit_delete_and_resolve_rules(client, db):
    department = _dept(db)
    editor = _user(db, department, GrantRole.editor)
    author = _user(db, department, GrantRole.author)  # Author of the unit, but not of this page
    reader = _user(db, department, GrantRole.reader)
    other = _user(db, department, GrantRole.reader)
    page = _page(client, editor, department)
    base = f"/api/wiki/pages/{page['id']}/comments"

    thread = _comment(client, reader, page, "First")
    _comment(client, other, page, "A reply", parent_comment_id=thread["id"])
    reply_id = _threads(client, reader, page)[0]["replies"][0]["id"]

    # Editing: your own only — not even an Editor rewrites someone else's words.
    edited = _call(client, reader, "patch", f"{base}/{thread['id']}", json={"body": "First (edited)"})
    assert edited.status_code == 200 and edited.json()["body"] == "First (edited)" and edited.json()["edited_at"] is not None
    assert _status(client, other, "patch", f"{base}/{thread['id']}", json={"body": "hijack"}) == 403
    assert _status(client, editor, "patch", f"{base}/{thread['id']}", json={"body": "hijack"}) == 403

    # Resolving: the thread's author or an Editor of the page.
    assert _status(client, other, "post", f"{base}/{thread['id']}/resolve") == 403
    assert _status(client, author, "post", f"{base}/{thread['id']}/resolve") == 403
    assert _status(client, reader, "post", f"{base}/{reply_id}/resolve") == 400  # a reply is not a thread
    resolved = _call(client, reader, "post", f"{base}/{thread['id']}/resolve").json()
    assert resolved["resolved"] is True and resolved["resolved_by"] == reader.email and resolved["resolved_at"]
    assert [t["id"] for t in _threads(client, reader, page, state="resolved")] == [thread["id"]]
    assert _threads(client, reader, page, state="open") == []
    reopened = _call(client, editor, "post", f"{base}/{thread['id']}/reopen").json()
    assert (reopened["resolved"], reopened["resolved_by"], reopened["resolved_at"]) == (False, None, None)

    # Deleting: your own, or any as an Editor. A removed comment keeps its replies in place.
    assert _status(client, other, "delete", f"{base}/{thread['id']}") == 403
    assert _status(client, author, "delete", f"{base}/{thread['id']}") == 403
    assert _status(client, editor, "delete", f"{base}/{thread['id']}") == 204
    placeholder = _threads(client, reader, page)[0]
    assert (placeholder["deleted"], placeholder["body"], placeholder["author_name"], placeholder["author_id"]) == (True, "", None, None)
    assert [r["body"] for r in placeholder["replies"]] == ["A reply"]
    assert _status(client, reader, "patch", f"{base}/{thread['id']}", json={"body": "back"}) == 404
    assert _status(client, reader, "post", base, json={"body": "late", "parent_comment_id": thread["id"]}) == 404
    # Once its last reply goes too, nothing is left to show.
    assert _status(client, other, "delete", f"{base}/{reply_id}") == 204
    assert _threads(client, reader, page) == []

    # A comment id from another page is not found here.
    elsewhere = _page(client, editor, department, "Elsewhere")
    foreign = _comment(client, reader, elsewhere, "Other page")
    assert _status(client, reader, "delete", f"{base}/{foreign['id']}") == 404


def test_author_is_editor_of_comments_on_their_own_page(client, db):
    department = _dept(db)
    author = _user(db, department, GrantRole.author)
    reader = _user(db, department, GrantRole.reader)
    mine = _page(client, author, department, "Mine")
    thread = _comment(client, reader, mine, "On the author's page")
    base = f"/api/wiki/pages/{mine['id']}/comments"
    assert _status(client, author, "post", f"{base}/{thread['id']}/resolve") == 200
    assert _status(client, author, "delete", f"{base}/{thread['id']}") == 204


def test_comments_follow_page_access(client, db):
    department = _dept(db)
    manager = _user(db, department, GrantRole.manager)
    reader = _user(db, department, GrantRole.reader)
    outsider = _user(db)
    administrator = _user(db, superadmin=True)
    auditor = _user(db, auditor=True)
    page = _page(client, manager, department, "Pay review")
    thread = _comment(client, manager, page, "confidential remark")
    base = f"/api/wiki/pages/{page['id']}/comments"

    for nobody in (outsider, administrator):  # an Administrator without a unit role sees nothing
        assert _status(client, nobody, "get", base) == 403
        assert _status(client, nobody, "post", base, json={"body": "hello"}) == 403
        assert _status(client, nobody, "delete", f"{base}/{thread['id']}") == 403
        assert _status(client, nobody, "post", f"{base}/{thread['id']}/resolve") == 403

    # An Auditor reads the comments but, changing nothing, writes none.
    seen = _threads(client, auditor, page)
    assert [t["body"] for t in seen] == ["confidential remark"]
    assert (seen[0]["can_edit"], seen[0]["can_delete"], seen[0]["can_resolve"]) == (False, False, False)
    assert _status(client, auditor, "post", base, json={"body": "audit note"}) == 403
    assert _status(client, auditor, "post", f"{base}/{thread['id']}/resolve") == 403
    assert _status(client, auditor, "delete", f"{base}/{thread['id']}") == 403
    # ...unless a unit has made them a contributor like anyone else.
    db.add(Grant(user_id=auditor.id, role=GrantRole.author, department_id=department.id))
    db.commit()
    assert _status(client, auditor, "post", base, json={"body": "as an author"}) == 200

    # Restricting the page shuts the unit's readers out of its comments too.
    assert _status(client, reader, "get", base) == 200
    _restrict(client, manager, page)
    assert _status(client, reader, "get", base) == 403
    assert _status(client, reader, "post", base, json={"body": "still here?"}) == 403

    # No commenting on a deleted page.
    gone = _page(client, manager, department, "Gone")
    assert _status(client, manager, "delete", f"/api/wiki/pages/{gone['id']}") == 204
    assert _status(client, manager, "post", f"/api/wiki/pages/{gone['id']}/comments", json={"body": "x"}) == 409


# --- labels -----------------------------------------------------------------


def test_labels_are_normalized_and_set_by_whoever_can_edit(client, db):
    department = _dept(db)
    editor = _user(db, department, GrantRole.editor)
    author = _user(db, department, GrantRole.author)
    reader = _user(db, department, GrantRole.reader)
    page = _page(client, editor, department, "Handbook")
    assert page["labels"] == []
    url = f"/api/wiki/pages/{page['id']}/labels"

    resp = _call(client, editor, "put", url, json={"labels": ["  HR ", "hr", "On   Boarding", "", "Policy"]})
    assert resp.status_code == 200
    out = resp.json()
    assert out["labels"] == ["hr", "on boarding", "policy"]
    # Labelling is not an edit of the page.
    assert (out["revision_number"], out["updated_at"]) == (page["revision_number"], page["updated_at"])
    assert client.get(f"/api/wiki/pages/{page['id']}", headers=auth_headers(reader)).json()["labels"] == ["hr", "on boarding", "policy"]

    assert _status(client, reader, "put", url, json={"labels": ["x"]}) == 403
    assert _status(client, author, "put", url, json={"labels": ["x"]}) == 403  # not their page
    own = _page(client, author, department, "Author's page")
    assert _call(client, author, "put", f"/api/wiki/pages/{own['id']}/labels", json={"labels": ["Draft"]}).json()["labels"] == ["draft"]

    assert _status(client, editor, "put", url, json={"labels": ["x" * 51]}) == 422
    assert _status(client, editor, "put", url, json={"labels": ["y" * 50]}) == 200
    assert _status(client, editor, "put", url, json={"labels": [f"label {i}" for i in range(21)]}) == 422
    assert _status(client, editor, "put", url, json={"labels": [f"label {i}" for i in range(20)]}) == 200
    assert _call(client, editor, "put", url, json={"labels": []}).json()["labels"] == []


def test_label_list_filter_and_search_only_count_readable_pages(client, db):
    department = _dept(db)
    manager = _user(db, department, GrantRole.manager)
    reader = _user(db, department, GrantRole.reader)
    outsider = _user(db)
    administrator = _user(db, superadmin=True)
    auditor = _user(db, auditor=True)
    tag, secret_tag = f"tag-{uuid.uuid4().hex[:8]}", f"secret-{uuid.uuid4().hex[:8]}"
    open_page = _page(client, manager, department, "Open page")
    hidden = _page(client, manager, department, "Hidden page")
    deleted = _page(client, manager, department, "Deleted page")
    for page, labels in ((open_page, [tag]), (hidden, [tag, secret_tag]), (deleted, [tag])):
        assert _status(client, manager, "put", f"/api/wiki/pages/{page['id']}/labels", json={"labels": labels}) == 200
    _restrict(client, manager, hidden)
    assert _status(client, manager, "delete", f"/api/wiki/pages/{deleted['id']}") == 204

    def _counts(user, **params):
        rows = client.get("/api/wiki/labels", params=params, headers=auth_headers(user)).json()
        return {row["label"]: row["page_count"] for row in rows if row["label"] in (tag, secret_tag)}

    def _labelled(user, label):
        rows = client.get("/api/wiki/pages", params={"label": label}, headers=auth_headers(user)).json()
        return {row["title"] for row in rows}

    assert _counts(manager) == {tag: 2, secret_tag: 1}
    assert _counts(manager, department_id=str(department.id)) == {tag: 2, secret_tag: 1}
    assert _counts(manager, department_id=str(_dept(db).id)) == {}
    assert _counts(auditor) == {tag: 2, secret_tag: 1}
    assert _counts(reader) == {tag: 1}  # the label that exists only on a hidden page is not even listed
    assert _counts(outsider) == {} and _counts(administrator) == {}

    assert _labelled(manager, tag.upper() + " ") == {"Open page", "Hidden page"}
    assert _labelled(reader, tag) == {"Open page"}
    assert _labelled(reader, secret_tag) == set() and _labelled(outsider, tag) == set()
    assert [p["labels"] for p in client.get("/api/wiki/pages", params={"label": tag}, headers=auth_headers(reader)).json()] == [[tag]]

    def _found(user, q):
        return {row["title"] for row in client.get("/api/wiki/search", params={"q": q}, headers=auth_headers(user)).json()}

    assert _found(manager, tag) == {"Open page", "Hidden page"}
    assert _found(reader, tag) == {"Open page"} and _found(reader, secret_tag) == set()
    assert _found(outsider, tag) == set()


# --- templates --------------------------------------------------------------


def test_seeded_tool_wide_templates_and_who_manages_them(client, db):
    department = _dept(db)
    member = _user(db, department, GrantRole.reader)
    manager = _user(db, department, GrantRole.manager)
    administrator = _user(db, superadmin=True)

    listed = client.get("/api/wiki/templates", headers=auth_headers(member)).json()
    assert {"Meeting notes", "How-to guide", "Decision record"} <= {t["name"] for t in listed}
    assert all(t["scope"] == "global" and t["can_manage"] is False and "content" not in t for t in listed)
    meeting = next(t for t in listed if t["name"] == "Meeting notes")
    assert "## Action items" in client.get(f"/api/wiki/templates/{meeting['id']}", headers=auth_headers(member)).json()["content"]

    body = {"name": "  Incident report ", "description": "What happened", "content": "## Timeline\n"}
    for not_admin in (member, manager):
        assert _status(client, not_admin, "post", "/api/wiki/templates", json=body) == 403
        assert _status(client, not_admin, "patch", f"/api/wiki/templates/{meeting['id']}", json={"name": "Mine now"}) == 403
        assert _status(client, not_admin, "delete", f"/api/wiki/templates/{meeting['id']}") == 403

    created = _call(client, administrator, "post", "/api/wiki/templates", json=body)
    assert created.status_code == 200
    template = created.json()
    assert (template["name"], template["scope"], template["can_manage"], template["content"]) == ("Incident report", "global", True, "## Timeline\n")
    updated = _call(client, administrator, "patch", f"/api/wiki/templates/{template['id']}", json={"description": "Post-mortem"}).json()
    assert (updated["name"], updated["description"], updated["content"]) == ("Incident report", "Post-mortem", "## Timeline\n")
    assert _status(client, administrator, "patch", f"/api/wiki/templates/{template['id']}", json={"name": "  "}) == 422
    assert _status(client, administrator, "delete", f"/api/wiki/templates/{template['id']}") == 204
    assert _status(client, member, "get", f"/api/wiki/templates/{template['id']}") == 404
    assert _status(client, administrator, "post", "/api/wiki/templates", json={**body, "department_id": str(department.id), "project_id": str(uuid.uuid4())}) == 422


def test_unit_templates_are_for_the_unit_and_managed_by_its_managers(client, db):
    department, other_department = _dept(db), _dept(db)
    manager = _user(db, department, GrantRole.manager)
    editor = _user(db, department, GrantRole.editor)
    author = _user(db, department, GrantRole.author)
    reader = _user(db, department, GrantRole.reader)
    outsider = _user(db, other_department, GrantRole.manager)
    administrator = _user(db, superadmin=True)
    unit = {"department_id": str(department.id)}
    body = {"name": "Team retro", "description": "", "content": "## Went well\n\n## To improve\n", **unit}

    assert _status(client, editor, "post", "/api/wiki/templates", json=body) == 403
    assert _status(client, outsider, "post", "/api/wiki/templates", json=body) == 403
    template = _call(client, manager, "post", "/api/wiki/templates", json=body).json()
    assert (template["scope"], template["department_id"], template["can_manage"]) == ("unit", str(department.id), True)
    url = f"/api/wiki/templates/{template['id']}"

    def _names(user, **params):
        resp = client.get("/api/wiki/templates", params=params, headers=auth_headers(user))
        assert resp.status_code == 200, resp.text
        return {t["name"] for t in resp.json()}

    # Whoever can create pages in the unit gets the tool-wide ones plus the unit's.
    for user in (author, editor, manager):
        assert {"Team retro", "Meeting notes"} <= _names(user, **unit)
    assert "Team retro" not in _names(author)  # no unit named: tool-wide only
    assert client.get(url, headers=auth_headers(author)).json()["can_manage"] is False
    # Readers can't create pages there, and other units have no business with it.
    for user in (reader, outsider):
        assert _status(client, user, "get", "/api/wiki/templates", params=unit) == 403
        assert _status(client, user, "get", url) == 404
    assert _status(client, author, "get", "/api/wiki/templates", params={**unit, "project_id": str(uuid.uuid4())}) == 400

    assert _status(client, editor, "patch", url, json={"name": "Hijack"}) == 403
    assert _status(client, editor, "delete", url) == 403
    assert _status(client, outsider, "patch", url, json={"name": "Hijack"}) == 404
    assert _call(client, manager, "patch", url, json={"name": "Retro"}).json()["name"] == "Retro"

    # A guest who is Author on just one page of the unit can make sub-pages there — and so use its templates.
    guest = _user(db)
    shared = _page(client, manager, department, "Shared area")
    resp = _call(client, manager, "post", f"/api/access/page/{shared['id']}/grants", json={"user_id": str(guest.id), "role": "author", "can_download": True})
    assert resp.status_code == 200, resp.text
    assert "Retro" in _names(guest, **unit)

    # An Administrator sets units up (templates included) without reading their pages.
    assert "Retro" in _names(administrator, **unit)
    assert _status(client, administrator, "patch", url, json={"description": "By admin"}) == 200
    assert _status(client, administrator, "get", f"/api/wiki/pages/{shared['id']}") == 403
    assert _status(client, administrator, "post", "/api/wiki/templates", json={"name": "X", "department_id": str(uuid.uuid4())}) == 404
    assert _status(client, manager, "delete", url) == 204


def test_new_page_from_template(client, db):
    department, other_department = _dept(db), _dept(db)
    manager = _user(db, department, GrantRole.manager)
    author = _user(db, department, GrantRole.author)
    reader = _user(db, department, GrantRole.reader)
    other_manager = _user(db, other_department, GrantRole.manager)
    mine = _call(client, manager, "post", "/api/wiki/templates", json={"name": "Ours", "content": "## Ours\n", "department_id": str(department.id)}).json()
    theirs = _call(client, other_manager, "post", "/api/wiki/templates", json={"name": "Theirs", "content": "## Theirs secret\n", "department_id": str(other_department.id)}).json()
    how_to = next(t for t in client.get("/api/wiki/templates", headers=auth_headers(author)).json() if t["name"] == "How-to guide")

    from_unit = _page(client, author, department, "Sprint 12", content="", template_id=mine["id"])
    assert (from_unit["content"], from_unit["revision_number"]) == ("## Ours\n", 1)
    from_global = _page(client, author, department, "Reset a password", content="  \n", template_id=how_to["id"])
    assert "## Steps" in from_global["content"]
    assert client.get(f"/api/wiki/pages/{from_global['id']}/revisions/1", headers=auth_headers(author)).json()["content"] == from_global["content"]
    # Content the caller typed wins over the template.
    assert _page(client, author, department, "Typed", content="my own text", template_id=mine["id"])["content"] == "my own text"

    # Another unit's template can't be pulled into a page here; nor a made-up id.
    for template_id in (theirs["id"], str(uuid.uuid4())):
        resp = _page(client, author, department, "Sneaky", content="", template_id=template_id, expect=404)
        assert resp["detail"] == "Template not found"
    _page(client, reader, department, "No", content="", template_id=mine["id"], expect=403)


# --- watching ---------------------------------------------------------------


def test_watch_unwatch_and_status(client, db):
    department = _dept(db)
    editor = _user(db, department, GrantRole.editor)
    reader = _user(db, department, GrantRole.reader)
    outsider = _user(db)
    administrator = _user(db, superadmin=True)
    parent = _page(client, editor, department, "Parent")
    child = _page(client, editor, department, "Child", parent=parent)
    url, child_url = f"/api/wiki/pages/{parent['id']}/watch", f"/api/wiki/pages/{child['id']}/watch"

    status_ = client.get(url, headers=auth_headers(reader)).json()
    assert status_ == {"page_id": parent["id"], "watching": False, "include_subpages": False, "inherited_from": None, "effective": False}

    assert _call(client, reader, "put", url).json()["watching"] is True  # no body = this page only
    assert client.get(child_url, headers=auth_headers(reader)).json()["effective"] is False
    watching = _call(client, reader, "put", url, json={"include_subpages": True}).json()  # repeat = update
    assert (watching["watching"], watching["include_subpages"], watching["effective"]) == (True, True, True)
    assert db.query(WikiPageWatch).filter(WikiPageWatch.user_id == reader.id).count() == 1
    inherited = client.get(child_url, headers=auth_headers(reader)).json()
    assert (inherited["watching"], inherited["effective"], inherited["inherited_from"]) == (False, True, {"id": parent["id"], "title": "Parent"})

    mine = client.get("/api/wiki/watches", headers=auth_headers(reader)).json()
    assert [(w["page"]["id"], w["page"]["title"], w["include_subpages"]) for w in mine] == [(parent["id"], "Parent", True)]
    assert client.get("/api/wiki/watches", headers=auth_headers(editor)).json() == []

    for nobody in (outsider, administrator):
        assert _status(client, nobody, "put", url) == 403
        assert _status(client, nobody, "get", url) == 403
        assert _status(client, nobody, "delete", url) == 204  # says nothing either way
    assert db.query(WikiPageWatch).filter(WikiPageWatch.page_id == uuid.UUID(parent["id"])).count() == 1

    assert _status(client, reader, "delete", url) == 204
    assert _status(client, reader, "delete", url) == 204
    assert client.get(url, headers=auth_headers(reader)).json()["watching"] is False
    assert client.get("/api/wiki/watches", headers=auth_headers(reader)).json() == []


def test_watchers_are_told_about_edits_and_comments_but_not_their_own(client, db, sent):
    department = _dept(db)
    editor = _user(db, department, GrantRole.editor)
    watcher = _user(db, department, GrantRole.reader)
    bystander = _user(db, department, GrantRole.reader)
    auditor = _user(db, auditor=True)
    page = _page(client, editor, department, "Runbook", content="v1")
    for user in (watcher, editor, auditor):
        assert _status(client, user, "put", f"/api/wiki/pages/{page['id']}/watch") == 200

    assert _save(client, editor, page, content="v2", change_note="Fixed step 3").status_code == 200
    assert sorted(to for to, _, _ in sent) == sorted([watcher.email, auditor.email])  # not the editor, not the bystander
    to, subject, body = next(m for m in sent if m[0] == watcher.email)
    assert subject == '"Runbook" — page updated'
    assert editor.email in body and "Fixed step 3" in body and f"/wiki/{page['id']}" in body

    sent.clear()
    assert _save(client, editor, page, content="v2").status_code == 200  # nothing changed: no revision, no mail
    assert sent == []

    _comment(client, bystander, page, "Step 4 is unclear")
    assert sorted(to for to, _, _ in sent) == sorted([watcher.email, editor.email, auditor.email])
    assert all(subject == '"Runbook" — comment added' and "Step 4 is unclear" in body for _, subject, body in sent)

    sent.clear()
    _comment(client, watcher, page, "I agree")  # the watcher's own comment: everyone else
    assert sorted(to for to, _, _ in sent) == sorted([editor.email, auditor.email])

    sent.clear()
    current = client.get(f"/api/wiki/pages/{page['id']}", headers=auth_headers(editor)).json()
    resp = _call(client, editor, "post", f"/api/wiki/pages/{page['id']}/revisions/1/restore", json={"base_revision": current["revision_number"]})
    assert resp.status_code == 200
    assert watcher.email in {to for to, _, _ in sent}


def test_watching_sub_pages(client, db, sent):
    department = _dept(db)
    editor = _user(db, department, GrantRole.editor)
    deep_watcher = _user(db, department, GrantRole.reader)
    shallow_watcher = _user(db, department, GrantRole.reader)
    parent = _page(client, editor, department, "Parent")
    child = _page(client, editor, department, "Child", parent=parent)
    grandchild = _page(client, editor, department, "Grandchild", parent=child)
    assert _status(client, deep_watcher, "put", f"/api/wiki/pages/{parent['id']}/watch", json={"include_subpages": True}) == 200
    assert _status(client, shallow_watcher, "put", f"/api/wiki/pages/{parent['id']}/watch", json={"include_subpages": False}) == 200

    sent.clear()
    assert _save(client, editor, grandchild, content="changed").status_code == 200
    assert [to for to, _, _ in sent] == [deep_watcher.email]
    sent.clear()
    _comment(client, editor, child, "note")
    assert [to for to, _, _ in sent] == [deep_watcher.email]
    sent.clear()
    _page(client, editor, department, "New sibling", parent=parent)  # a new page under a watched one
    assert [(to, subject) for to, subject, _ in sent] == [(deep_watcher.email, '"New sibling" — page created')]
    sent.clear()
    assert _save(client, editor, parent, content="changed").status_code == 200
    assert sorted(to for to, _, _ in sent) == sorted([deep_watcher.email, shallow_watcher.email])


def test_watcher_who_lost_access_is_told_nothing(client, db, sent):
    department = _dept(db)
    manager = _user(db, department, GrantRole.manager)
    reader = _user(db, department, GrantRole.reader)  # will be shut out by a restriction
    leaver = _user(db, department, GrantRole.reader)  # will lose the unit role
    inactive = _user(db, department, GrantRole.reader)  # account switched off
    parent = _page(client, manager, department, "Board")
    secret = _page(client, manager, department, "Board minutes", parent=parent, content="v1")
    for user in (reader, leaver, inactive):
        assert _status(client, user, "put", f"/api/wiki/pages/{secret['id']}/watch") == 200
        assert _status(client, user, "put", f"/api/wiki/pages/{parent['id']}/watch", json={"include_subpages": True}) == 200

    assert _save(client, manager, secret, content="v2").status_code == 200
    assert sorted(to for to, _, _ in sent) == sorted([reader.email, leaver.email, inactive.email])

    _restrict(client, manager, secret)
    db.query(Grant).filter(Grant.user_id == leaver.id).delete()
    inactive.is_active = False
    db.commit()
    sent.clear()
    assert _save(client, manager, secret, content="v3 takeover_codeword").status_code == 200
    _comment(client, manager, secret, "takeover_codeword")
    assert sent == []

    # The page they can no longer read is gone from their list as well...
    assert [w["page"]["title"] for w in client.get("/api/wiki/watches", headers=auth_headers(reader)).json()] == ["Board"]
    assert client.get("/api/wiki/watches", headers=auth_headers(leaver)).json() == []
    assert _status(client, reader, "get", f"/api/wiki/pages/{secret['id']}/watch") == 403
    # ...while the page above, still readable, keeps notifying.
    assert _save(client, manager, parent, content="agenda").status_code == 200
    assert [to for to, _, _ in sent] == [reader.email]

    # A watch on a parent the watcher can no longer read does not leak sub-page activity either.
    other = _dept(db)
    owner = _user(db, other, GrantRole.manager)
    guest = _user(db)
    top = _page(client, owner, other, "Top")
    leaf = _page(client, owner, other, "Leaf", parent=top)
    db.add(Grant(user_id=guest.id, role=GrantRole.reader, department_id=other.id))
    db.commit()
    assert _status(client, guest, "put", f"/api/wiki/pages/{top['id']}/watch", json={"include_subpages": True}) == 200
    db.query(Grant).filter(Grant.user_id == guest.id).delete()
    db.commit()
    resp = _call(client, owner, "post", f"/api/access/page/{leaf['id']}/grants", json={"user_id": str(guest.id), "role": "reader", "can_download": True})
    assert resp.status_code == 200, resp.text
    sent.clear()
    assert _save(client, owner, leaf, content="leaf v2").status_code == 200
    assert sent == []
    status_ = client.get(f"/api/wiki/pages/{leaf['id']}/watch", headers=auth_headers(guest)).json()
    assert (status_["effective"], status_["inherited_from"]) == (False, None)


# --- child pages ------------------------------------------------------------


def test_children_lists_readable_direct_sub_pages_in_order(client, db):
    department = _dept(db)
    manager = _user(db, department, GrantRole.manager)
    reader = _user(db, department, GrantRole.reader)
    outsider = _user(db)
    parent = _page(client, manager, department, "Parent")
    first = _page(client, manager, department, "Zeta (first)", parent=parent)
    second = _page(client, manager, department, "Alpha (second)", parent=parent)
    hidden = _page(client, manager, department, "Hidden child", parent=parent)
    deleted = _page(client, manager, department, "Deleted child", parent=parent)
    _page(client, manager, department, "Grandchild", parent=first)
    _restrict(client, manager, hidden)
    assert _status(client, manager, "delete", f"/api/wiki/pages/{deleted['id']}") == 204
    url = f"/api/wiki/pages/{parent['id']}/children"

    assert [p["title"] for p in client.get(url, headers=auth_headers(manager)).json()] == ["Zeta (first)", "Alpha (second)", "Hidden child"]
    children = client.get(url, headers=auth_headers(reader)).json()
    assert [p["title"] for p in children] == ["Zeta (first)", "Alpha (second)"]
    assert "content" not in children[0] and children[0]["parent_page_id"] == parent["id"]
    assert _status(client, manager, "post", f"/api/wiki/pages/{second['id']}/move", json={"parent_page_id": parent["id"], "position": 0}) == 200
    assert [p["title"] for p in client.get(url, headers=auth_headers(reader)).json()] == ["Alpha (second)", "Zeta (first)"]
    assert _status(client, outsider, "get", url) == 403
    assert _status(client, reader, "get", f"/api/wiki/pages/{hidden['id']}/children") == 403


# --- embedded files ---------------------------------------------------------


def test_embed_syntax_is_parsed_and_recorded_as_a_link(client, db):
    a, b, c = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    content = f"Intro ![[document:{a}]] and ![[document:{b}@3]]\n![[document:{a}]] again, [link](/documents/{c}).\n![[document:not-a-uuid]] ![[page:{c}]]"
    assert extract_embeds(content) == [(a, None), (b, 3)]
    assert extract_link_targets(content) == (set(), {a, b, c})

    department = _dept(db)
    editor = _user(db, department, GrantRole.editor)
    document = _upload(client, editor, department, "Price list")
    page = _page(client, editor, department, "Offer", content=f"See ![[document:{document['id']}]] and ![[document:{uuid.uuid4()}]]")
    targets = [row[0] for row in db.query(WikiPageLink.target_document_id).filter(WikiPageLink.source_page_id == uuid.UUID(page["id"])).all()]
    assert targets == [uuid.UUID(document["id"])]  # the embed of a document that doesn't exist is not recorded


def test_resolving_embeds_never_grants_access(client, db):
    department, other_department = _dept(db), _dept(db)
    editor = _user(db, department, GrantRole.editor)
    reader = _user(db, department, GrantRole.reader)
    no_download = _user(db, department, GrantRole.reader, can_download=False)
    stranger = _user(db, other_department, GrantRole.editor)
    administrator = _user(db, superadmin=True)
    auditor = _user(db, auditor=True)

    document = _upload(client, editor, department, "Budget 2027", b"version one")
    files = {"file": ("f.txt", io.BytesIO(b"version two, longer"), "text/plain")}
    resp = client.put(f"/api/documents/{document['id']}", data={"metadata": json.dumps({"expected_version_number": 1})}, files=files, headers=auth_headers(editor))
    assert resp.status_code == 200, resp.text
    foreign = _upload(client, stranger, other_department, "Their secret plan")
    binned = _upload(client, editor, department, "Binned")
    assert _status(client, editor, "delete", f"/api/documents/{binned['id']}") == 204
    missing = str(uuid.uuid4())

    def _resolve(user, *items):
        body = {"items": [{"document_id": d, "version_number": v} for d, v in items]}
        resp = client.post("/api/wiki/embeds/resolve", json=body, headers=auth_headers(user))
        assert resp.status_code == 200, resp.text
        return resp.json()

    current, pinned, too_far = _resolve(reader, (document["id"], None), (document["id"], 1), (document["id"], 9))
    assert set(current) == {"accessible", "document_id", "title", "version_id", "version_number", "mime_type", "size_bytes", "is_current", "can_download"}
    assert (current["accessible"], current["title"], current["version_number"], current["is_current"], current["can_download"]) == (True, "Budget 2027", 2, True, True)
    assert (current["mime_type"], current["size_bytes"]) == ("text/plain", len(b"version two, longer"))
    assert (pinned["version_number"], pinned["is_current"], pinned["size_bytes"]) == (1, False, len(b"version one"))
    assert pinned["version_id"] != current["version_id"]
    assert too_far == {"accessible": False, "document_id": document["id"]}
    assert _resolve(no_download, (document["id"], None))[0]["can_download"] is False

    # No access, deleted and never-existed all look exactly the same.
    answers = _resolve(reader, (foreign["id"], None), (binned["id"], None), (missing, None), (foreign["id"], 1))
    assert answers == [{"accessible": False, "document_id": d} for d in (foreign["id"], binned["id"], missing, foreign["id"])]
    assert "secret" not in json.dumps(answers)

    # A page embedding the file changes nothing about who may see the file.
    _page(client, editor, department, "Mixed", content=f"![[document:{document['id']}]]")
    assert _resolve(stranger, (document["id"], None)) == [{"accessible": False, "document_id": document["id"]}]
    assert _resolve(administrator, (document["id"], None)) == [{"accessible": False, "document_id": document["id"]}]
    assert _resolve(auditor, (foreign["id"], None))[0]["title"] == "Their secret plan"  # Auditors read everything
    assert _resolve(reader) == []
    assert _status(client, reader, "post", "/api/wiki/embeds/resolve", json={"items": [{"document_id": "nope"}]}) == 422
    assert client.post("/api/wiki/embeds/resolve", json={"items": []}).status_code in (401, 403)


def test_document_wiki_pages_lists_only_pages_the_caller_can_read(client, db):
    department, other_department = _dept(db), _dept(db)
    manager = _user(db, department, GrantRole.manager)
    reader = _user(db, department, GrantRole.reader)
    stranger = _user(db, other_department, GrantRole.editor)
    document = _upload(client, manager, department, "Org chart")
    doc_id = document["id"]
    embedding = _page(client, manager, department, "Embeds it", content=f"![[document:{doc_id}@1]]")
    _page(client, manager, department, "Links to it", content=f"[chart](/documents/{doc_id})")
    _page(client, manager, department, "Does both", content=f"[chart](/documents/{doc_id}) ![[document:{doc_id}]]")
    hidden = _page(client, manager, department, "Hidden user", content=f"![[document:{doc_id}]]")
    binned = _page(client, manager, department, "Binned user", content=f"![[document:{doc_id}]]")
    _page(client, manager, department, "Unrelated", content="nothing")
    _restrict(client, manager, hidden)
    assert _status(client, manager, "delete", f"/api/wiki/pages/{binned['id']}") == 204
    url = f"/api/documents/{doc_id}/wiki-pages"

    def _refs(user):
        resp = client.get(url, headers=auth_headers(user))
        assert resp.status_code == 200, resp.text
        return {(p["title"], p["embedded"], p["linked"]) for p in resp.json()}

    visible = {("Embeds it", True, False), ("Links to it", False, True), ("Does both", True, True)}
    assert _refs(reader) == visible
    assert _refs(manager) == visible | {("Hidden user", True, False)}
    assert "content" not in client.get(url, headers=auth_headers(reader)).json()[0]

    assert _status(client, stranger, "get", url) == 403
    assert _status(client, reader, "get", f"/api/documents/{uuid.uuid4()}/wiki-pages") == 404
    # Removing the embed removes the page from the list.
    assert _save(client, manager, embedding, content="no more").status_code == 200
    assert ("Embeds it", True, False) not in _refs(reader)

    # Someone who can read the document through a share, but none of the pages, gets an empty list.
    resp = _call(client, manager, "post", f"/api/access/document/{doc_id}/grants", json={"user_id": str(stranger.id), "role": "reader", "can_download": True})
    assert resp.status_code == 200, resp.text
    assert _refs(stranger) == set()


# --- PDF export -------------------------------------------------------------

_MARKDOWN = """# Heading one

A paragraph with **bold**, *italic*, `inline code`, a [link](https://example.com/x?a=1&b=2) and <b>raw html & ampersand</b>.

- bullet one
  - nested bullet
- [ ] open task
- [x] done task

1. first step
2. second step

> quoted wisdom

```
code_block_line = "<kept>"
```

| Name | Role |
| --- | --- |
| Ada | Editor |

---

Closing line.
"""


def _pdf_text(resp) -> str:
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content.startswith(b"%PDF")
    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(resp.content)).pages)


def test_export_pdf_renders_the_page(client, db):
    department = _dept(db)
    editor = _user(db, department, GrantRole.editor)
    reader = _user(db, department, GrantRole.reader)
    parent = _page(client, editor, department, "Handbook")
    page = _page(client, editor, department, "Onboarding & <first> day", content=_MARKDOWN, parent=parent)

    resp = client.get(f"/api/wiki/pages/{page['id']}/export.pdf", headers=auth_headers(reader))
    text = _pdf_text(resp)
    assert "attachment" in resp.headers["content-disposition"] and ".pdf" in resp.headers["content-disposition"]
    for expected in (
        "Handbook", "Onboarding & <first> day", "Last updated", editor.email, "revision 1",
        "Heading one", "bold", "italic", "inline code", "link", "<b>raw html & ampersand</b>",
        "bullet one", "nested bullet", "open task", "done task", "1.", "first step", "2.", "second step",
        "quoted wisdom", 'code_block_line = "<kept>"', "Name", "Ada", "Editor", "Closing line.",
    ):
        assert expected in text, expected
    for markup in ("**", "```", "| ---", "- [ ]", "# Heading"):
        assert markup not in text, markup

    # Odd input still produces a document rather than an error.
    odd = _page(client, editor, department, "Odd", content="<<<>>> **unclosed *nest `x\n\n| a |\n|---|\n\n```\nnever closed\n" + "> " * 30 + "deep")
    assert "never closed" in _pdf_text(client.get(f"/api/wiki/pages/{odd['id']}/export.pdf", headers=auth_headers(reader)))
    empty = _page(client, editor, department, "Empty", content="")
    assert "Empty" in _pdf_text(client.get(f"/api/wiki/pages/{empty['id']}/export.pdf", headers=auth_headers(reader)))


def test_export_needs_the_download_right(client, db):
    department = _dept(db)
    manager = _user(db, department, GrantRole.manager)
    no_download = _user(db, department, GrantRole.reader, can_download=False)
    outsider = _user(db)
    administrator = _user(db, superadmin=True)
    auditor = _user(db, auditor=True)
    parent = _page(client, manager, department, "Secret parent title")
    page = _page(client, manager, department, "Figures", content="quarterly_numbers_token", parent=parent)
    url = f"/api/wiki/pages/{page['id']}/export.pdf"

    assert _status(client, no_download, "get", f"/api/wiki/pages/{page['id']}") == 200  # reading is fine
    refused = client.get(url, headers=auth_headers(no_download))
    assert refused.status_code == 403
    assert refused.json()["detail"]["code"] == "download_not_allowed" and refused.json()["detail"]["message"]
    assert b"quarterly_numbers_token" not in refused.content

    for nobody in (outsider, administrator):
        assert _status(client, nobody, "get", url) == 403
    assert client.get(url).status_code in (401, 403)
    assert "quarterly_numbers_token" in _pdf_text(client.get(url, headers=auth_headers(auditor)))

    # Someone given just this page gets it without the titles above it.
    guest = _user(db)
    resp = _call(client, manager, "post", f"/api/access/page/{page['id']}/grants", json={"user_id": str(guest.id), "role": "reader", "can_download": True})
    assert resp.status_code == 200, resp.text
    text = _pdf_text(client.get(url, headers=auth_headers(guest)))
    assert "Figures" in text and "Secret parent title" not in text
    # ...and the same grant without the download right reads but does not export.
    guest2 = _user(db)
    resp = _call(client, manager, "post", f"/api/access/page/{page['id']}/grants", json={"user_id": str(guest2.id), "role": "reader", "can_download": False})
    assert resp.status_code == 200, resp.text
    assert _status(client, guest2, "get", f"/api/wiki/pages/{page['id']}") == 200
    assert _status(client, guest2, "get", url) == 403


def test_export_names_embedded_files_only_if_the_caller_can_read_them(client, db):
    department, other_department = _dept(db), _dept(db)
    editor = _user(db, department, GrantRole.editor)
    both = _user(db, department, GrantRole.reader)
    db.add(Grant(user_id=both.id, role=GrantRole.reader, department_id=other_department.id))
    db.add(Grant(user_id=editor.id, role=GrantRole.editor, department_id=other_department.id))
    db.commit()
    here_only = _user(db, department, GrantRole.reader)
    public = _upload(client, editor, department, "Travel policy")
    private = _upload(client, editor, other_department, "Redundancy shortlist")
    content = f"Before\n\n![[document:{public['id']}]]\n\n![[document:{private['id']}@1]]\n\n![[document:{uuid.uuid4()}]]\n\nAfter"
    page = _page(client, editor, department, "Pack", content=content)
    url = f"/api/wiki/pages/{page['id']}/export.pdf"

    text = _pdf_text(client.get(url, headers=auth_headers(both)))
    assert "Travel policy (version 1)" in text and "Redundancy shortlist (version 1)" in text
    text = _pdf_text(client.get(url, headers=auth_headers(here_only)))
    assert "Travel policy (version 1)" in text and "Before" in text and "After" in text
    assert "Redundancy" not in text and private["id"] not in text


# --- the rest of the wiki still behaves --------------------------------------


def test_page_outputs_carry_labels_everywhere(client, db):
    department = _dept(db)
    editor = _user(db, department, GrantRole.editor)
    parent = _page(client, editor, department, "Labelled parent")
    page = _page(client, editor, department, "Labelled", content=f"[up](/wiki/{parent['id']}) findme_{uuid.uuid4().hex}", parent=parent)
    assert _status(client, editor, "put", f"/api/wiki/pages/{page['id']}/labels", json={"labels": ["alpha"]}) == 200
    headers = auth_headers(editor)
    by_id = lambda rows: next(r for r in rows if r["id"] == page["id"])  # noqa: E731
    assert by_id(client.get("/api/wiki/pages", headers=headers).json())["labels"] == ["alpha"]
    assert by_id(client.get("/api/wiki/pages/recent", params={"limit": 50}, headers=headers).json())["labels"] == ["alpha"]
    assert by_id(client.get(f"/api/wiki/pages/{parent['id']}/children", headers=headers).json())["labels"] == ["alpha"]
    assert by_id(client.get(f"/api/wiki/pages/{parent['id']}/backlinks", headers=headers).json())["labels"] == ["alpha"]
    # An edit keeps the labels; they are not part of a revision.
    saved = _save(client, editor, page, content="rewritten")
    assert saved.status_code == 200 and saved.json()["labels"] == ["alpha"]
    assert db.get(WikiPage, uuid.UUID(page["id"])).labels == ["alpha"]


def test_live_blocks_become_lists_in_the_pdf(db):
    import types

    from app.core.auth_deps import Principal
    from app.models import Department, Grant, GrantRole, WikiPage
    from app.routers.wiki_plus import _expand_live_blocks
    from tests.conftest import make_user

    department = Department(name=f"Blocks {uuid.uuid4().hex[:6]}")
    db.add(department)
    db.flush()
    user = make_user(db, email=f"blocks-{uuid.uuid4().hex[:6]}@example.com")
    db.add(Grant(user_id=user.id, role=GrantRole.reader, department_id=department.id))
    page = WikiPage(title="Home", content="{{toc}}\n\n# One\n\n## Two\n\n```\n{{toc}}\n```\n\n{{children}}\n\n{{nonsense}}", department_id=department.id, created_by="x", updated_by="x")
    db.add(page)
    db.flush()
    db.add(WikiPage(title="Open child", content="", department_id=department.id, parent_page_id=page.id, created_by="x", updated_by="x"))
    db.add(WikiPage(title="Hidden child", content="", department_id=department.id, parent_page_id=page.id, restricted=True, created_by="x", updated_by="x"))
    db.commit()

    text = _expand_live_blocks(db, Principal(user=user), page)
    assert "- One\n  - Two" in text
    assert text.count("{{toc}}") == 1  # the one inside the code block stays
    assert "- Open child" in text and "Hidden child" not in text
    assert "{{nonsense}}" in text
