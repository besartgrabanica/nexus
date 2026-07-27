import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import ValidationError
from sqlalchemy import false, or_
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_principal
from app.core.permissions import Scope, check_access, list_accessible_scope_ids
from app.core.storage import save_version_file
from app.database import get_db
from app.models import Document, DocumentStatus, DocumentVersion, GrantRole
from app.schemas.document import DocumentCreateMeta, DocumentOut, DocumentPatch, DocumentVersionMeta, DocumentVersionOut

router = APIRouter(prefix="/api/documents", tags=["documents"])


def _document_scope(document: Document) -> Scope:
    return Scope(department_id=document.department_id, project_id=document.project_id, division_id=document.division_id)


def _actor(principal: Principal, acting_user: str | None) -> str:
    if principal.user is not None:
        return principal.user.email
    if not acting_user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="acting_user is required for service-key requests")
    return acting_user


def _get_document_or_404(db: Session, document_id: uuid.UUID) -> Document:
    document = db.get(Document, document_id)
    if not document:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return document


def _parse_metadata(raw: str, model):
    try:
        return model.model_validate(json.loads(raw))
    except json.JSONDecodeError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="metadata must be valid JSON")
    except ValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=exc.errors())


@router.post("", response_model=DocumentOut)
def create_document(
    metadata: str = Form(...),
    file: UploadFile = File(...),
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    meta = _parse_metadata(metadata, DocumentCreateMeta)
    scope = Scope(department_id=meta.department_id, project_id=meta.project_id, division_id=meta.division_id)
    check_access(db, principal, GrantRole.uploader, scope)
    created_by = _actor(principal, meta.acting_user)

    document = Document(
        title=meta.title,
        doc_type=meta.doc_type,
        tags=meta.tags,
        department_id=meta.department_id,
        project_id=meta.project_id,
        division_id=meta.division_id,
    )
    db.add(document)
    db.flush()

    version = DocumentVersion(id=uuid.uuid4(), document_id=document.id, version_number=1, created_by=created_by, changelog_note=meta.changelog_note, mime_type=file.content_type or "application/octet-stream", file_path="", checksum="", size_bytes=0)
    file_path, checksum, size_bytes = save_version_file(document.id, version.id, file)
    version.file_path = file_path
    version.checksum = checksum
    version.size_bytes = size_bytes

    db.add(version)
    db.flush()
    document.current_version_id = version.id
    db.commit()
    db.refresh(document)
    return document


@router.get("", response_model=list[DocumentOut])
def list_documents(
    doc_type: str | None = None,
    tag: str | None = None,
    department_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    division_id: uuid.UUID | None = None,
    status_filter: DocumentStatus | None = Query(None, alias="status"),
    q: str | None = None,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    query = db.query(Document).filter(Document.deleted_at.is_(None))

    if status_filter is not None:
        query = query.filter(Document.status == status_filter)
    else:
        query = query.filter(Document.status != DocumentStatus.archived)

    if doc_type:
        query = query.filter(Document.doc_type == doc_type)
    if tag:
        query = query.filter(Document.tags.any(tag))
    if department_id:
        query = query.filter(Document.department_id == department_id)
    if project_id:
        query = query.filter(Document.project_id == project_id)
    if division_id:
        query = query.filter(Document.division_id == division_id)
    if q:
        query = query.filter(Document.title.ilike(f"%{q}%"))

    accessible = list_accessible_scope_ids(db, principal, GrantRole.viewer)
    if accessible is not None:
        department_ids, project_ids, division_ids = accessible
        query = query.filter(
            or_(
                Document.department_id.in_(department_ids) if department_ids else false(),
                Document.project_id.in_(project_ids) if project_ids else false(),
                Document.division_id.in_(division_ids) if division_ids else false(),
            )
        )

    return query.order_by(Document.updated_at.desc()).all()


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(document_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    document = _get_document_or_404(db, document_id)
    check_access(db, principal, GrantRole.viewer, _document_scope(document))
    return document


@router.put("/{document_id}", response_model=DocumentOut)
def upload_new_version(
    document_id: uuid.UUID,
    metadata: str = Form(...),
    file: UploadFile = File(...),
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    document = _get_document_or_404(db, document_id)
    check_access(db, principal, GrantRole.editor, _document_scope(document))
    meta = _parse_metadata(metadata, DocumentVersionMeta)

    latest = db.query(DocumentVersion).filter_by(document_id=document.id).order_by(DocumentVersion.version_number.desc()).first()
    current_number = latest.version_number if latest else 0
    if meta.expected_version_number != current_number:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"expected_version_number {meta.expected_version_number} does not match current version {current_number}",
        )

    created_by = _actor(principal, meta.acting_user)
    version = DocumentVersion(
        id=uuid.uuid4(),
        document_id=document.id,
        version_number=current_number + 1,
        created_by=created_by,
        changelog_note=meta.changelog_note,
        mime_type=file.content_type or "application/octet-stream",
        file_path="",
        checksum="",
        size_bytes=0,
    )
    file_path, checksum, size_bytes = save_version_file(document.id, version.id, file)
    version.file_path = file_path
    version.checksum = checksum
    version.size_bytes = size_bytes

    db.add(version)
    db.flush()
    document.current_version_id = version.id
    db.commit()
    db.refresh(document)
    return document


@router.patch("/{document_id}", response_model=DocumentOut)
def patch_document(
    document_id: uuid.UUID, payload: DocumentPatch, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    document = _get_document_or_404(db, document_id)
    check_access(db, principal, GrantRole.editor, _document_scope(document))

    if payload.title is not None:
        document.title = payload.title
    if payload.tags is not None:
        document.tags = payload.tags
    if payload.status is not None:
        document.status = payload.status

    db.commit()
    db.refresh(document)
    return document


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    document = _get_document_or_404(db, document_id)
    check_access(db, principal, GrantRole.editor, _document_scope(document))

    document.status = DocumentStatus.archived
    document.deleted_at = datetime.now(timezone.utc)
    db.commit()


@router.get("/{document_id}/versions", response_model=list[DocumentVersionOut])
def list_versions(document_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    document = _get_document_or_404(db, document_id)
    check_access(db, principal, GrantRole.viewer, _document_scope(document))
    return (
        db.query(DocumentVersion)
        .filter_by(document_id=document.id)
        .order_by(DocumentVersion.version_number.desc())
        .all()
    )


@router.get("/{document_id}/versions/{version_id}/download")
def download_version(
    document_id: uuid.UUID, version_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    document = _get_document_or_404(db, document_id)
    check_access(db, principal, GrantRole.viewer, _document_scope(document))

    version = db.query(DocumentVersion).filter_by(id=version_id, document_id=document.id).first()
    if not version:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Version not found")

    filename = version.file_path.rsplit("/", 1)[-1]
    return FileResponse(path=version.file_path, media_type=version.mime_type, filename=filename)
