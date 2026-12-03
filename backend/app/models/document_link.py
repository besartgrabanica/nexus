import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, Enum, ForeignKey, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base
from app.models.grant import GrantRole


class DocumentLink(Base):
    """A document shown in a second place — another folder, or another
    unit's top level — without being copied.

    The document keeps exactly one home (documents.folder_id + its unit),
    which is what retention, legal hold and ownership follow. A link is a
    controlled share placed by a Manager of the document: people who can use
    the place it was linked into get the role they hold there, but never
    more than max_role, and may take a copy only if can_download is set
    here too. Removing the link ends that access at once."""

    __tablename__ = "document_links"
    __table_args__ = (
        CheckConstraint(
            "(department_id IS NOT NULL)::int + (project_id IS NOT NULL)::int + (division_id IS NOT NULL)::int = 1",
            name="ck_document_link_exactly_one_scope",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    # The place: a folder (whose unit is copied below so unit filters need
    # no join), or — folder_id NULL — the top level of that unit.
    folder_id = Column(UUID(as_uuid=True), ForeignKey("folders.id", ondelete="CASCADE"), nullable=True, index=True)
    department_id = Column(UUID(as_uuid=True), ForeignKey("departments.id", ondelete="CASCADE"), nullable=True, index=True)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True)
    division_id = Column(UUID(as_uuid=True), ForeignKey("divisions.id", ondelete="CASCADE"), nullable=True, index=True)
    max_role = Column(Enum(GrantRole, name="grant_role"), nullable=False, default=GrantRole.reader)
    can_download = Column(Boolean, nullable=False, default=True, server_default=text("true"))
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    document = relationship("Document")
