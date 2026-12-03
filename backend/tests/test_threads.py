import pytest
from fastapi import HTTPException

from app.core.auth_deps import Principal, hash_api_key
from app.core.permissions import check_thread_access, filter_threads_by_access, has_thread_access
from app.models import (
    ApiKey,
    Department,
    Document,
    Grant,
    GrantRole,
    PlatformSetting,
    Team,
    TeamMembership,
    Thread,
    ThreadDocument,
    ThreadParticipant,
    ThreadParticipantReason,
)

from tests.conftest import auth_headers, make_user


def _make_department(db, name="ThreadDept"):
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


def _make_thread(db, *, created_by, documents, title="Test thread"):
    thread = Thread(title=title, created_by=created_by.id)
    db.add(thread)
    db.flush()
    for document in documents:
        db.add(ThreadDocument(thread_id=thread.id, document_id=document.id, added_by=created_by.id))
    db.commit()
    db.refresh(thread)
    return thread


def _set_visibility_mode(db, mode: str):
    db.add(PlatformSetting(key="threads.visibility_mode", value_json=mode))
    db.commit()


def test_defaults_to_invite_only_and_explicit_participant_gets_access_without_document_access(db):
    creator = make_user(db, email="thread-creator1@example.com")
    participant = make_user(db, email="thread-participant1@example.com")
    department = _make_department(db, "InviteOnlyDept")
    document = _make_document(db, department_id=department.id)
    thread = _make_thread(db, created_by=creator, documents=[document])
    db.add(ThreadParticipant(thread_id=thread.id, user_id=participant.id, added_by=creator.id))
    db.commit()

    # participant has zero access to the underlying document, yet is invited.
    assert has_thread_access(db, Principal(user=participant), thread) is True


def test_invite_only_mode_denies_document_accessor_without_invite(db):
    creator = make_user(db, email="thread-creator2@example.com")
    accessor = make_user(db, email="thread-accessor2@example.com")
    department = _make_department(db, "InviteOnlyDenyDept")
    document = _make_document(db, department_id=department.id)
    db.add(Grant(user_id=accessor.id, role=GrantRole.reader, department_id=department.id))
    db.commit()
    thread = _make_thread(db, created_by=creator, documents=[document])

    # accessor can see the document but was never invited, and mode defaults
    # to invite_only, so they must NOT have thread access.
    assert has_thread_access(db, Principal(user=accessor), thread) is False
    with pytest.raises(HTTPException) as exc_info:
        check_thread_access(db, Principal(user=accessor), thread)
    assert exc_info.value.status_code == 403


def test_document_access_mode_grants_access_via_document_permission(db):
    creator = make_user(db, email="thread-creator3@example.com")
    accessor = make_user(db, email="thread-accessor3@example.com")
    department = _make_department(db, "DocAccessDept")
    document = _make_document(db, department_id=department.id)
    db.add(Grant(user_id=accessor.id, role=GrantRole.reader, department_id=department.id))
    db.commit()
    thread = _make_thread(db, created_by=creator, documents=[document])
    _set_visibility_mode(db, "document_access")

    assert has_thread_access(db, Principal(user=accessor), thread) is True


def test_document_access_mode_still_denies_when_neither_invited_nor_document_accessible(db):
    creator = make_user(db, email="thread-creator4@example.com")
    outsider = make_user(db, email="thread-outsider4@example.com")
    department = _make_department(db, "DocAccessDenyDept")
    document = _make_document(db, department_id=department.id)
    thread = _make_thread(db, created_by=creator, documents=[document])
    _set_visibility_mode(db, "document_access")

    assert has_thread_access(db, Principal(user=outsider), thread) is False


def test_team_participant_reaches_members_not_non_members(db):
    creator = make_user(db, email="thread-creator5@example.com")
    member = make_user(db, email="thread-member5@example.com")
    non_member = make_user(db, email="thread-nonmember5@example.com")
    department = _make_department(db, "TeamParticipantDept")
    document = _make_document(db, department_id=department.id)
    team = _make_team(db, "Thread Test Team", member)
    thread = _make_thread(db, created_by=creator, documents=[document])
    db.add(ThreadParticipant(thread_id=thread.id, team_id=team.id, added_by=creator.id))
    db.commit()

    assert has_thread_access(db, Principal(user=member), thread) is True
    assert has_thread_access(db, Principal(user=non_member), thread) is False


def test_tool_wide_roles_and_service_thread_access(db):
    creator = make_user(db, email="thread-creator6@example.com")
    department = _make_department(db, "SuperadminDept")
    document = _make_document(db, department_id=department.id)
    thread = _make_thread(db, created_by=creator, documents=[document])
    superadmin = make_user(db, email="thread-superadmin6@example.com", superadmin=True)
    db.commit()

    # Administrators manage the tool; they are not let into discussions.
    assert has_thread_access(db, Principal(user=superadmin), thread) is False
    # Auditors can read any thread, but not take part in it.
    auditor = make_user(db, email="thread-auditor6@example.com", auditor=True)
    assert has_thread_access(db, Principal(user=auditor), thread) is True
    assert has_thread_access(db, Principal(user=auditor), thread, write=True) is False

    api_key = ApiKey(name="thread-test-service", hashed_key=hash_api_key("thread-service-raw-key"), key_prefix="thread-serv")
    db.add(api_key)
    db.commit()
    assert has_thread_access(db, Principal(api_key=api_key), thread) is True


def test_filter_threads_by_access_invite_only_returns_only_participant_threads(db):
    creator = make_user(db, email="thread-creator7@example.com")
    user = make_user(db, email="thread-user7@example.com")
    department = _make_department(db, "FilterInviteOnlyDept")
    doc_a = _make_document(db, department_id=department.id, title="A")
    doc_b = _make_document(db, department_id=department.id, title="B")
    thread_a = _make_thread(db, created_by=creator, documents=[doc_a], title="Thread A")
    thread_b = _make_thread(db, created_by=creator, documents=[doc_b], title="Thread B")
    db.add(ThreadParticipant(thread_id=thread_a.id, user_id=user.id, added_by=creator.id))
    # user also has full document access to thread_b's document, but no invite —
    # in invite_only (default) mode this must NOT surface thread_b.
    db.add(Grant(user_id=user.id, role=GrantRole.manager, department_id=department.id))
    db.commit()

    results = filter_threads_by_access(db.query(Thread), Principal(user=user), db).all()
    result_ids = {t.id for t in results}
    assert thread_a.id in result_ids
    assert thread_b.id not in result_ids


def test_filter_threads_by_access_document_access_mode_adds_document_reachable_threads(db):
    creator = make_user(db, email="thread-creator8@example.com")
    user = make_user(db, email="thread-user8@example.com")
    department = _make_department(db, "FilterDocAccessDept")
    hidden_department = _make_department(db, "FilterDocAccessHiddenDept")
    doc_a = _make_document(db, department_id=department.id, title="A")
    doc_hidden = _make_document(db, department_id=hidden_department.id, title="Hidden")
    thread_a = _make_thread(db, created_by=creator, documents=[doc_a], title="Thread A")
    thread_hidden = _make_thread(db, created_by=creator, documents=[doc_hidden], title="Thread Hidden")
    db.add(Grant(user_id=user.id, role=GrantRole.reader, department_id=department.id))
    db.commit()
    _set_visibility_mode(db, "document_access")

    results = filter_threads_by_access(db.query(Thread), Principal(user=user), db).all()
    result_ids = {t.id for t in results}
    assert thread_a.id in result_ids
    assert thread_hidden.id not in result_ids


def test_filter_threads_by_access_for_tool_wide_roles(db):
    creator = make_user(db, email="thread-creator9@example.com")
    department = _make_department(db, "FilterSuperadminDept")
    document = _make_document(db, department_id=department.id)
    thread = _make_thread(db, created_by=creator, documents=[document])
    superadmin = make_user(db, email="thread-superadmin9@example.com", superadmin=True)
    db.commit()

    results = filter_threads_by_access(db.query(Thread), Principal(user=superadmin), db).all()
    assert thread.id not in {t.id for t in results}

    auditor = make_user(db, email="thread-auditor9@example.com", auditor=True)
    results = filter_threads_by_access(db.query(Thread), Principal(user=auditor), db).all()
    assert thread.id in {t.id for t in results}


# --- HTTP-level tests (router, schemas, mention fan-out) --------------------


def test_create_thread_requires_viewer_access_to_every_document(client, db):
    user = make_user(db, email="thread-http-creator1@example.com")
    visible_department = _make_department(db, "HttpVisibleDept")
    hidden_department = _make_department(db, "HttpHiddenDept")
    visible_doc = _make_document(db, department_id=visible_department.id, title="Visible")
    hidden_doc = _make_document(db, department_id=hidden_department.id, title="Hidden")
    db.add(Grant(user_id=user.id, role=GrantRole.reader, department_id=visible_department.id))
    db.commit()

    resp = client.post(
        "/api/threads",
        json={"title": "T", "document_ids": [str(visible_doc.id), str(hidden_doc.id)]},
        headers=auth_headers(user),
    )
    assert resp.status_code == 403


def test_create_thread_rejects_empty_document_ids(client, db):
    user = make_user(db, email="thread-http-creator2@example.com")
    db.commit()

    resp = client.post("/api/threads", json={"title": "T", "document_ids": []}, headers=auth_headers(user))
    assert resp.status_code == 422


def test_create_thread_makes_creator_an_explicit_participant(client, db):
    user = make_user(db, email="thread-http-creator3@example.com")
    department = _make_department(db, "HttpCreatorDept")
    document = _make_document(db, department_id=department.id)
    db.add(Grant(user_id=user.id, role=GrantRole.reader, department_id=department.id))
    db.commit()

    resp = client.post(
        "/api/threads", json={"title": "T", "document_ids": [str(document.id)]}, headers=auth_headers(user)
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["created_by"] == str(user.id)
    assert len(body["documents"]) == 1
    assert any(p["user_id"] == str(user.id) for p in body["participants"])

    # Even in invite_only mode, the creator (who has no other grant here
    # beyond viewer on the document) can still see their own thread.
    thread_id = body["id"]
    assert client.get(f"/api/threads/{thread_id}", headers=auth_headers(user)).status_code == 200


def test_remove_last_document_is_rejected(client, db):
    creator = make_user(db, email="thread-http-lastdoc@example.com")
    department = _make_department(db, "HttpLastDocDept")
    document = _make_document(db, department_id=department.id)
    db.add(Grant(user_id=creator.id, role=GrantRole.reader, department_id=department.id))
    db.commit()

    thread_id = client.post(
        "/api/threads", json={"title": "T", "document_ids": [str(document.id)]}, headers=auth_headers(creator)
    ).json()["id"]
    thread_document_id = client.get(f"/api/threads/{thread_id}", headers=auth_headers(creator)).json()["documents"][0]["id"]

    resp = client.delete(f"/api/threads/{thread_id}/documents/{thread_document_id}", headers=auth_headers(creator))
    assert resp.status_code == 400


def test_any_accessor_can_add_participant_only_creator_or_superadmin_can_remove(client, db):
    creator = make_user(db, email="thread-http-manage-creator@example.com")
    other_participant = make_user(db, email="thread-http-manage-other@example.com")
    target = make_user(db, email="thread-http-manage-target@example.com")
    department = _make_department(db, "HttpManageDept")
    document = _make_document(db, department_id=department.id)
    db.add(Grant(user_id=creator.id, role=GrantRole.reader, department_id=department.id))
    db.commit()

    thread_id = client.post(
        "/api/threads", json={"title": "T", "document_ids": [str(document.id)]}, headers=auth_headers(creator)
    ).json()["id"]
    client.post(
        f"/api/threads/{thread_id}/participants", json={"user_id": str(other_participant.id)}, headers=auth_headers(creator)
    )

    # any accessor (not just the creator) can invite someone else.
    resp = client.post(
        f"/api/threads/{thread_id}/participants", json={"user_id": str(target.id)}, headers=auth_headers(other_participant)
    )
    assert resp.status_code == 200
    participant_id = resp.json()["id"]

    # a non-creator accessor cannot remove a participant.
    resp = client.delete(
        f"/api/threads/{thread_id}/participants/{participant_id}", headers=auth_headers(other_participant)
    )
    assert resp.status_code == 403

    resp = client.delete(f"/api/threads/{thread_id}/participants/{participant_id}", headers=auth_headers(creator))
    assert resp.status_code == 204


def test_mention_creates_auto_participant_and_grants_access(client, db):
    creator = make_user(db, email="thread-http-mention-creator@example.com")
    mentioned = make_user(db, email="thread-http-mentioned@example.com")
    department = _make_department(db, "HttpMentionDept")
    document = _make_document(db, department_id=department.id)
    db.add(Grant(user_id=creator.id, role=GrantRole.reader, department_id=department.id))
    db.commit()

    thread_id = client.post(
        "/api/threads", json={"title": "T", "document_ids": [str(document.id)]}, headers=auth_headers(creator)
    ).json()["id"]

    # not yet a participant, and has zero document access — must be denied.
    assert client.get(f"/api/threads/{thread_id}", headers=auth_headers(mentioned)).status_code == 403

    resp = client.post(
        f"/api/threads/{thread_id}/messages",
        json={"body": "hey @mentioned", "mentioned_user_ids": [str(mentioned.id)]},
        headers=auth_headers(creator),
    )
    assert resp.status_code == 200
    mention_ids = {m["user_id"] for m in resp.json()["mentions"]}
    assert str(mentioned.id) in mention_ids

    participants = client.get(f"/api/threads/{thread_id}/participants", headers=auth_headers(creator)).json()
    mentioned_row = next(p for p in participants if p["user_id"] == str(mentioned.id))
    assert mentioned_row["added_reason"] == ThreadParticipantReason.auto_mention.value

    assert client.get(f"/api/threads/{thread_id}", headers=auth_headers(mentioned)).status_code == 200


def test_mention_team_creates_exactly_one_participant_row(client, db):
    creator = make_user(db, email="thread-http-team-mention-creator@example.com")
    member_a = make_user(db, email="thread-http-team-member-a@example.com")
    member_b = make_user(db, email="thread-http-team-member-b@example.com")
    department = _make_department(db, "HttpTeamMentionDept")
    document = _make_document(db, department_id=department.id)
    db.add(Grant(user_id=creator.id, role=GrantRole.reader, department_id=department.id))
    team = _make_team(db, "Http Mention Team", member_a, member_b)
    db.commit()

    thread_id = client.post(
        "/api/threads", json={"title": "T", "document_ids": [str(document.id)]}, headers=auth_headers(creator)
    ).json()["id"]

    resp = client.post(
        f"/api/threads/{thread_id}/messages",
        json={"body": "hey team", "mentioned_team_ids": [str(team.id)]},
        headers=auth_headers(creator),
    )
    assert resp.status_code == 200

    participants = client.get(f"/api/threads/{thread_id}/participants", headers=auth_headers(creator)).json()
    team_rows = [p for p in participants if p["team_id"] == str(team.id)]
    assert len(team_rows) == 1

    assert client.get(f"/api/threads/{thread_id}", headers=auth_headers(member_a)).status_code == 200
    assert client.get(f"/api/threads/{thread_id}", headers=auth_headers(member_b)).status_code == 200


def test_posting_message_creates_audit_event_per_attached_document(client, db):
    creator = make_user(db, email="thread-http-audit-creator@example.com")
    department = _make_department(db, "HttpAuditDept")
    doc_a = _make_document(db, department_id=department.id, title="A")
    doc_b = _make_document(db, department_id=department.id, title="B")
    db.add(Grant(user_id=creator.id, role=GrantRole.manager, department_id=department.id))
    db.commit()

    thread_id = client.post(
        "/api/threads", json={"title": "T", "document_ids": [str(doc_a.id), str(doc_b.id)]}, headers=auth_headers(creator)
    ).json()["id"]

    client.post(f"/api/threads/{thread_id}/messages", json={"body": "hello"}, headers=auth_headers(creator))

    for doc in (doc_a, doc_b):
        events = client.get(f"/api/documents/{doc.id}/audit", headers=auth_headers(creator)).json()
        assert any(e["event_type"] == "thread_message_posted" for e in events)


def test_mention_email_is_dry_run_logged(client, db, caplog):
    creator = make_user(db, email="thread-http-email-creator@example.com")
    mentioned = make_user(db, email="thread-http-email-mentioned@example.com")
    department = _make_department(db, "HttpEmailDept")
    document = _make_document(db, department_id=department.id)
    db.add(Grant(user_id=creator.id, role=GrantRole.reader, department_id=department.id))
    db.commit()

    thread_id = client.post(
        "/api/threads", json={"title": "T", "document_ids": [str(document.id)]}, headers=auth_headers(creator)
    ).json()["id"]

    with caplog.at_level("INFO", logger="nexus.notifications"):
        resp = client.post(
            f"/api/threads/{thread_id}/messages",
            json={"body": "hey", "mentioned_user_ids": [str(mentioned.id)]},
            headers=auth_headers(creator),
        )
    assert resp.status_code == 200
    assert any("SMTP not configured" in r.message for r in caplog.records)
    assert any(mentioned.email in r.message for r in caplog.records)


def test_toggling_platform_setting_changes_thread_visibility_live(client, db):
    superadmin = make_user(db, email="thread-http-toggle-superadmin@example.com", superadmin=True)
    creator = make_user(db, email="thread-http-toggle-creator@example.com")
    accessor = make_user(db, email="thread-http-toggle-accessor@example.com")
    department = _make_department(db, "HttpToggleDept")
    document = _make_document(db, department_id=department.id)
    db.add(Grant(user_id=creator.id, role=GrantRole.reader, department_id=department.id))
    db.add(Grant(user_id=accessor.id, role=GrantRole.reader, department_id=department.id))
    db.commit()

    thread_id = client.post(
        "/api/threads", json={"title": "T", "document_ids": [str(document.id)]}, headers=auth_headers(creator)
    ).json()["id"]

    assert client.get(f"/api/threads/{thread_id}", headers=auth_headers(accessor)).status_code == 403

    resp = client.put(
        "/admin/platform-settings", json={"threads.visibility_mode": "document_access"}, headers=auth_headers(superadmin)
    )
    assert resp.status_code == 200

    assert client.get(f"/api/threads/{thread_id}", headers=auth_headers(accessor)).status_code == 200
