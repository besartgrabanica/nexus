import hashlib
import os
import re
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from app.config import settings

CHUNK_SIZE = 1024 * 1024  # 1 MiB


def sanitize_filename(filename: str) -> str:
    name = os.path.basename(filename or "file")
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    return name or "file"


def document_dir(document_id: uuid.UUID) -> Path:
    return Path(settings.STORAGE_ROOT) / str(document_id)


def blob_path(checksum: str, filename: str) -> Path:
    """Where a file with this content lives: named after its sha256, so the
    same bytes uploaded twice — by anyone, to any document — are kept once.
    The (sanitized, lower-cased) extension is kept because text extraction
    and previews pick their handler from it."""
    ext = os.path.splitext(sanitize_filename(filename))[1].lower()[:16]
    return Path(settings.STORAGE_ROOT) / "blobs" / checksum[:2] / checksum[2:4] / f"{checksum}{ext}"


def _tmp_path() -> Path:
    tmp_dir = Path(settings.STORAGE_ROOT) / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    return tmp_dir / f"{uuid.uuid4()}.part"


def _commit_blob(tmp_path: Path, checksum: str, filename: str) -> str:
    target = blob_path(checksum, filename)
    if target.exists():
        tmp_path.unlink()  # already stored — this upload was a duplicate
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(tmp_path, target)  # same filesystem: atomic, never a half-written blob
    return str(target)


def display_filename(version) -> str:
    """The name to give a version's file when it is handed out."""
    if getattr(version, "filename", None):
        return version.filename
    stored = version.file_path.rsplit("/", 1)[-1]
    prefix = f"{version.id}_"
    return stored[len(prefix):] if stored.startswith(prefix) else stored


def is_blob(file_path: str) -> bool:
    return Path(settings.STORAGE_ROOT) / "blobs" in Path(file_path).parents


def save_version_file(document_id: uuid.UUID, version_id: uuid.UUID, upload_file: UploadFile) -> tuple[str, str, int]:
    """Streams upload_file to disk under STORAGE_ROOT, computing a sha256
    checksum incrementally and enforcing MAX_UPLOAD_SIZE_MB. Returns
    (file_path, checksum_hex, size_bytes). The file is stored by content
    (see blob_path); document_id/version_id are no longer part of the path."""
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    tmp_path = _tmp_path()

    hasher = hashlib.sha256()
    size = 0
    try:
        with open(tmp_path, "wb") as out:
            while chunk := upload_file.file.read(CHUNK_SIZE):
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"File exceeds the {settings.MAX_UPLOAD_SIZE_MB}MB limit",
                    )
                hasher.update(chunk)
                out.write(chunk)
        checksum = hasher.hexdigest()
        return _commit_blob(tmp_path, checksum, upload_file.filename or "file"), checksum, size
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def save_version_bytes(document_id: uuid.UUID, version_id: uuid.UUID, filename: str, data: bytes) -> tuple[str, str, int]:
    """Non-streaming counterpart to save_version_file, for callers that already
    have the full body in memory (e.g. the WOPI PutFile handler, whose request
    body Starlette has already buffered). Same storage, same
    MAX_UPLOAD_SIZE_MB enforcement."""
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds the {settings.MAX_UPLOAD_SIZE_MB}MB limit",
        )
    checksum = hashlib.sha256(data).hexdigest()
    tmp_path = _tmp_path()
    try:
        with open(tmp_path, "wb") as out:
            out.write(data)
        return _commit_blob(tmp_path, checksum, filename), checksum, len(data)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def remove_unreferenced_files(db, file_paths) -> int:
    """Deletes stored files no remaining version points at. Call after the
    versions that used them are gone (and flushed): content-addressed files
    can be shared by many versions, so a file goes only with its last user."""
    from app.models import DocumentVersion

    removed = 0
    for file_path in set(file_paths):
        if not file_path or db.query(DocumentVersion.id).filter(DocumentVersion.file_path == file_path).first() is not None:
            continue
        try:
            os.unlink(file_path)
            removed += 1
        except FileNotFoundError:
            pass
    return removed
