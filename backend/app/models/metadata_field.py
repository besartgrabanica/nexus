import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, Enum, ForeignKey, Index, Integer, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.database import Base


def _now():
    return datetime.now(timezone.utc)


class MetadataFieldType(str, enum.Enum):
    text = "text"
    number = "number"
    date = "date"
    boolean = "boolean"
    select = "select"


class MetadataFieldDefinition(Base):
    __tablename__ = "metadata_field_definitions"
    __table_args__ = (
        CheckConstraint(
            "(department_id IS NOT NULL)::int + (project_id IS NOT NULL)::int = 1",
            name="ck_metadata_field_exactly_one_scope",
        ),
        Index(
            "uq_metadata_field_department_key",
            "department_id",
            "field_key",
            unique=True,
            postgresql_where=text("department_id IS NOT NULL"),
        ),
        Index(
            "uq_metadata_field_project_key",
            "project_id",
            "field_key",
            unique=True,
            postgresql_where=text("project_id IS NOT NULL"),
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    department_id = Column(UUID(as_uuid=True), ForeignKey("departments.id", ondelete="CASCADE"), nullable=True, index=True)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True)
    field_key = Column(String, nullable=False)
    label = Column(String, nullable=False)
    field_type = Column(Enum(MetadataFieldType, name="metadata_field_type"), nullable=False)
    required = Column(Boolean, nullable=False, default=False)
    select_options = Column(JSONB, nullable=True)
    sort_order = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), default=_now)
    updated_at = Column(DateTime(timezone=True), default=_now, onupdate=_now)


class DocumentMetadataValue(Base):
    __tablename__ = "document_metadata_values"
    __table_args__ = (UniqueConstraint("document_id", "field_definition_id", name="uq_document_metadata_field"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    field_definition_id = Column(
        UUID(as_uuid=True), ForeignKey("metadata_field_definitions.id", ondelete="CASCADE"), nullable=False
    )
    value = Column(JSONB, nullable=False)

    field_definition = relationship("MetadataFieldDefinition")
