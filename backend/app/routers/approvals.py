import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_principal
from app.core.permissions import check_document_access, document_scope, resolve_document_role, resolve_metadata_fields_for_scope
from app.database import get_db
from app.models import (
    ApprovalAssignment,
    ApprovalRequest,
    ApprovalStatus,
    DocumentMetadataValue,
    DocumentStatus,
    GrantRole,
    User,
)
from app.models.grant import ROLE_RANK
from app.routers.documents import _get_document_or_404
from app.schemas.approval import ApprovalRequestOut, DecideApprovalIn, SubmitForApprovalIn
from app.services.audit import record_event
from app.services.notifications import send_approval_decided_email, send_approval_requested_email
from app.services.subscriptions import notify_subscribers

router = APIRouter(prefix="/api/documents", tags=["approvals"])


@router.post("/{document_id}/submit-for-approval", response_model=ApprovalRequestOut)
def submit_for_approval(
    document_id: uuid.UUID,
    payload: SubmitForApprovalIn,
    request: Request,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    document = _get_document_or_404(db, document_id)
    check_document_access(db, principal, GrantRole.editor, document)
    if principal.user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Submitting for approval requires a human user")
    if document.current_version_id is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Document has no version to approve")

    existing_open = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.document_id == document_id, ApprovalRequest.status == ApprovalStatus.pending)
        .first()
    )
    if existing_open:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An approval request is already pending for this document")

    if not payload.approver_user_ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="At least one approver is required")

    approvers: list[User] = []
    for approver_id in payload.approver_user_ids:
        approver = db.get(User, approver_id)
        if approver is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Approver {approver_id} not found")
        # resolve_document_role (not resolve_effective_role) — an approver
        # eligible only via ownership or a direct document share, not a scope
        # grant, must still qualify.
        role = resolve_document_role(db, Principal(user=approver), document)
        if role is None or ROLE_RANK[role] < ROLE_RANK[GrantRole.editor]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=f"{approver.email} does not have editor+ access to this document"
            )
        approvers.append(approver)

    required_fields = [f for f in resolve_metadata_fields_for_scope(db, document_scope(document)) if f.required]
    if required_fields:
        provided_ids = {
            v.field_definition_id
            for v in db.query(DocumentMetadataValue).filter(DocumentMetadataValue.document_id == document_id).all()
        }
        missing = [f.label for f in required_fields if f.id not in provided_ids]
        if missing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=f"Required metadata fields are missing: {', '.join(missing)}"
            )

    approval_request = ApprovalRequest(
        document_id=document_id, version_id=document.current_version_id, requested_by=principal.user.id
    )
    db.add(approval_request)
    db.flush()
    for approver in approvers:
        db.add(ApprovalAssignment(approval_request_id=approval_request.id, approver_user_id=approver.id))

    document.status = DocumentStatus.in_review
    db.commit()
    db.refresh(approval_request)

    for approver in approvers:
        send_approval_requested_email(approver.email, document.title, document.id, principal.user.email)
    record_event(db, document=document, event_type="submitted_for_approval", principal=principal, request=request)

    return approval_request


@router.post("/{document_id}/approval/{request_id}/decide", response_model=ApprovalRequestOut)
def decide_approval(
    document_id: uuid.UUID,
    request_id: uuid.UUID,
    payload: DecideApprovalIn,
    request: Request,
    background_tasks: BackgroundTasks,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    if payload.decision not in (ApprovalStatus.approved, ApprovalStatus.rejected):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="decision must be 'approved' or 'rejected'")
    if principal.user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Deciding requires a human user")

    document = _get_document_or_404(db, document_id)
    approval_request = db.get(ApprovalRequest, request_id)
    if approval_request is None or approval_request.document_id != document_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")
    if approval_request.status != ApprovalStatus.pending:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This approval request is no longer open")

    assignment = (
        db.query(ApprovalAssignment)
        .filter(ApprovalAssignment.approval_request_id == request_id, ApprovalAssignment.approver_user_id == principal.user.id)
        .first()
    )
    if assignment is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You are not an assigned approver for this request")
    if assignment.decision != ApprovalStatus.pending:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="You have already decided on this request")

    assignment.decision = payload.decision
    assignment.decided_at = datetime.now(timezone.utc)
    assignment.comment = payload.comment

    requester = db.get(User, approval_request.requested_by)

    if payload.decision == ApprovalStatus.rejected:
        approval_request.status = ApprovalStatus.rejected
        document.status = DocumentStatus.draft
        record_event(db, document=document, event_type="rejected", principal=principal, request=request, metadata={"comment": payload.comment})
    else:
        all_assignments = db.query(ApprovalAssignment).filter(ApprovalAssignment.approval_request_id == request_id).all()
        if all(a.decision == ApprovalStatus.approved for a in all_assignments):
            approval_request.status = ApprovalStatus.approved
            document.status = DocumentStatus.approved
            record_event(db, document=document, event_type="approved", principal=principal, request=request)

    db.commit()
    db.refresh(approval_request)

    if approval_request.status in (ApprovalStatus.approved, ApprovalStatus.rejected) and requester:
        send_approval_decided_email(
            requester.email, document.title, document.id, approval_request.status.value, principal.user.email, payload.comment
        )
        notify_subscribers(
            db, document=document, event_type=approval_request.status.value,
            summary=f"\"{document.title}\" was {approval_request.status.value} by {principal.user.email}.",
            actor_user_id=principal.user.id, background_tasks=background_tasks,
        )

    return approval_request


@router.get("/{document_id}/approvals", response_model=list[ApprovalRequestOut])
def list_approvals(document_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    document = _get_document_or_404(db, document_id)
    check_document_access(db, principal, GrantRole.reader, document)
    return (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.document_id == document_id)
        .order_by(ApprovalRequest.requested_at.desc())
        .all()
    )
