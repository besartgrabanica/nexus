import hashlib
import os
import re
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from app.config import settings

CHUNK_SIZE = 1024 * 1024  # 1 MiB


def _sanitize_filename(filename: str) -> str:
    name = os.path.basename(filename or "file")
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    return name or "file"


def document_dir(document_id: uuid.UUID) -> Path:
    return Path(settings.STORAGE_ROOT) / str(document_id)


def save_version_file(document_id: uuid.UUID, version_id: uuid.UUID, upload_file: UploadFile) -> tuple[str, str, int]:
    """Streams upload_file to disk under STORAGE_ROOT, computing a sha256
    checksum incrementally and enforcing MAX_UPLOAD_SIZE_MB. Returns
    (file_path, checksum_hex, size_bytes). Never overwrites an existing
    version file — the version_id-prefixed filename guarantees uniqueness."""
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    target_dir = document_dir(document_id)
    target_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{version_id}_{_sanitize_filename(upload_file.filename)}"
    target_path = target_dir / filename

    hasher = hashlib.sha256()
    size = 0
    try:
        with open(target_path, "wb") as out:
            while chunk := upload_file.file.read(CHUNK_SIZE):
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"File exceeds the {settings.MAX_UPLOAD_SIZE_MB}MB limit",
                    )
                hasher.update(chunk)
                out.write(chunk)
    except Exception:
        if target_path.exists():
            target_path.unlink()
        raise

    return str(target_path), hasher.hexdigest(), size
