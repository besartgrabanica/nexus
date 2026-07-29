import uuid

import pytest

from app.models import Department, Document, DocumentChunk, DocumentVersion
from app.scripts.backfill_embeddings import run

from tests.fakes import FakeEmbeddingProvider


@pytest.fixture()
def bg_db(db, monkeypatch):
    """Same rationale as tests/test_embedding_ingestion.py's bg_db fixture:
    both run() and the embed_and_store_chunks() it calls open their own
    SessionLocal() — redirect that to the test's transactional session."""
    monkeypatch.setattr("app.database.SessionLocal", lambda: db)
    monkeypatch.setattr(db, "close", lambda: None)
    return db


def _patch_provider(monkeypatch, fake):
    # Both the backfill script's "what's the target provider" lookup and
    # embed_and_store_chunks' own lookup must resolve to the same instance,
    # or the target-provider filter and what actually gets written diverge.
    monkeypatch.setattr("app.scripts.backfill_embeddings.get_embedding_provider", lambda db: fake)
    monkeypatch.setattr("app.services.embedding_ingestion.get_embedding_provider", lambda db: fake)


def _make_version(db, *, content_text="hello world", embedding_status="pending", embedded_provider=None, embedded_model=None):
    department = Department(name=f"BackfillDept-{uuid.uuid4()}")
    db.add(department)
    db.flush()
    document = Document(title="Doc", doc_type="policy", department_id=department.id)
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
        extraction_status="done",
        embedding_status=embedding_status,
        embedded_provider=embedded_provider,
        embedded_model=embedded_model,
    )
    db.add(version)
    db.flush()
    document.current_version_id = version.id
    db.commit()
    return version


def test_picks_up_pending_versions(bg_db, monkeypatch):
    fake = FakeEmbeddingProvider()
    _patch_provider(monkeypatch, fake)

    versions = [_make_version(bg_db, content_text=f"content number {i}") for i in range(3)]

    processed = run(db=bg_db, batch_size=2)

    assert processed == 3
    for v in versions:
        bg_db.refresh(v)
        assert v.embedding_status == "done"
        assert v.embedded_provider == "fake"
        assert bg_db.query(DocumentChunk).filter_by(document_version_id=v.id).count() > 0


def test_batching_processes_every_version_exactly_once(bg_db, monkeypatch):
    fake = FakeEmbeddingProvider()
    _patch_provider(monkeypatch, fake)

    versions = [_make_version(bg_db, content_text=f"unique content block {i}") for i in range(7)]

    processed = run(db=bg_db, batch_size=2)

    assert processed == 7
    for v in versions:
        bg_db.refresh(v)
        assert v.embedding_status == "done"
        rows = bg_db.query(DocumentChunk).filter_by(document_version_id=v.id).all()
        assert len(rows) == 1  # one short paragraph each — not doubled by a repeated batch


def test_stale_provider_versions_are_reembedded(bg_db, monkeypatch):
    fake = FakeEmbeddingProvider()
    _patch_provider(monkeypatch, fake)

    version = _make_version(
        bg_db, content_text="content embedded under an old provider", embedding_status="done",
        embedded_provider="old-provider", embedded_model="old-model",
    )
    bg_db.add(
        DocumentChunk(
            document_version_id=version.id,
            chunk_index=0,
            content="stale chunk",
            embedding_provider="old-provider",
            embedding_model="old-model",
            embedding=[0.0] * 1024,
        )
    )
    bg_db.commit()

    processed = run(db=bg_db, batch_size=10)

    assert processed == 1
    bg_db.refresh(version)
    assert version.embedded_provider == "fake"
    assert version.embedded_model == "fake-embed-1"
    rows = bg_db.query(DocumentChunk).filter_by(document_version_id=version.id).all()
    assert len(rows) == 1
    assert rows[0].embedding_provider == "fake"


def test_already_current_versions_are_skipped(bg_db, monkeypatch):
    fake = FakeEmbeddingProvider()
    _patch_provider(monkeypatch, fake)

    _make_version(
        bg_db, content_text="already embedded", embedding_status="done",
        embedded_provider="fake", embedded_model="fake-embed-1",
    )

    processed = run(db=bg_db, batch_size=10)

    assert processed == 0
    assert fake.calls == []


def test_per_version_failure_does_not_abort_the_batch(bg_db, monkeypatch):
    class SelectiveFailProvider(FakeEmbeddingProvider):
        def embed(self, texts, *, input_type="document"):
            if any("FAIL_MARKER" in t for t in texts):
                raise RuntimeError("simulated provider failure")
            return super().embed(texts, input_type=input_type)

    fake = SelectiveFailProvider()
    _patch_provider(monkeypatch, fake)

    good_a = _make_version(bg_db, content_text="a perfectly fine document")
    bad = _make_version(bg_db, content_text="this one has a FAIL_MARKER in it")
    good_b = _make_version(bg_db, content_text="another perfectly fine document")

    processed = run(db=bg_db, batch_size=10)

    assert processed == 3
    bg_db.refresh(good_a)
    bg_db.refresh(bad)
    bg_db.refresh(good_b)
    assert good_a.embedding_status == "done"
    assert good_b.embedding_status == "done"
    assert bad.embedding_status == "failed"
