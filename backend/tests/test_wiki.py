import io
import json
import uuid

import pytest

from app.core.auth_deps import hash_api_key
from app.main import app
from app.models import (
    ApiKey,
    Department,
    Division,
    Grant,
    GrantRole,
    Project,
    ProjectDepartment,
    WikiPage,
    WikiPageChunk,
    WikiPageLink,
    WikiPageRevision,
)
from app.routers.ai_query import get_embedding_provider_dep, get_generation_provider_dep
from app.scripts.backfill_embeddings import run as run_backfill
from app.services.wiki_indexing import embed_wiki_page, extract_link_targets

from tests.conftest import auth_headers, make_user
from tests.fakes import FAKE_DIMENSION, FakeEmbeddingProvider, FakeGenerationProvider


def _space(db, role=GrantRole.editor, *, email=None, name=None):
    """A fresh department plus a user holding `role` on it (None = no grant)."""
    department = Department(name=name or f"WikiDept-{uuid.uuid4()}")
    db.add(department)
    db.flush()
    user = make_user(db, email=email or f"wiki-{uuid.uuid4()}@example.com")
    if role is not None:
        db.add(Grant(user_id=user.id, role=role, department_id=department.id))
    db.commit()
    return department, user


def _grant(db, department, role):
    user = make_user(db, email=f"wiki-{uuid.uuid4()}@example.com")
    db.add(Grant(user_id=user.id, role=role, department_id=department.id))
    db.commit()
    return user


def _create(client, headers, department, title="Page", content="", parent=None):
    body = {"title": title, "content": content, "department_id": str(department.id)}
    if parent is not None:
        body["parent_page_id"] = parent
    return client.post("/api/wiki/pages", json=body, headers=headers)


def _save(client, headers, page, **changes):
    body = {"title": page["title"], "content": page["content"], "base_revision": page["revision_number"], **changes}
    return client.put(f"/api/wiki/pages/{page['id']}", json=body, headers=headers)


# --- permissions ------------------------------------------------------------


def test_editor_can_create_and_read_page(client, db):
    department, user = _space(db)
    headers = auth_headers(user)

    resp = _create(client, headers, department, title="  Onboarding  ", content="# Welcome")
    assert resp.status_code == 200
    page = resp.json()
    assert page["title"] == "Onboarding"
    assert page["revision_number"] == 1
    assert page["can_edit"] is True
    assert page["created_by"] == user.email
    assert [entry["title"] for entry in page["breadcrumb"]] == ["Onboarding"]

    fetched = client.get(f"/api/wiki/pages/{page['id']}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["content"] == "# Welcome"


def test_author_writes_own_pages_only(client, db):
    department, editor = _space(db)
    theirs = _create(client, auth_headers(editor), department, content="original").json()
    author = _grant(db, department, GrantRole.author)
    headers = auth_headers(author)

    created = _create(client, headers, department, title="Mine", content="draft")
    assert created.status_code == 200
    mine = created.json()
    assert mine["can_edit"] is True
    assert _save(client, headers, mine, content="draft 2").status_code == 200
    assert client.delete(f"/api/wiki/pages/{mine['id']}", headers=headers).status_code == 204
    assert client.post(f"/api/wiki/pages/{mine['id']}/restore", headers=headers).status_code == 200

    assert _save(client, headers, theirs, content="hacked").status_code == 403
    assert client.delete(f"/api/wiki/pages/{theirs['id']}", headers=headers).status_code == 403
    assert client.post(f"/api/wiki/pages/{theirs['id']}/move", json={}, headers=headers).status_code == 403
    fetched = client.get(f"/api/wiki/pages/{theirs['id']}", headers=headers).json()
    assert (fetched["can_edit"], fetched["content"]) == (False, "original")


def test_reader_cannot_write(client, db):
    department, editor = _space(db)
    page = _create(client, auth_headers(editor), department, content="original").json()
    reader = _grant(db, department, GrantRole.reader)
    headers = auth_headers(reader)

    assert _create(client, headers, department).status_code == 403
    assert _save(client, headers, page, content="hacked").status_code == 403
    assert client.delete(f"/api/wiki/pages/{page['id']}", headers=headers).status_code == 403
    assert client.post(f"/api/wiki/pages/{page['id']}/move", json={}, headers=headers).status_code == 403

    fetched = client.get(f"/api/wiki/pages/{page['id']}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["can_edit"] is False
    assert fetched.json()["content"] == "original"


def test_user_without_grant_sees_nothing(client, db):
    department, editor = _space(db)
    page = _create(client, auth_headers(editor), department, title="Confidential", content="salary bands").json()
    _, outsider = _space(db)
    headers = auth_headers(outsider)

    assert client.get(f"/api/wiki/pages/{page['id']}", headers=headers).status_code == 403
    assert client.get(f"/api/wiki/pages/{page['id']}/revisions", headers=headers).status_code == 403
    assert client.get(f"/api/wiki/pages/{page['id']}/revisions/1", headers=headers).status_code == 403
    assert client.get(f"/api/wiki/pages/{page['id']}/revisions/1/diff", headers=headers).status_code == 403
    assert client.get(f"/api/wiki/pages/{page['id']}/backlinks", headers=headers).status_code == 403

    listed = client.get("/api/wiki/pages", params={"department_id": str(department.id)}, headers=headers).json()
    assert listed == []
    assert page["id"] not in {p["id"] for p in client.get("/api/wiki/pages/recent", headers=headers).json()}
    assert client.get("/api/wiki/search", params={"q": "salary"}, headers=headers).json() == []
    assert str(department.id) not in {s["id"] for s in client.get("/api/wiki/spaces", headers=headers).json()}


def test_department_grant_does_not_reach_linked_project(client, db):
    department, user = _space(db)
    project = Project(name=f"WikiProject-{uuid.uuid4()}")
    db.add(project)
    db.flush()
    db.add(ProjectDepartment(project_id=project.id, department_id=department.id))
    db.commit()

    resp = client.post(
        "/api/wiki/pages", json={"title": "Leak", "project_id": str(project.id)}, headers=auth_headers(user)
    )
    assert resp.status_code == 403


def test_division_inherits_department_grant_and_can_be_overridden(client, db):
    department, editor = _space(db)
    division = Division(name="WikiDiv", department_id=department.id)
    db.add(division)
    db.flush()
    downgraded = make_user(db, email=f"wiki-{uuid.uuid4()}@example.com")
    db.add(Grant(user_id=downgraded.id, role=GrantRole.editor, department_id=department.id))
    db.add(Grant(user_id=downgraded.id, role=GrantRole.reader, division_id=division.id))
    db.commit()

    body = {"title": "Division page", "division_id": str(division.id)}
    assert client.post("/api/wiki/pages", json=body, headers=auth_headers(editor)).status_code == 200
    # Most-specific grant wins: Viewer on the division beats Editor on its department.
    assert client.post("/api/wiki/pages", json=body, headers=auth_headers(downgraded)).status_code == 403


def test_service_api_key_is_rejected(client, db):
    db.add(ApiKey(name="wiki-service", hashed_key=hash_api_key("raw-wiki-service-key"), key_prefix="raw-wiki-"))
    db.commit()
    resp = client.get("/api/wiki/spaces", headers={"Authorization": "Bearer raw-wiki-service-key"})
    assert resp.status_code == 401


def test_requires_exactly_one_scope(client, db):
    department, user = _space(db)
    project = Project(name=f"WikiProject-{uuid.uuid4()}")
    db.add(project)
    db.commit()
    headers = auth_headers(user)
    assert client.post("/api/wiki/pages", json={"title": "x"}, headers=headers).status_code == 422
    both = {"title": "x", "department_id": str(department.id), "project_id": str(project.id)}
    assert client.post("/api/wiki/pages", json=both, headers=headers).status_code == 422
    assert _create(client, headers, department, title="   ").status_code == 422


# --- spaces -----------------------------------------------------------------


def test_spaces_lists_accessible_scopes_with_edit_flag(client, db):
    department, user = _space(db, GrantRole.reader)
    division = Division(name="SpaceDiv", department_id=department.id)
    editable = Department(name=f"WikiDept-{uuid.uuid4()}")
    hidden = Department(name=f"WikiDept-{uuid.uuid4()}")
    db.add_all([division, editable, hidden])
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=editable.id))
    db.add(WikiPage(title="Seed", content="", department_id=editable.id, created_by="x", updated_by="x"))
    db.commit()

    spaces = {s["id"]: s for s in client.get("/api/wiki/spaces", headers=auth_headers(user)).json()}
    assert spaces[str(department.id)]["can_edit"] is False
    assert spaces[str(editable.id)]["can_edit"] is True
    assert spaces[str(editable.id)]["page_count"] == 1
    assert str(hidden.id) not in spaces
    inherited = spaces[str(division.id)]
    assert inherited["type"] == "division"
    assert inherited["parent_name"] == department.name
    assert inherited["can_edit"] is False


# --- tree -------------------------------------------------------------------


def test_nesting_breadcrumb_and_sibling_order(client, db):
    department, user = _space(db)
    headers = auth_headers(user)
    root = _create(client, headers, department, title="Handbook").json()
    first = _create(client, headers, department, title="First", parent=root["id"]).json()
    second = _create(client, headers, department, title="Second", parent=root["id"]).json()
    leaf = _create(client, headers, department, title="Leaf", parent=second["id"]).json()

    assert (first["position"], second["position"]) == (0, 1)
    assert [entry["title"] for entry in leaf["breadcrumb"]] == ["Handbook", "Second", "Leaf"]

    listed = client.get("/api/wiki/pages", params={"department_id": str(department.id)}, headers=headers).json()
    assert {p["id"] for p in listed} == {root["id"], first["id"], second["id"], leaf["id"]}
    assert "content" not in listed[0]


def test_parent_must_be_in_same_space(client, db):
    department, user = _space(db)
    other = Department(name=f"WikiDept-{uuid.uuid4()}")
    db.add(other)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=other.id))
    db.commit()
    headers = auth_headers(user)
    foreign = _create(client, headers, other, title="Foreign").json()

    assert _create(client, headers, department, parent=foreign["id"]).status_code == 400
    assert _create(client, headers, department, parent=str(uuid.uuid4())).status_code == 404


def test_move_reparents_reorders_and_rejects_cycles(client, db):
    department, user = _space(db)
    headers = auth_headers(user)
    a = _create(client, headers, department, title="A").json()
    b = _create(client, headers, department, title="B").json()
    c = _create(client, headers, department, title="C").json()
    child = _create(client, headers, department, title="Child", parent=a["id"]).json()

    def order(parent_id):
        listed = client.get("/api/wiki/pages", params={"department_id": str(department.id)}, headers=headers).json()
        siblings = [p for p in listed if p["parent_page_id"] == parent_id]
        return [p["title"] for p in sorted(siblings, key=lambda p: p["position"])]

    # Reorder within the same parent: C to the front.
    assert client.post(f"/api/wiki/pages/{c['id']}/move", json={"position": 0}, headers=headers).status_code == 200
    assert order(None) == ["C", "A", "B"]

    # Re-parent B under A, ahead of the existing child; root is left dense.
    moved = client.post(
        f"/api/wiki/pages/{b['id']}/move", json={"parent_page_id": a["id"], "position": 0}, headers=headers
    ).json()
    assert moved["parent_page_id"] == a["id"]
    assert order(a["id"]) == ["B", "Child"]
    assert order(None) == ["C", "A"]
    positions = {p["title"]: p["position"] for p in client.get("/api/wiki/pages", headers=headers).json()}
    assert (positions["C"], positions["A"]) == (0, 1)

    # A cannot move under itself or under its own descendant.
    assert client.post(f"/api/wiki/pages/{a['id']}/move", json={"parent_page_id": a["id"]}, headers=headers).status_code == 400
    assert (
        client.post(f"/api/wiki/pages/{a['id']}/move", json={"parent_page_id": child["id"]}, headers=headers).status_code
        == 400
    )

    # Back to the top level, appended at the end.
    client.post(f"/api/wiki/pages/{b['id']}/move", json={"parent_page_id": None}, headers=headers)
    assert order(None) == ["C", "A", "B"]


# --- editing and history ----------------------------------------------------


def test_save_appends_revision_and_noop_does_not(client, db):
    department, user = _space(db)
    headers = auth_headers(user)
    page = _create(client, headers, department, title="Policy", content="v1").json()

    saved = _save(client, headers, page, content="v2", change_note="  tightened wording ").json()
    assert saved["revision_number"] == 2
    assert saved["content"] == "v2"

    unchanged = _save(client, headers, saved).json()
    assert unchanged["revision_number"] == 2

    revisions = client.get(f"/api/wiki/pages/{page['id']}/revisions", headers=headers).json()
    assert [r["revision_number"] for r in revisions] == [2, 1]
    assert revisions[0]["change_note"] == "tightened wording"
    assert revisions[0]["created_by"] == user.email
    assert "content" not in revisions[0]

    old = client.get(f"/api/wiki/pages/{page['id']}/revisions/1", headers=headers).json()
    assert old["content"] == "v1"
    assert client.get(f"/api/wiki/pages/{page['id']}/revisions/9", headers=headers).status_code == 404


def test_stale_save_is_rejected_with_409(client, db):
    department, first = _space(db)
    second = _grant(db, department, GrantRole.editor)
    page = _create(client, auth_headers(first), department, content="base").json()

    assert _save(client, auth_headers(first), page, content="first writer").status_code == 200
    stale = _save(client, auth_headers(second), page, content="second writer")
    assert stale.status_code == 409
    assert first.email in stale.json()["detail"]

    current = client.get(f"/api/wiki/pages/{page['id']}", headers=auth_headers(second)).json()
    assert current["content"] == "first writer"
    assert current["revision_number"] == 2


def test_diff_between_revisions(client, db):
    department, user = _space(db)
    headers = auth_headers(user)
    page = _create(client, headers, department, title="Old title", content="keep\nremove me\nend").json()
    _save(client, headers, page, title="New title", content="keep\nadded\nend")

    diff = client.get(f"/api/wiki/pages/{page['id']}/revisions/2/diff", headers=headers).json()
    assert (diff["from_revision"], diff["to_revision"]) == (1, 2)
    assert (diff["from_title"], diff["to_title"]) == ("Old title", "New title")
    assert [(line["op"], line["text"]) for line in diff["lines"]] == [
        ("equal", "keep"),
        ("remove", "remove me"),
        ("add", "added"),
        ("equal", "end"),
    ]

    first = client.get(f"/api/wiki/pages/{page['id']}/revisions/1/diff", headers=headers).json()
    assert first["from_revision"] is None
    assert {line["op"] for line in first["lines"]} == {"add"}


def test_restore_revision_creates_a_new_revision(client, db):
    department, user = _space(db)
    headers = auth_headers(user)
    page = _create(client, headers, department, title="Doc", content="good").json()
    broken = _save(client, headers, page, content="broken").json()

    stale = client.post(f"/api/wiki/pages/{page['id']}/revisions/1/restore", json={"base_revision": 1}, headers=headers)
    assert stale.status_code == 409

    restored = client.post(
        f"/api/wiki/pages/{page['id']}/revisions/1/restore",
        json={"base_revision": broken["revision_number"]},
        headers=headers,
    ).json()
    assert restored["content"] == "good"
    assert restored["revision_number"] == 3
    # History is appended to, not rewritten: the "broken" revision is still there.
    assert db.query(WikiPageRevision).filter(WikiPageRevision.page_id == uuid.UUID(page["id"])).count() == 3
    latest = client.get(f"/api/wiki/pages/{page['id']}/revisions", headers=headers).json()[0]
    assert latest["change_note"] == "Restored revision 1"


# --- delete / restore -------------------------------------------------------


def test_delete_is_soft_blocked_by_subpages_and_restorable(client, db):
    department, editor = _space(db)
    viewer = _grant(db, department, GrantRole.reader)
    headers = auth_headers(editor)
    parent = _create(client, headers, department, title="Parent").json()
    child = _create(client, headers, department, title="Child", parent=parent["id"], content="body").json()

    assert client.delete(f"/api/wiki/pages/{parent['id']}", headers=headers).status_code == 409
    assert client.delete(f"/api/wiki/pages/{child['id']}", headers=headers).status_code == 204

    listed = client.get("/api/wiki/pages", params={"department_id": str(department.id)}, headers=headers).json()
    assert [p["id"] for p in listed] == [parent["id"]]
    assert client.get("/api/wiki/search", params={"q": "body"}, headers=headers).json() == []

    # Still readable by someone who could restore it; gone for a Viewer.
    assert client.get(f"/api/wiki/pages/{child['id']}", headers=headers).json()["deleted_at"] is not None
    assert client.get(f"/api/wiki/pages/{child['id']}", headers=auth_headers(viewer)).status_code == 404
    assert client.get("/api/wiki/pages/deleted", headers=auth_headers(viewer)).json() == []
    assert [p["id"] for p in client.get("/api/wiki/pages/deleted", headers=headers).json()] == [child["id"]]

    # A deleted page can't be edited until restored.
    assert _save(client, headers, child, content="nope").status_code == 409
    assert client.post(f"/api/wiki/pages/{child['id']}/restore", headers=auth_headers(viewer)).status_code == 403

    restored = client.post(f"/api/wiki/pages/{child['id']}/restore", headers=headers).json()
    assert restored["deleted_at"] is None
    assert restored["parent_page_id"] == parent["id"]
    assert client.post(f"/api/wiki/pages/{child['id']}/restore", headers=headers).status_code == 400


def test_restore_falls_back_to_top_level_when_parent_was_deleted(client, db):
    department, user = _space(db)
    headers = auth_headers(user)
    parent = _create(client, headers, department, title="Parent").json()
    child = _create(client, headers, department, title="Child", parent=parent["id"]).json()
    client.delete(f"/api/wiki/pages/{child['id']}", headers=headers)
    client.delete(f"/api/wiki/pages/{parent['id']}", headers=headers)

    restored = client.post(f"/api/wiki/pages/{child['id']}/restore", headers=headers).json()
    assert restored["parent_page_id"] is None


# --- links / backlinks ------------------------------------------------------


def test_extract_link_targets():
    page_id, document_id, other = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    content = (
        f"See [the page](/wiki/{page_id}) and [abs](https://nexus.example.com/wiki/{page_id}#section).\n"
        f"Evidence: [file](/documents/{document_id}).\n"
        f"Not a link target: /wiki/{other} and [external](https://example.com/other/wiki/{other})."
    )
    assert extract_link_targets(content) == ({page_id}, {document_id})
    assert extract_link_targets("") == (set(), set())


def test_backlinks_follow_content_and_respect_access(client, db):
    department, user = _space(db)
    headers = auth_headers(user)
    target = _create(client, headers, department, title="Target").json()
    link = f"[Target](/wiki/{target['id']})"
    source = _create(client, headers, department, title="Source", content=f"See {link}, again {link}.").json()

    # A page in a space this user can't read also links to the target.
    hidden_department, hidden_editor = _space(db)
    _create(client, auth_headers(hidden_editor), hidden_department, title="Hidden source", content=link)

    backlinks = client.get(f"/api/wiki/pages/{target['id']}/backlinks", headers=headers).json()
    assert [p["title"] for p in backlinks] == ["Source"]

    # Removing the link from the content removes the backlink; self-links and
    # links to pages that don't exist are never recorded.
    _save(client, headers, source, content=f"[self](/wiki/{source['id']}) [gone](/wiki/{uuid.uuid4()})")
    assert client.get(f"/api/wiki/pages/{target['id']}/backlinks", headers=headers).json() == []
    assert db.query(WikiPageLink).filter(WikiPageLink.source_page_id == uuid.UUID(source["id"])).count() == 0


def test_document_links_are_recorded(client, db):
    department, user = _space(db)
    headers = auth_headers(user)
    metadata = {"title": "Evidence", "doc_type": "policy", "department_id": str(department.id)}
    files = {"file": ("evidence.txt", io.BytesIO(b"content"), "text/plain")}
    document = client.post("/api/documents", data={"metadata": json.dumps(metadata)}, files=files, headers=headers).json()

    page = _create(client, headers, department, content=f"[Evidence](/documents/{document['id']})").json()
    links = db.query(WikiPageLink).filter(WikiPageLink.source_page_id == uuid.UUID(page["id"])).all()
    assert [str(link.target_document_id) for link in links] == [document["id"]]


# --- search -----------------------------------------------------------------


def test_search_matches_title_and_body_within_access(client, db):
    department, user = _space(db)
    headers = auth_headers(user)
    by_title = _create(client, headers, department, title="Vacation policy", content="General rules.").json()
    by_body = _create(client, headers, department, title="Misc", content="How to request vacation days in the portal.").json()
    _create(client, headers, department, title="Unrelated", content="Parking information.")

    hidden_department, hidden_editor = _space(db)
    _create(client, auth_headers(hidden_editor), hidden_department, title="Vacation secrets", content="vacation")

    results = client.get("/api/wiki/search", params={"q": "vacation"}, headers=headers).json()
    assert [r["id"] for r in results] == [by_title["id"], by_body["id"]]  # title match ranks first
    assert "vacation" in results[1]["snippet"].lower()
    assert "<b>" not in results[1]["snippet"]


# --- AI indexing and retrieval ----------------------------------------------


@pytest.fixture()
def bg_db(db, monkeypatch):
    """Same arrangement as tests/test_embedding_ingestion.py: point the
    background task's own SessionLocal() at the test's transactional session."""
    monkeypatch.setattr("app.database.SessionLocal", lambda: db)
    monkeypatch.setattr(db, "close", lambda: None)
    return db


def _raw_page(db, department, *, title="Page", content="some content", deleted=False, **extra):
    from datetime import datetime, timezone

    page = WikiPage(
        title=title,
        content=content,
        department_id=department.id,
        created_by="seed@example.com",
        updated_by="seed@example.com",
        deleted_at=datetime.now(timezone.utc) if deleted else None,
        **extra,
    )
    db.add(page)
    db.commit()
    return page


def test_embed_wiki_page_stores_chunks_and_replaces_them(bg_db, monkeypatch):
    fake = FakeEmbeddingProvider()
    monkeypatch.setattr("app.services.wiki_indexing.get_embedding_provider", lambda db: fake)
    department = Department(name=f"WikiDept-{uuid.uuid4()}")
    bg_db.add(department)
    bg_db.flush()
    page = _raw_page(bg_db, department, title="Leave policy", content="Twenty-five days per year.")

    embed_wiki_page(page.id)
    bg_db.refresh(page)
    assert (page.embedding_status, page.embedded_provider, page.embedded_model) == ("done", "fake", "fake-embed-1")
    chunks = bg_db.query(WikiPageChunk).filter(WikiPageChunk.page_id == page.id).all()
    assert len(chunks) == 1
    # The title is embedded along with the body, so a title-only match is retrievable.
    assert "Leave policy" in chunks[0].content and "Twenty-five days" in chunks[0].content

    page.content = "Thirty days per year."
    bg_db.commit()
    embed_wiki_page(page.id)
    chunks = bg_db.query(WikiPageChunk).filter(WikiPageChunk.page_id == page.id).all()
    assert len(chunks) == 1
    assert "Thirty days" in chunks[0].content


def test_embed_wiki_page_marks_failure_without_raising(bg_db, monkeypatch):
    def _boom(db):
        raise RuntimeError("no provider configured")

    monkeypatch.setattr("app.services.wiki_indexing.get_embedding_provider", _boom)
    department = Department(name=f"WikiDept-{uuid.uuid4()}")
    bg_db.add(department)
    bg_db.flush()
    page = _raw_page(bg_db, department)

    embed_wiki_page(page.id)
    bg_db.refresh(page)
    assert page.embedding_status == "failed"


def test_saving_marks_page_for_reembedding(client, db):
    department, user = _space(db)
    headers = auth_headers(user)
    page = _create(client, headers, department, content="v1").json()
    row = db.get(WikiPage, uuid.UUID(page["id"]))
    row.embedding_status = "done"
    db.commit()

    _save(client, headers, page, content="v2")
    db.refresh(row)
    assert row.embedding_status == "pending"


def test_backfill_embeds_pending_and_stale_pages_only(bg_db, monkeypatch):
    fake = FakeEmbeddingProvider()
    monkeypatch.setattr("app.scripts.backfill_embeddings.get_embedding_provider", lambda db: fake)
    monkeypatch.setattr("app.services.wiki_indexing.get_embedding_provider", lambda db: fake)
    department = Department(name=f"WikiDept-{uuid.uuid4()}")
    bg_db.add(department)
    bg_db.flush()
    pending = _raw_page(bg_db, department, title="Pending")
    stale = _raw_page(
        bg_db, department, title="Stale", embedding_status="done", embedded_provider="old", embedded_model="old-1"
    )
    current = _raw_page(
        bg_db, department, title="Current", embedding_status="done", embedded_provider="fake", embedded_model="fake-embed-1"
    )
    deleted = _raw_page(bg_db, department, title="Deleted", deleted=True)

    assert run_backfill(bg_db) == 2
    for page in (pending, stale, current, deleted):
        bg_db.refresh(page)
    assert (pending.embedding_status, stale.embedded_provider) == ("done", "fake")
    assert bg_db.query(WikiPageChunk).filter(WikiPageChunk.page_id == current.id).count() == 0
    assert deleted.embedding_status == "pending"
    assert run_backfill(bg_db) == 0


def _override_providers():
    embed = FakeEmbeddingProvider()
    gen = FakeGenerationProvider()
    app.dependency_overrides[get_embedding_provider_dep] = lambda: embed
    app.dependency_overrides[get_generation_provider_dep] = lambda: gen
    return embed, gen


def _seed_page_chunk(db, department, *, title, provider="fake", model="fake-embed-1", deleted=False):
    page = _raw_page(
        db,
        department,
        title=title,
        content="relevant content",
        deleted=deleted,
        embedding_status="done",
        embedded_provider=provider,
        embedded_model=model,
    )
    db.add(
        WikiPageChunk(
            page_id=page.id,
            chunk_index=0,
            content=f"{title}\n\nrelevant content",
            embedding_provider=provider,
            embedding_model=model,
            embedding=[0.1] * FAKE_DIMENSION,
        )
    )
    db.commit()
    return page


def test_ai_query_cites_accessible_wiki_pages_only(client, db):
    department, user = _space(db, GrantRole.reader)
    hidden_department, _ = _space(db)
    visible = _seed_page_chunk(db, department, title="Visible page")
    _seed_page_chunk(db, hidden_department, title="Hidden page")
    _seed_page_chunk(db, department, title="Deleted page", deleted=True)
    _seed_page_chunk(db, department, title="Other provider page", provider="old", model="old-1")

    embed, gen = _override_providers()
    resp = client.post("/api/ai/query", json={"question": "anything?"}, headers=auth_headers(user))

    assert resp.status_code == 200
    citations = resp.json()["citations"]
    assert [c["document_title"] for c in citations] == ["Visible page"]
    assert citations[0]["source_type"] == "page"
    assert citations[0]["page_id"] == str(visible.id)
    assert citations[0]["document_id"] is None
    # Nothing from an inaccessible, deleted or stale-provider page reached the LLM.
    prompt = gen.calls[0][1]
    assert 'From wiki page "Visible page"' in prompt
    for leaked in ("Hidden page", "Deleted page", "Other provider page"):
        assert leaked not in prompt


def test_ai_query_scope_filter_narrows_wiki_pages(client, db):
    department, user = _space(db, GrantRole.reader)
    other = Department(name=f"WikiDept-{uuid.uuid4()}")
    db.add(other)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.reader, department_id=other.id))
    db.commit()
    _seed_page_chunk(db, department, title="In scope")
    _seed_page_chunk(db, other, title="Out of scope")

    _override_providers()
    resp = client.post(
        "/api/ai/query",
        json={"question": "anything?", "scope": {"type": "department", "id": str(department.id)}},
        headers=auth_headers(user),
    )
    assert [c["document_title"] for c in resp.json()["citations"]] == ["In scope"]


def test_ai_query_with_only_inaccessible_pages_never_calls_providers(client, db):
    hidden_department, _ = _space(db)
    _seed_page_chunk(db, hidden_department, title="Hidden page")
    _, outsider = _space(db, None)

    embed, gen = _override_providers()
    resp = client.post("/api/ai/query", json={"question": "anything?"}, headers=auth_headers(outsider))
    assert resp.json()["citations"] == []
    assert embed.calls == []
    assert gen.calls == []


def test_ai_query_service_key_gets_no_wiki_pages(client, db):
    db.add(ApiKey(name="wiki-ai-service", hashed_key=hash_api_key("raw-wiki-ai-key"), key_prefix="raw-wiki-"))
    department = Department(name=f"WikiDept-{uuid.uuid4()}")
    db.add(department)
    db.flush()
    _seed_page_chunk(db, department, title="Service-invisible page")

    _override_providers()
    resp = client.post("/api/ai/query", json={"question": "anything?"}, headers={"Authorization": "Bearer raw-wiki-ai-key"})
    assert resp.status_code == 200
    assert "Service-invisible page" not in {c["document_title"] for c in resp.json()["citations"]}
