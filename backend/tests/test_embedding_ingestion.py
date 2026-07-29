import uuid

import pytest

from app.models import Department, Document, DocumentChunk, DocumentVersion
from app.services.chunking import chunk_text
from app.services.embedding_ingestion import embed_and_store_chunks

from tests.fakes import FakeEmbeddingProvider


@pytest.fixture()
def bg_db(db, monkeypatch):
    """embed_and_store_chunks opens its own SessionLocal() (it isn't part of
    the request DI graph — same as extract_and_store). Redirect that to the
    test's transactional `db` session so writes are visible to assertions
    and rolled back at teardown, and neutralize .close() so the fixture's
    own teardown can still close it once, normally."""
    monkeypatch.setattr("app.database.SessionLocal", lambda: db)
    monkeypatch.setattr(db, "close", lambda: None)
    return db


def _make_version(db, *, content_text="hello world", extraction_status="done"):
    department = Department(name=f"EmbedDept-{uuid.uuid4()}")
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
        extraction_status=extraction_status,
    )
    db.add(version)
    db.flush()
    document.current_version_id = version.id
    db.commit()
    return version


def test_creates_chunk_rows_matching_chunker_output(bg_db, monkeypatch):
    fake = FakeEmbeddingProvider()
    monkeypatch.setattr("app.services.embedding_ingestion.get_embedding_provider", lambda db: fake)

    content = "Paragraph one.\n\nParagraph two.\n\nParagraph three."
    version = _make_version(bg_db, content_text=content)

    embed_and_store_chunks(version.id)

    rows = bg_db.query(DocumentChunk).filter_by(document_version_id=version.id).order_by(DocumentChunk.chunk_index).all()
    expected = chunk_text(content)
    assert len(rows) == len(expected)
    for row, chunk in zip(rows, expected):
        assert row.content == chunk.content
        assert row.char_start == chunk.char_start
        assert row.char_end == chunk.char_end
        assert row.embedding_provider == "fake"
        assert row.embedding_model == "fake-embed-1"

    bg_db.refresh(version)
    assert version.embedding_status == "done"
    assert version.embedded_provider == "fake"
    assert version.embedded_model == "fake-embed-1"
    assert fake.calls  # provider was actually invoked


def test_skips_when_extraction_not_done(bg_db, monkeypatch):
    fake = FakeEmbeddingProvider()
    monkeypatch.setattr("app.services.embedding_ingestion.get_embedding_provider", lambda db: fake)

    version = _make_version(bg_db, content_text=None, extraction_status="pending")

    embed_and_store_chunks(version.id)

    bg_db.refresh(version)
    assert version.embedding_status == "skipped"
    assert bg_db.query(DocumentChunk).filter_by(document_version_id=version.id).count() == 0
    assert fake.calls == []  # never reached the provider


def test_reembed_replaces_not_appends(bg_db, monkeypatch):
    fake = FakeEmbeddingProvider()
    monkeypatch.setattr("app.services.embedding_ingestion.get_embedding_provider", lambda db: fake)

    version = _make_version(bg_db, content_text="Some content to chunk and embed twice.")

    embed_and_store_chunks(version.id)
    first_count = bg_db.query(DocumentChunk).filter_by(document_version_id=version.id).count()

    embed_and_store_chunks(version.id)
    second_count = bg_db.query(DocumentChunk).filter_by(document_version_id=version.id).count()

    assert first_count == second_count
    assert first_count > 0


def test_provider_failure_marks_status_failed_without_partial_rows(bg_db, monkeypatch):
    class BoomProvider:
        provider_name = "fake"
        model = "fake-embed-1"

        def embed(self, texts, *, input_type="document"):
            raise RuntimeError("network exploded")

    monkeypatch.setattr("app.services.embedding_ingestion.get_embedding_provider", lambda db: BoomProvider())

    version = _make_version(bg_db, content_text="Content that will fail to embed.")

    embed_and_store_chunks(version.id)

    bg_db.refresh(version)
    assert version.embedding_status == "failed"
    assert bg_db.query(DocumentChunk).filter_by(document_version_id=version.id).count() == 0
