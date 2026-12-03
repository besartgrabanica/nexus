import json
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, UploadFile, status, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ValidationError
from sqlalchemy import and_, false, func, or_, true
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_current_user, get_principal
from app.core.checkout import assert_not_locked_by_other
from app.core.permissions import (
    Scope,
    check_access,
    check_document_access,
    document_scope,
    filter_documents_by_access,
    has_document_access,
    check_can_download,
    check_container_access,
)
from app.core.retention import assert_not_on_legal_hold, recycle_bin_retention_days
from app.core.storage import display_filename, sanitize_filename, save_version_file
from app.database import get_db
from app.models import Document, DocumentLink, DocumentStatus, DocumentVersion, Folder, GrantRole, User
from app.schemas.document import (
    DocumentCreateMeta,
    DocumentLinkRef,
    DocumentOut,
    DocumentPatch,
    DocumentSearchResult,
    DocumentVersionMeta,
    DocumentVersionOut,
    DocumentVersionTextOut,
    LegalHoldIn,
)
from app.services import protected_preview
from app.services.audit import record_event
from app.services.embedding_ingestion import embed_and_store_chunks
from app.services.subscriptions import notify_subscribers
from app.services.text_extraction import extract_and_store

router = APIRouter(prefix="/api/documents", tags=["documents"])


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


def _validate_folder_scope(db: Session, folder_id: uuid.UUID | None, scope: Scope) -> Folder | None:
    if folder_id is None:
        return None
    folder = db.get(Folder, folder_id)
    if not folder:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Folder not found")
    if (folder.department_id, folder.project_id, folder.division_id) != (
        scope.department_id,
        scope.project_id,
        scope.division_id,
    ):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Folder must be in the same scope as the document")
    return folder


def _lives_in(document: Document, unit_filter: dict, folder_id, root_only: bool) -> bool:
    if any(getattr(document, key) != value for key, value in unit_filter.items()):
        return False
    if root_only:
        return document.folder_id is None
    return folder_id is None or document.folder_id == folder_id


def _parse_metadata(raw: str, model):
    try:
        return model.model_validate(json.loads(raw))
    except json.JSONDecodeError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="metadata must be valid JSON")
    except ValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=exc.errors())


def next_version_number(db: Session, document: Document) -> int:
    latest = db.query(DocumentVersion).filter_by(document_id=document.id).order_by(DocumentVersion.version_number.desc()).first()
    return (latest.version_number if latest else 0) + 1


def finalize_new_version(db: Session, document: Document, version: DocumentVersion, background_tasks: BackgroundTasks) -> None:
    """Shared bookkeeping after a version's file has been written to disk —
    used by both the manual upload_new_version endpoint and the WOPI PutFile
    handler, so the two write paths can't drift on version-number/current-
    version-pointer/extraction-scheduling semantics."""
    db.add(version)
    db.flush()
    document.current_version_id = version.id
    db.commit()
    db.refresh(document)
    background_tasks.add_task(extract_and_store, version.id)
    # Starlette runs BackgroundTasks sequentially in registration order after
    # the response is sent, so this is guaranteed to run only after
    # extract_and_store has committed content_text.
    background_tasks.add_task(embed_and_store_chunks, version.id)


@router.get("/search", response_model=list[DocumentSearchResult])
def search_documents(
    q: str,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    tsquery = func.websearch_to_tsquery("english", q)
    rank = func.ts_rank(DocumentVersion.content_tsv, tsquery)
    # StartSel/StopSel explicitly blanked out: the snippet is rendered as plain
    # text on the frontend (never dangerouslySetInnerHTML, since content_text
    # comes from untrusted uploaded documents), so ts_headline's default <b>
    # match-wrapping would just show up as literal "<b>" text — strip it here
    # instead of trying to sanitize/interpret markup client-side.
    headline = func.ts_headline(
        "english", DocumentVersion.content_text, tsquery, "MaxFragments=2,MinWords=5,MaxWords=15,StartSel=,StopSel="
    )

    query = (
        db.query(Document, headline.label("snippet"), rank.label("rank"))
        .join(DocumentVersion, Document.current_version_id == DocumentVersion.id)
        .filter(Document.deleted_at.is_(None))
        .filter(DocumentVersion.content_tsv.op("@@")(tsquery))
    )
    query = filter_documents_by_access(query, principal, db)
    rows = query.order_by(rank.desc()).limit(50).all()
    return [DocumentSearchResult(**DocumentOut.model_validate(doc).model_dump(), snippet=snippet) for doc, snippet, _rank in rows]


@router.get("/recycle-bin", response_model=list[DocumentOut])
def list_recycle_bin(principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    query = db.query(Document).filter(Document.deleted_at.isnot(None))
    query = filter_documents_by_access(query, principal, db)
    return query.order_by(Document.deleted_at.desc()).all()


@router.post("", response_model=DocumentOut)
def create_document(
    background_tasks: BackgroundTasks,
    request: Request,
    metadata: str = Form(...),
    file: UploadFile = File(...),
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    meta = _parse_metadata(metadata, DocumentCreateMeta)
    scope = Scope(department_id=meta.department_id, project_id=meta.project_id, division_id=meta.division_id)
    # Author on the place it goes into: the folder if given, else the unit's top level.
    folder = _validate_folder_scope(db, meta.folder_id, scope)
    check_container_access(db, principal, GrantRole.author, scope, folder)
    created_by = _actor(principal, meta.acting_user)

    document = Document(
        title=meta.title,
        doc_type=meta.doc_type,
        tags=meta.tags,
        department_id=meta.department_id,
        project_id=meta.project_id,
        division_id=meta.division_id,
        folder_id=meta.folder_id,
        created_by_id=principal.user.id if principal.user else None,
        # Deliberately no owner_id here — adding a document does not confer
        # ownership (which is Manager-level control: sharing, status). What
        # an Author gets on a document they added is the Editor's abilities
        # — see resolve_document_role. Ownership is opt-in, set explicitly
        # via PATCH by the document's Manager.
    )
    db.add(document)
    db.flush()

    version = DocumentVersion(id=uuid.uuid4(), document_id=document.id, version_number=1, created_by=created_by, changelog_note=meta.changelog_note, mime_type=file.content_type or "application/octet-stream", file_path="", checksum="", size_bytes=0)
    file_path, checksum, size_bytes = save_version_file(document.id, version.id, file)
    version.file_path = file_path
    version.filename = sanitize_filename(file.filename)
    version.checksum = checksum
    version.size_bytes = size_bytes

    finalize_new_version(db, document, version, background_tasks)
    record_event(db, document=document, version=version, event_type="version_uploaded", principal=principal, request=request)
    if document.folder_id is not None:
        notify_subscribers(
            db, document=document, event_type="document_created", summary=f"\"{document.title}\" was added to a folder you're watching.",
            actor_user_id=principal.user.id if principal.user else None, background_tasks=background_tasks,
        )
    return document


@router.get("", response_model=list[DocumentOut])
def list_documents(
    doc_type: str | None = None,
    tag: str | None = None,
    department_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    division_id: uuid.UUID | None = None,
    folder_id: uuid.UUID | None = None,
    root_only: bool = False,
    status_filter: DocumentStatus | None = Query(None, alias="status"),
    q: str | None = None,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    query = db.query(Document).filter(Document.deleted_at.is_(None))

    # A place shows the documents that live there and the ones linked into it.
    unit_filter = {"department_id": department_id, "project_id": project_id, "division_id": division_id}
    unit_filter = {key: value for key, value in unit_filter.items() if value is not None}
    links_here = db.query(DocumentLink)
    for key, value in unit_filter.items():
        links_here = links_here.filter(getattr(DocumentLink, key) == value)
    lives_here = and_(*[getattr(Document, key) == value for key, value in unit_filter.items()]) if unit_filter else true()
    if folder_id is not None and not root_only:
        links_here = links_here.filter(DocumentLink.folder_id == folder_id)
        lives_here = and_(lives_here, Document.folder_id == folder_id)
    elif root_only:
        links_here = links_here.filter(DocumentLink.folder_id.is_(None))
        lives_here = and_(lives_here, Document.folder_id.is_(None))
    narrowed = bool(unit_filter) or root_only or folder_id is not None
    links_by_document = {link.document_id: link for link in links_here.all()} if narrowed else {}
    if narrowed:
        query = query.filter(or_(lives_here, Document.id.in_(links_by_document.keys()) if links_by_document else false()))

    if status_filter is not None:
        query = query.filter(Document.status == status_filter)
    else:
        query = query.filter(Document.status != DocumentStatus.archived)

    if doc_type:
        query = query.filter(Document.doc_type == doc_type)
    if tag:
        query = query.filter(Document.tags.any(tag))
    if q:
        query = query.filter(Document.title.ilike(f"%{q}%"))

    query = filter_documents_by_access(query, principal, db)

    out = []
    for document in query.order_by(Document.updated_at.desc()).all():
        item = DocumentOut.model_validate(document)
        link = links_by_document.get(document.id)
        # Shown here through a link (its home is elsewhere)?
        if link is not None and not _lives_in(document, unit_filter, folder_id, root_only):
            item.link = DocumentLinkRef(id=link.id, max_role=link.max_role, can_download=link.can_download)
        out.append(item)
    return out


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(
    document_id: uuid.UUID, request: Request, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    document = _get_document_or_404(db, document_id)
    check_document_access(db, principal, GrantRole.reader, document)
    record_event(db, document=document, event_type="viewed", principal=principal, request=request)
    return document


@router.put("/{document_id}", response_model=DocumentOut)
def upload_new_version(
    document_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    request: Request,
    metadata: str = Form(...),
    file: UploadFile = File(...),
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    document = _get_document_or_404(db, document_id)
    check_document_access(db, principal, GrantRole.editor, document)
    assert_not_locked_by_other(db, document, principal)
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
    version.filename = sanitize_filename(file.filename)
    version.checksum = checksum
    version.size_bytes = size_bytes

    finalize_new_version(db, document, version, background_tasks)
    record_event(db, document=document, version=version, event_type="version_uploaded", principal=principal, request=request)
    notify_subscribers(
        db, document=document, event_type="version_uploaded", summary=f"A new version of \"{document.title}\" was uploaded.",
        actor_user_id=principal.user.id if principal.user else None, background_tasks=background_tasks,
    )
    return document


@router.patch("/{document_id}", response_model=DocumentOut)
def patch_document(
    document_id: uuid.UUID,
    payload: DocumentPatch,
    request: Request,
    background_tasks: BackgroundTasks,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    document = _get_document_or_404(db, document_id)
    check_document_access(db, principal, GrantRole.editor, document)
    if payload.status is not None and payload.status != document.status:
        # Tightened once the guided approval workflow exists (submit-for-approval /
        # decide) — editors use those endpoints instead of free-form status edits.
        check_document_access(db, principal, GrantRole.manager, document)

    status_changed = payload.status is not None and payload.status != document.status
    moved = payload.move_to_root or (payload.folder_id is not None and payload.folder_id != document.folder_id)

    if payload.title is not None:
        document.title = payload.title
    if payload.tags is not None:
        document.tags = payload.tags
    if payload.status is not None:
        document.status = payload.status
    if payload.move_to_root:
        if document.folder_id is not None:
            check_container_access(db, principal, GrantRole.author, document_scope(document), None)
        document.folder_id = None
    elif payload.folder_id is not None:
        target = _validate_folder_scope(db, payload.folder_id, document_scope(document))
        if payload.folder_id != document.folder_id:
            # Moving puts the document under the target's access rules, so
            # it needs the right to add things there.
            check_container_access(db, principal, GrantRole.author, document_scope(document), target)
        document.folder_id = payload.folder_id
    if payload.clear_retention_policy:
        document.retention_policy_id = None
    elif payload.retention_policy_id is not None:
        document.retention_policy_id = payload.retention_policy_id

    if payload.owner_id is not None and payload.owner_id != document.owner_id:
        is_current_owner = principal.user is not None and document.owner_id == principal.user.id
        if not (is_current_owner or has_document_access(db, principal, GrantRole.manager, document)):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the current owner or a Manager of the document can reassign ownership",
            )
        new_owner = db.get(User, payload.owner_id)
        if new_owner is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="New owner not found")
        document.owner_id = payload.owner_id

    db.commit()
    db.refresh(document)
    if status_changed:
        record_event(
            db, document=document, event_type="status_changed", principal=principal, request=request,
            metadata={"status": document.status.value},
        )
        notify_subscribers(
            db, document=document, event_type="status_changed", summary=f"\"{document.title}\" status changed to {document.status.value}.",
            actor_user_id=principal.user.id if principal.user else None, background_tasks=background_tasks,
        )
    if moved:
        record_event(db, document=document, event_type="moved", principal=principal, request=request)
    return document


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: uuid.UUID, request: Request, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    document = _get_document_or_404(db, document_id)
    assert_not_on_legal_hold(document)  # unconditional — checked before RBAC, applies even to Managers and service keys
    check_document_access(db, principal, GrantRole.editor, document)

    document.deleted_at = datetime.now(timezone.utc)
    document.deleted_by = principal.user.email if principal.user else (principal.api_key.name if principal.api_key else None)
    document.purge_after = document.deleted_at + timedelta(days=recycle_bin_retention_days(db))
    db.commit()
    record_event(db, document=document, event_type="deleted", principal=principal, request=request)


@router.post("/{document_id}/restore", response_model=DocumentOut)
def restore_document(
    document_id: uuid.UUID,
    request: Request,
    background_tasks: BackgroundTasks,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    document = _get_document_or_404(db, document_id)
    check_document_access(db, principal, GrantRole.editor, document)

    document.deleted_at = None
    document.deleted_by = None
    document.purge_after = None
    db.commit()
    db.refresh(document)
    record_event(db, document=document, event_type="restored", principal=principal, request=request)
    notify_subscribers(
        db, document=document, event_type="restored", summary=f"\"{document.title}\" was restored from the recycle bin.",
        actor_user_id=principal.user.id if principal.user else None, background_tasks=background_tasks,
    )
    return document


@router.post("/{document_id}/legal-hold", response_model=DocumentOut)
def set_legal_hold(
    document_id: uuid.UUID,
    payload: LegalHoldIn,
    request: Request,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # A compliance control, not a content edit: Auditors (who can see the
    # document) and Administrators (who are told which one) may use it.
    if not (current_user.is_administrator or current_user.is_auditor):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Legal hold is for Administrators and Auditors only")
    document = _get_document_or_404(db, document_id)

    document.legal_hold = True
    document.legal_hold_reason = payload.reason
    document.legal_hold_set_by = current_user.email
    document.legal_hold_set_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(document)
    record_event(
        db, document=document, event_type="legal_hold_set", principal=Principal(user=current_user), request=request,
        metadata={"reason": payload.reason},
    )
    return document


@router.delete("/{document_id}/legal-hold", response_model=DocumentOut)
def clear_legal_hold(
    document_id: uuid.UUID, request: Request, current_user=Depends(get_current_user), db: Session = Depends(get_db)
):
    # A compliance control, not a content edit: Auditors (who can see the
    # document) and Administrators (who are told which one) may use it.
    if not (current_user.is_administrator or current_user.is_auditor):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Legal hold is for Administrators and Auditors only")
    document = _get_document_or_404(db, document_id)

    document.legal_hold = False
    document.legal_hold_reason = None
    document.legal_hold_set_by = None
    document.legal_hold_set_at = None
    db.commit()
    db.refresh(document)
    record_event(db, document=document, event_type="legal_hold_cleared", principal=Principal(user=current_user), request=request)
    return document


@router.get("/{document_id}/versions", response_model=list[DocumentVersionOut])
def list_versions(document_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    document = _get_document_or_404(db, document_id)
    check_document_access(db, principal, GrantRole.reader, document)
    return (
        db.query(DocumentVersion)
        .filter_by(document_id=document.id)
        .order_by(DocumentVersion.version_number.desc())
        .all()
    )


@router.get("/{document_id}/versions/{version_id}/text", response_model=DocumentVersionTextOut)
def get_version_text(
    document_id: uuid.UUID,
    version_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    """Exposes the already-extracted plain text for a version (populated by
    text_extraction.extract_and_store into content_text) for external
    integrations that need document content without parsing the original
    file format themselves (e.g. ProcessStream seeding BPMN generation)."""
    document = _get_document_or_404(db, document_id)
    check_document_access(db, principal, GrantRole.reader, document)

    version = db.query(DocumentVersion).filter_by(id=version_id, document_id=document.id).first()
    if not version:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Version not found")

    record_event(db, document=document, version=version, event_type="text_accessed", principal=principal, request=request)
    return DocumentVersionTextOut(content_text=version.content_text)


@router.get("/{document_id}/versions/{version_id}/content")
def get_version_content(
    document_id: uuid.UUID,
    version_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    """Backs in-browser preview (text/xml/markdown/pdf/docx/xlsx/image) — same
    RBAC as download, but inline disposition so the browser renders it instead
    of prompting a save-as. It hands over the real file, so it needs the
    download right too; people without it get the server-rendered,
    watermarked pages of /protected-preview instead."""
    document = _get_document_or_404(db, document_id)
    check_can_download(db, principal, document)  # the file itself leaves the server here

    version = db.query(DocumentVersion).filter_by(id=version_id, document_id=document.id).first()
    if not version:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Version not found")

    record_event(db, document=document, version=version, event_type="previewed", principal=principal, request=request)
    filename = display_filename(version)
    return FileResponse(
        path=version.file_path,
        media_type=version.mime_type,
        filename=filename,
        content_disposition_type="inline",
    )


class ProtectedPreviewOut(BaseModel):
    supported: bool
    page_count: int = 0
    reason: str | None = None
    watermark: str | None = None


def _version_for_reading(db: Session, principal: Principal, document_id: uuid.UUID, version_id: uuid.UUID):
    document = _get_document_or_404(db, document_id)
    check_document_access(db, principal, GrantRole.reader, document)
    version = db.query(DocumentVersion).filter_by(id=version_id, document_id=document.id).first()
    if not version:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Version not found")
    return document, version


def _viewer_label(principal: Principal) -> str:
    return principal.user.email if principal.user else f"service:{principal.api_key.name}"


@router.get("/{document_id}/versions/{version_id}/protected-preview", response_model=ProtectedPreviewOut)
def get_protected_preview(
    document_id: uuid.UUID,
    version_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    """Preview for readers without the download right: the server renders
    the pages as watermarked images (see services/protected_preview), so
    the file itself is never sent. Needs only read access."""
    document, version = _version_for_reading(db, principal, document_id, version_id)
    try:
        pages = protected_preview.page_count(version)
    except protected_preview.PreviewUnavailable as exc:
        return ProtectedPreviewOut(supported=False, reason=str(exc))
    record_event(db, document=document, version=version, event_type="previewed", principal=principal, request=request, metadata={"protected": True})
    return ProtectedPreviewOut(supported=True, page_count=pages, watermark=_viewer_label(principal))


@router.get("/{document_id}/versions/{version_id}/protected-preview/pages/{page_number}")
def get_protected_preview_page(
    document_id: uuid.UUID,
    version_id: uuid.UUID,
    page_number: int,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    _, version = _version_for_reading(db, principal, document_id, version_id)
    try:
        png = protected_preview.render_page(version, page_number, _viewer_label(principal))
    except IndexError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No such page")
    except protected_preview.PreviewUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(exc))
    # Personalised (the watermark names the viewer): never cached by anything shared.
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "private, no-store"})


@router.get("/{document_id}/versions/{version_id}/download")
def download_version(
    document_id: uuid.UUID,
    version_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    document = _get_document_or_404(db, document_id)
    check_can_download(db, principal, document)  # the file itself leaves the server here

    version = db.query(DocumentVersion).filter_by(id=version_id, document_id=document.id).first()
    if not version:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Version not found")

    record_event(db, document=document, version=version, event_type="downloaded", principal=principal, request=request)
    filename = display_filename(version)
    return FileResponse(path=version.file_path, media_type=version.mime_type, filename=filename)
