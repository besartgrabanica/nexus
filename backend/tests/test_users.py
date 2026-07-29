from tests.conftest import auth_headers, make_user


def test_search_requires_auth(client, db):
    resp = client.get("/api/users/search?q=jane")
    assert resp.status_code == 401


def test_search_matches_email_and_name(client, db):
    requester = make_user(db, email="searcher@example.com")
    make_user(db, email="jane.doe@example.com")
    db.commit()

    resp = client.get("/api/users/search?q=jane", headers=auth_headers(requester))
    assert resp.status_code == 200
    emails = {u["email"] for u in resp.json()}
    assert "jane.doe@example.com" in emails
    # Minimal fields only — no is_active/is_superadmin exposed.
    assert set(resp.json()[0].keys()) == {"id", "email", "username", "full_name"}


def test_search_matches_username(client, db):
    requester = make_user(db, email="searcher-username@example.com")
    make_user(db, email="unrelated-email@example.com", username="quirky_handle")
    db.commit()

    resp = client.get("/api/users/search?q=quirky", headers=auth_headers(requester))
    assert resp.status_code == 200
    emails = {u["email"] for u in resp.json()}
    assert "unrelated-email@example.com" in emails


def test_search_too_short_query_returns_empty(client, db):
    requester = make_user(db, email="shortq@example.com")
    resp = client.get("/api/users/search?q=j", headers=auth_headers(requester))
    assert resp.status_code == 200
    assert resp.json() == []


def test_search_results_are_capped(client, db):
    requester = make_user(db, email="capsearch@example.com")
    for i in range(25):
        make_user(db, email=f"capuser{i}@matchme.example.com")
    db.commit()

    resp = client.get("/api/users/search?q=matchme", headers=auth_headers(requester))
    assert resp.status_code == 200
    assert len(resp.json()) <= 20


def test_search_excludes_inactive_users(client, db):
    requester = make_user(db, email="activesearch@example.com")
    make_user(db, email="inactive-target@example.com", active=False)
    db.commit()

    resp = client.get("/api/users/search?q=inactive-target", headers=auth_headers(requester))
    assert resp.status_code == 200
    assert resp.json() == []
