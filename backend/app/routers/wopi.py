import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal
from app.core.checkout import new_lock_token
from app.core.storage import display_filename, sanitize_filename, save_version_bytes
from app.core.wopi_auth import get_wopi_token
from app.database import get_db
from app.models import Document, DocumentCheckout, DocumentVersion, User, WopiAccessToken
from app.routers.documents import finalize_new_version, next_version_number
from app.services.audit import record_event

router = APIRouter(prefix="/wopi/files", tags=["wopi"])


def _principal_for_token(db: Session, token: WopiAccessToken) -> Principal:
    return Principal(user=db.get(User, token.user_id))


def _current_checkout(db: Session, document_id: uuid.UUID) -> DocumentCheckout | None:
    return (
        db.query(DocumentCheckout)
        .filter(DocumentCheckout.document_id == document_id, DocumentCheckout.released_at.is_(None))
        .first()
    )


def _original_filename(version: DocumentVersion) -> str:
    return display_filename(version)


def _export_restrictions(token: WopiAccessToken, user: User | None) -> dict:
    """For someone who may work on the document but not take a copy of it:
    the editor hides and refuses export, print and copy-out, and stamps
    every page with who is looking at it."""
    if token.can_export:
        return {}
    return {
        "DisableExport": True,
        "DisablePrint": True,
        "DisableCopy": True,
        "HideExportOption": True,
        "HidePrintOption": True,
        "WatermarkText": (user.email if user else "Nexus") + " — do not copy",
    }


@router.get("/{file_id}")
def check_file_info(file_id: uuid.UUID, token: WopiAccessToken = Depends(get_wopi_token), db: Session = Depends(get_db)):
    document = db.get(Document, file_id)
    if document is None or document.current_version_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    version = db.get(DocumentVersion, document.current_version_id)
    user = db.get(User, token.user_id)

    return {
        "BaseFileName": _original_filename(version),
        "Size": version.size_bytes,
        "OwnerId": str(user.id) if user else str(token.user_id),
        "UserId": str(token.user_id),
        "UserFriendlyName": user.full_name if user else "Nexus User",
        "Version": str(version.version_number),
        "UserCanWrite": token.can_write,
        "SupportsLocks": True,
        "SupportsUpdate": token.can_write,
        **_export_restrictions(token, user),
    }


@router.get("/{file_id}/contents")
def get_file(file_id: uuid.UUID, token: WopiAccessToken = Depends(get_wopi_token), db: Session = Depends(get_db)):
    document = db.get(Document, file_id)
    if document is None or document.current_version_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    version = db.get(DocumentVersion, document.current_version_id)

    def stream():
        with open(version.file_path, "rb") as f:
            yield from f

    return StreamingResponse(stream(), media_type=version.mime_type)


@router.post("/{file_id}/contents")
async def put_file(
    file_id: uuid.UUID, request: Request, token: WopiAccessToken = Depends(get_wopi_token), db: Session = Depends(get_db)
):
    if not token.can_write:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This WOPI session is read-only")

    document = db.get(Document, file_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    checkout = _current_checkout(db, file_id)
    lock_header = request.headers.get("X-WOPI-Lock", "")
    if checkout is None or checkout.lock_token != lock_header:
        response = Response(status_code=status.HTTP_409_CONFLICT)
        response.headers["X-WOPI-Lock"] = checkout.lock_token if checkout else ""
        return response

    current_version = db.get(DocumentVersion, document.current_version_id) if document.current_version_id else None
    filename = _original_filename(current_version) if current_version else "document"
    mime_type = current_version.mime_type if current_version else "application/octet-stream"

    body = await request.body()
    version_id = uuid.uuid4()
    file_path, checksum, size_bytes = save_version_bytes(document.id, version_id, filename, body)

    version = DocumentVersion(
        id=version_id,
        document_id=document.id,
        version_number=next_version_number(db, document),
        created_by=f"collabora:{token.user_id}",
        changelog_note="Saved from Collabora Online",
        mime_type=mime_type,
        file_path=file_path,
        filename=sanitize_filename(filename),
        checksum=checksum,
        size_bytes=size_bytes,
    )

    finalize_new_version(db, document, version, BackgroundTasks())
    record_event(db, document=document, version=version, event_type="edited_online", principal=_principal_for_token(db, token))
    return Response(status_code=status.HTTP_200_OK)


@router.post("/{file_id}")
async def wopi_override(
    file_id: uuid.UUID, request: Request, token: WopiAccessToken = Depends(get_wopi_token), db: Session = Depends(get_db)
):
    override = request.headers.get("X-WOPI-Override", "")
    document = db.get(Document, file_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    checkout = _current_checkout(db, file_id)
    requested_lock = request.headers.get("X-WOPI-Lock", "")

    if override == "GET_LOCK":
        response = Response(status_code=status.HTTP_200_OK)
        response.headers["X-WOPI-Lock"] = checkout.lock_token if checkout else ""
        return response

    if override == "LOCK":
        if checkout is None:
            new_checkout = DocumentCheckout(
                document_id=file_id, checked_out_by=token.user_id, lock_token=requested_lock or new_lock_token(), source="collabora"
            )
            db.add(new_checkout)
            db.commit()
            record_event(db, document=document, event_type="checked_out", principal=_principal_for_token(db, token))
            return Response(status_code=status.HTTP_200_OK)
        if checkout.lock_token == requested_lock:
            return Response(status_code=status.HTTP_200_OK)  # already locked with this value — no-op per WOPI spec
        response = Response(status_code=status.HTTP_409_CONFLICT)
        response.headers["X-WOPI-Lock"] = checkout.lock_token
        return response

    if override in ("UNLOCK", "REFRESH_LOCK"):
        if checkout is None or checkout.lock_token != requested_lock:
            response = Response(status_code=status.HTTP_409_CONFLICT)
            response.headers["X-WOPI-Lock"] = checkout.lock_token if checkout else ""
            return response
        if override == "UNLOCK":
            checkout.released_at = datetime.now(timezone.utc)
            db.commit()
            record_event(db, document=document, event_type="checked_in", principal=_principal_for_token(db, token))
        return Response(status_code=status.HTTP_200_OK)

    raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail=f"Unsupported X-WOPI-Override: {override}")
