import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_principal
from app.core.permissions import Scope, check_access, check_document_access, document_scope, resolve_metadata_fields_for_scope
from app.database import get_db
from app.models import Department, Document, DocumentMetadataValue, GrantRole, MetadataFieldDefinition, MetadataFieldType, Project
from app.routers.documents import _get_document_or_404
from app.schemas.metadata_field import (
    DocumentMetadataValueIn,
    DocumentMetadataValueOut,
    MetadataFieldDefinitionCreate,
    MetadataFieldDefinitionOut,
    MetadataFieldDefinitionUpdate,
)

router = APIRouter(tags=["metadata-fields"])


def _def_scope(field_def: MetadataFieldDefinition) -> Scope:
    return Scope(department_id=field_def.department_id, project_id=field_def.project_id)


def _validate_value(field_def: MetadataFieldDefinition, value) -> None:
    if field_def.field_type == MetadataFieldType.text:
        ok = isinstance(value, str)
    elif field_def.field_type == MetadataFieldType.number:
        ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    elif field_def.field_type == MetadataFieldType.boolean:
        ok = isinstance(value, bool)
    elif field_def.field_type == MetadataFieldType.date:
        ok = isinstance(value, str)
        if ok:
            try:
                date.fromisoformat(value)
            except ValueError:
                ok = False
    elif field_def.field_type == MetadataFieldType.select:
        ok = isinstance(value, str) and value in (field_def.select_options or [])
    else:
        ok = False
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Value for '{field_def.field_key}' does not match field type {field_def.field_type.value}",
        )


@router.post("/api/metadata-fields", response_model=MetadataFieldDefinitionOut)
def create_metadata_field(
    payload: MetadataFieldDefinitionCreate, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    scope = Scope(department_id=payload.department_id, project_id=payload.project_id)
    if payload.department_id and not db.get(Department, payload.department_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")
    if payload.project_id and not db.get(Project, payload.project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    check_access(db, principal, GrantRole.admin, scope)

    field_def = MetadataFieldDefinition(
        department_id=payload.department_id,
        project_id=payload.project_id,
        field_key=payload.field_key,
        label=payload.label,
        field_type=payload.field_type,
        required=payload.required,
        select_options=payload.select_options,
        sort_order=payload.sort_order,
    )
    db.add(field_def)
    db.commit()
    db.refresh(field_def)
    return field_def


@router.get("/api/metadata-fields", response_model=list[MetadataFieldDefinitionOut])
def list_metadata_fields(
    department_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    division_id: uuid.UUID | None = None,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    scope = Scope(department_id=department_id, project_id=project_id, division_id=division_id)
    return resolve_metadata_fields_for_scope(db, scope)


@router.patch("/api/metadata-fields/{field_id}", response_model=MetadataFieldDefinitionOut)
def update_metadata_field(
    field_id: uuid.UUID,
    payload: MetadataFieldDefinitionUpdate,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    field_def = db.get(MetadataFieldDefinition, field_id)
    if not field_def:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Metadata field not found")
    check_access(db, principal, GrantRole.admin, _def_scope(field_def))

    if payload.label is not None:
        field_def.label = payload.label
    if payload.required is not None:
        field_def.required = payload.required
    if payload.select_options is not None:
        field_def.select_options = payload.select_options
    if payload.sort_order is not None:
        field_def.sort_order = payload.sort_order
    db.commit()
    db.refresh(field_def)
    return field_def


@router.delete("/api/metadata-fields/{field_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_metadata_field(field_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    field_def = db.get(MetadataFieldDefinition, field_id)
    if not field_def:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Metadata field not found")
    check_access(db, principal, GrantRole.admin, _def_scope(field_def))
    db.delete(field_def)
    db.commit()


@router.get("/api/documents/{document_id}/metadata", response_model=list[DocumentMetadataValueOut])
def get_document_metadata(document_id: uuid.UUID, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    document = _get_document_or_404(db, document_id)
    check_document_access(db, principal, GrantRole.viewer, document)
    return db.query(DocumentMetadataValue).filter(DocumentMetadataValue.document_id == document_id).all()


@router.put("/api/documents/{document_id}/metadata", response_model=list[DocumentMetadataValueOut])
def set_document_metadata(
    document_id: uuid.UUID,
    payload: list[DocumentMetadataValueIn],
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    document = _get_document_or_404(db, document_id)
    check_document_access(db, principal, GrantRole.editor, document)

    available = {f.id: f for f in resolve_metadata_fields_for_scope(db, document_scope(document))}
    existing = {
        v.field_definition_id: v
        for v in db.query(DocumentMetadataValue).filter(DocumentMetadataValue.document_id == document_id).all()
    }

    for item in payload:
        field_def = available.get(item.field_definition_id)
        if field_def is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="field_definition_id is not a valid field for this document's scope",
            )
        _validate_value(field_def, item.value)
        if item.field_definition_id in existing:
            existing[item.field_definition_id].value = item.value
        else:
            db.add(DocumentMetadataValue(document_id=document_id, field_definition_id=item.field_definition_id, value=item.value))

    db.commit()
    return db.query(DocumentMetadataValue).filter(DocumentMetadataValue.document_id == document_id).all()
