import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.approval import ApprovalStatus


class SubmitForApprovalIn(BaseModel):
    approver_user_ids: list[uuid.UUID]


class DecideApprovalIn(BaseModel):
    decision: ApprovalStatus  # only 'approved' or 'rejected' accepted by the endpoint
    comment: str | None = None


class ApprovalAssignmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    approver_user_id: uuid.UUID
    decision: ApprovalStatus
    decided_at: datetime | None
    comment: str | None


class ApprovalRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    document_id: uuid.UUID
    version_id: uuid.UUID
    requested_by: uuid.UUID
    requested_at: datetime
    status: ApprovalStatus
    assignments: list[ApprovalAssignmentOut] = []
