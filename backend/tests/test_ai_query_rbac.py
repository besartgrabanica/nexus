import uuid
from datetime import datetime, timezone

from app.core.auth_deps import hash_api_key
from app.main import app
from app.models import (
    ApiKey,
    Department,
    Division,
    Document,
    DocumentChunk,
    DocumentVersion,
    Grant,
    GrantRole,
    Project,
    ProjectDepartment,
)
from app.routers.ai_query import get_embedding_provider_dep, get_generation_provider_dep

from tests.conftest import auth_headers, make_user
from tests.fakes import FAKE_DIMENSION, FakeEmbeddingProvider, FakeGenerationProvider


def _override_providers():
    embed = FakeEmbeddingProvider()
    gen = FakeGenerationProvider()
    app.dependency_overrides[get_embedding_provider_dep] = lambda: embed
    app.dependency_overrides[get_generation_provider_dep] = lambda: gen
    return embed, gen


def _seed_chunk(
    db,
    *,
    department_id=None,
    project_id=None,
    division_id=None,
    title,
    content="relevant content about the matter in question",
    embedded_provider="fake",
    embedded_model="fake-embed-1",
    deleted=False,
):
    document = Document(
        title=title,
        doc_type="policy",
        department_id=department_id,
        project_id=project_id,
        division_id=division_id,
        deleted_at=datetime.now(timezone.utc) if deleted else None,
    )
    db.add(document)
    db.flush()
    version = DocumentVersion(
        id=uuid.uuid4(),
        document_id=document.id,
        version_number=1,
        file_path="/dev/null",
        mime_type="text/plain",
        checksum="x" * 64,
        size_bytes=len(content),
        created_by="seed@example.com",
        content_text=content,
        extraction_status="done",
        embedding_status="done",
        embedded_provider=embedded_provider,
        embedded_model=embedded_model,
    )
    db.add(version)
    db.flush()
    document.current_version_id = version.id
    db.add(
        DocumentChunk(
            document_version_id=version.id,
            chunk_index=0,
            content=content,
            embedding_provider=embedded_provider,
            embedding_model=embedded_model,
            embedding=[0.1] * FAKE_DIMENSION,
        )
    )
    db.commit()
    return document


def test_no_grants_returns_empty_and_never_calls_providers(client, db):
    user = make_user(db, email="nogrants@example.com")
    department = Department(name="NoGrantDept")
    db.add(department)
    db.flush()
    _seed_chunk(db, department_id=department.id, title="Secret Doc")

    embed, gen = _override_providers()
    resp = client.post("/api/ai/query", json={"question": "what is in the secret doc?"}, headers=auth_headers(user))

    assert resp.status_code == 200
    assert resp.json()["citations"] == []
    # The core safety property: with nothing accessible, neither provider is
    # ever invoked — filtering happens strictly before generation, not after.
    assert embed.calls == []
    assert gen.calls == []


def test_division_inherits_department_grant(client, db):
    user = make_user(db, email="divinherit@example.com")
    department = Department(name="InheritDept")
    db.add(department)
    db.flush()
    division = Division(name="InheritDiv", department_id=department.id)
    db.add(division)
    db.add(Grant(user_id=user.id, role=GrantRole.reader, department_id=department.id))
    db.commit()
    _seed_chunk(db, division_id=division.id, title="Division Doc")

    _override_providers()
    resp = client.post("/api/ai/query", json={"question": "anything?"}, headers=auth_headers(user))

    titles = {c["document_title"] for c in resp.json()["citations"]}
    assert "Division Doc" in titles


def test_department_grant_does_not_leak_into_m2m_linked_project(client, db):
    user = make_user(db, email="m2mleak@example.com")
    department = Department(name="M2MDept")
    project = Project(name="M2MProject")
    db.add_all([department, project])
    db.flush()
    db.add(ProjectDepartment(project_id=project.id, department_id=department.id))
    db.add(Grant(user_id=user.id, role=GrantRole.editor, department_id=department.id))
    db.commit()

    _seed_chunk(db, department_id=department.id, title="Department Doc")
    _seed_chunk(db, project_id=project.id, title="Linked Project Doc")

    _override_providers()
    resp = client.post("/api/ai/query", json={"question": "anything?"}, headers=auth_headers(user))

    titles = {c["document_title"] for c in resp.json()["citations"]}
    assert "Department Doc" in titles
    assert "Linked Project Doc" not in titles


def test_administrator_gets_nothing_and_auditor_everything(client, db):
    administrator = make_user(db, email="superadmin-ai@example.com", superadmin=True)
    auditor = make_user(db, email="auditor-ai@example.com", auditor=True)
    department = Department(name="SuperDept")
    db.add(department)
    db.flush()
    _seed_chunk(db, department_id=department.id, title="Ungranted Doc")
    db.commit()

    _override_providers()
    resp = client.post("/api/ai/query", json={"question": "anything?"}, headers=auth_headers(administrator))
    assert "Ungranted Doc" not in {c["document_title"] for c in resp.json()["citations"]}

    resp = client.post("/api/ai/query", json={"question": "anything?"}, headers=auth_headers(auditor))
    assert "Ungranted Doc" in {c["document_title"] for c in resp.json()["citations"]}


def test_service_principal_bypasses_everything(client, db):
    api_key = ApiKey(name="ai-service", hashed_key=hash_api_key("raw-ai-service-key"), key_prefix="raw-ai-se")
    db.add(api_key)
    department = Department(name="ServiceDept")
    db.add(department)
    db.flush()
    _seed_chunk(db, department_id=department.id, title="Service Doc")
    db.commit()

    _override_providers()
    resp = client.post(
        "/api/ai/query", json={"question": "anything?"}, headers={"Authorization": "Bearer raw-ai-service-key"}
    )

    titles = {c["document_title"] for c in resp.json()["citations"]}
    assert "Service Doc" in titles


def test_soft_deleted_document_never_retrieved(client, db):
    user = make_user(db, email="softdelete@example.com")
    department = Department(name="SoftDeleteDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.manager, department_id=department.id))
    db.commit()
    _seed_chunk(db, department_id=department.id, title="Deleted Doc", deleted=True)

    _override_providers()
    resp = client.post("/api/ai/query", json={"question": "anything?"}, headers=auth_headers(user))

    assert resp.json()["citations"] == []


def test_stale_provider_chunks_excluded_mid_backfill(client, db):
    user = make_user(db, email="staleprovider@example.com")
    department = Department(name="StaleDept")
    db.add(department)
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.reader, department_id=department.id))
    db.commit()
    # Fully accessible, but embedded under a provider that isn't the active one.
    _seed_chunk(db, department_id=department.id, title="Stale Doc", embedded_provider="old-provider", embedded_model="old-model")

    _override_providers()
    resp = client.post("/api/ai/query", json={"question": "anything?"}, headers=auth_headers(user))

    assert resp.json()["citations"] == []


def test_scope_narrowing_cannot_escalate_access(client, db):
    user = make_user(db, email="scopeescalate@example.com")
    allowed_dept = Department(name="AllowedDept")
    other_project = Project(name="OtherProject")
    db.add_all([allowed_dept, other_project])
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.reader, department_id=allowed_dept.id))
    db.commit()
    _seed_chunk(db, project_id=other_project.id, title="Other Project Doc")

    _override_providers()
    resp = client.post(
        "/api/ai/query",
        json={"question": "anything?", "scope": {"type": "project", "id": str(other_project.id)}},
        headers=auth_headers(user),
    )

    # Requesting a scope the caller has no grant on must not widen access —
    # the RBAC filter and the requested scope intersect, they don't union.
    assert resp.json()["citations"] == []


def test_ai_query_is_rbac_filtered_end_to_end(client, db):
    user = make_user(db, email="e2erbac@example.com")
    visible_dept = Department(name="VisibleDept")
    hidden_dept = Department(name="HiddenDept")
    db.add_all([visible_dept, hidden_dept])
    db.flush()
    db.add(Grant(user_id=user.id, role=GrantRole.reader, department_id=visible_dept.id))
    db.commit()
    _seed_chunk(db, department_id=visible_dept.id, title="Visible Match", content="unique_ai_query_token content")
    _seed_chunk(db, department_id=hidden_dept.id, title="Hidden Match", content="unique_ai_query_token content")

    embed, _ = _override_providers()
    resp = client.post("/api/ai/query", json={"question": "unique_ai_query_token"}, headers=auth_headers(user))

    titles = {c["document_title"] for c in resp.json()["citations"]}
    assert "Visible Match" in titles
    assert "Hidden Match" not in titles
    assert embed.calls  # this scenario does have accessible docs, so the provider IS reached
