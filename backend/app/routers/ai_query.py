from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.auth_deps import Principal, get_principal
from app.core.permissions import filter_documents_by_access
from app.core.rate_limit import limiter
from app.database import get_db
from app.models import Document, DocumentChunk, DocumentVersion, GrantRole
from app.schemas.ai_query import AiQueryIn, AiQueryOut, CitationOut
from app.services.audit import record_event
from app.services.embeddings import get_embedding_provider
from app.services.generation import get_generation_provider

router = APIRouter(prefix="/api/ai", tags=["ai"])

_DEFAULT_TOP_K = 8

_SYSTEM_PROMPT = (
    "You are a document-question-answering assistant. Answer the user's question "
    "using ONLY the excerpts provided below, each labeled with its source document. "
    "If the excerpts don't contain enough information to answer, say so plainly "
    "rather than guessing or using outside knowledge. Never fabricate a citation or "
    "refer to a document not shown in the excerpts."
)

_SCOPE_COLUMNS = {
    "department": Document.department_id,
    "project": Document.project_id,
    "division": Document.division_id,
}


def get_embedding_provider_dep(db: Session = Depends(get_db)):
    return get_embedding_provider(db)


def get_generation_provider_dep(db: Session = Depends(get_db)):
    return get_generation_provider(db)


def _retrieval_top_k(db: Session) -> int:
    from app.models import PlatformSetting

    row = db.query(PlatformSetting).filter(PlatformSetting.key == "ai.retrieval_top_k").first()
    if row and row.value_json:
        try:
            return int(row.value_json)
        except (TypeError, ValueError):
            pass
    return _DEFAULT_TOP_K


@router.post("/query", response_model=AiQueryOut)
@limiter.limit("10/minute")
def ai_query(
    request: Request,
    payload: AiQueryIn,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
    embedding_provider=Depends(get_embedding_provider_dep),
    generation_provider=Depends(get_generation_provider_dep),
):
    # 1. Compute accessible documents (current version only, not soft-deleted)
    # BEFORE anything reaches an embedding or generation provider.
    accessible_query = (
        db.query(Document)
        .join(DocumentVersion, Document.current_version_id == DocumentVersion.id)
        .filter(Document.deleted_at.is_(None))
    )
    accessible_query = filter_documents_by_access(accessible_query, principal, db, GrantRole.viewer)

    if payload.scope is not None:
        # Intersects with (never escalates beyond) what filter_documents_by_access
        # already allows — this is an additional AND filter, not a replacement.
        accessible_query = accessible_query.filter(_SCOPE_COLUMNS[payload.scope.type] == payload.scope.id)

    accessible_documents = accessible_query.all()
    if not accessible_documents:
        return AiQueryOut(answer="I don't have access to any documents matching that scope.", citations=[])
    accessible_doc_ids = {document.id for document in accessible_documents}
    documents_by_id = {document.id: document for document in accessible_documents}

    # 2. RBAC-scoped ANN search. embedded_provider/model filter excludes
    # chunks embedded under a since-replaced provider (mid-backfill).
    query_vector = embedding_provider.embed([payload.question], input_type="query").vectors[0]

    rows = (
        db.query(DocumentChunk, Document)
        .join(DocumentVersion, DocumentChunk.document_version_id == DocumentVersion.id)
        .join(Document, DocumentVersion.document_id == Document.id)
        .filter(Document.id.in_(accessible_doc_ids))
        .filter(Document.current_version_id == DocumentVersion.id)
        .filter(DocumentVersion.embedded_provider == embedding_provider.provider_name)
        .filter(DocumentVersion.embedded_model == embedding_provider.model)
        .order_by(DocumentChunk.embedding.cosine_distance(query_vector))
        .limit(_retrieval_top_k(db))
        .all()
    )
    if not rows:
        return AiQueryOut(answer="I couldn't find anything relevant in the documents you have access to.", citations=[])

    # 3. Generate, citing every retrieved chunk as a source (v1: full
    # retrieved-chunk list rather than parsed per-claim [1]/[2] markers —
    # simpler and robust across differently-behaved generation providers).
    excerpts = []
    citations = []
    for i, (chunk, document) in enumerate(rows, start=1):
        excerpts.append(f'[{i}] From "{document.title}":\n{chunk.content}')
        citations.append(
            CitationOut(
                document_id=document.id,
                document_title=document.title,
                version_id=chunk.document_version_id,
                chunk_index=chunk.chunk_index,
                snippet=chunk.content[:280],
            )
        )

    user_prompt = "\n\n".join(excerpts) + f"\n\nQuestion: {payload.question}"
    result = generation_provider.generate(system_prompt=_SYSTEM_PROMPT, user_prompt=user_prompt)

    for doc_id in {citation.document_id for citation in citations}:
        record_event(
            db,
            document=documents_by_id[doc_id],
            event_type="ai_query",
            principal=principal,
            metadata={"question": payload.question},
        )

    return AiQueryOut(answer=result.text, citations=citations)
