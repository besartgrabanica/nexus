from app.main import app
from app.models import Department, Grant, GrantRole
from app.routers.ai_query import get_embedding_provider_dep, get_generation_provider_dep

from tests.conftest import auth_headers, make_user
from tests.fakes import FakeEmbeddingProvider, FakeGenerationProvider
from tests.test_ai_query_rbac import _seed_chunk


def _override_providers(answer="A fake generated answer."):
    embed = FakeEmbeddingProvider()
    gen = FakeGenerationProvider(answer=answer)
    app.dependency_overrides[get_embedding_provider_dep] = lambda: embed
    app.dependency_overrides[get_generation_provider_dep] = lambda: gen
    return embed, gen


def test_happy_path_returns_answer_and_citations(client, db):
    user = make_user(db, email="happypath@example.com")
    department = Department(name="HappyPathDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.viewer, department_id=department.id))
    db.commit()
    _seed_chunk(db, department_id=department.id, title="Handbook")

    _override_providers(answer="Here is the answer, based on the handbook.")
    resp = client.post("/api/ai/query", json={"question": "What does the handbook say?"}, headers=auth_headers(user))

    assert resp.status_code == 200
    body = resp.json()
    assert body["answer"] == "Here is the answer, based on the handbook."
    assert len(body["citations"]) == 1
    citation = body["citations"][0]
    assert citation["document_title"] == "Handbook"
    assert citation["chunk_index"] == 0
    assert "snippet" in citation


def test_empty_question_is_rejected(client, db):
    user = make_user(db, email="emptyq@example.com")
    _override_providers()

    resp = client.post("/api/ai/query", json={"question": ""}, headers=auth_headers(user))

    assert resp.status_code == 422


def test_oversized_question_is_rejected(client, db):
    user = make_user(db, email="oversizedq@example.com")
    _override_providers()

    resp = client.post("/api/ai/query", json={"question": "x" * 2001}, headers=auth_headers(user))

    assert resp.status_code == 422


def test_unauthenticated_request_is_rejected(client, db):
    _override_providers()

    resp = client.post("/api/ai/query", json={"question": "anything?"})

    assert resp.status_code == 401
