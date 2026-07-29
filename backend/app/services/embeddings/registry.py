from sqlalchemy.orm import Session

from app.config import settings

# Shared target dimension across all embedding providers, so the pgvector
# column stays one stable shape across provider swaps (see the migration in
# backend/alembic/versions/0013_ai_document_chunks.py). Providers that can't
# hit this natively must be excluded rather than silently mismatched.
TARGET_DIMENSION = 1024

_DEFAULT_PROVIDER = "mistral"
_DEFAULT_MODELS = {
    "mistral": "mistral-embed",
    "voyage": "voyage-4",
}


def _build_provider(name: str, model: str):
    if name == "mistral":
        from app.services.embeddings.mistral import MistralEmbeddingProvider

        if not settings.MISTRAL_API_KEY:
            raise RuntimeError("MISTRAL_API_KEY is not configured")
        return MistralEmbeddingProvider(api_key=settings.MISTRAL_API_KEY, model=model)
    if name == "voyage":
        from app.services.embeddings.voyage import VoyageEmbeddingProvider

        if not settings.VOYAGE_API_KEY:
            raise RuntimeError("VOYAGE_API_KEY is not configured")
        return VoyageEmbeddingProvider(api_key=settings.VOYAGE_API_KEY, model=model)
    raise ValueError(f"Unknown embedding provider: {name!r}")


def get_embedding_provider(db: Session | None = None):
    """Reads ai.embedding_provider/ai.embedding_model from platform_settings
    (falls back to Mistral if unset), instantiates from the configured API
    keys. Opens its own SessionLocal when db is None — for callers outside
    the request DI graph (background tasks, the backfill script)."""
    owns_session = db is None
    if owns_session:
        from app.database import SessionLocal

        db = SessionLocal()
    try:
        from app.models import PlatformSetting

        provider_row = db.query(PlatformSetting).filter(PlatformSetting.key == "ai.embedding_provider").first()
        model_row = db.query(PlatformSetting).filter(PlatformSetting.key == "ai.embedding_model").first()

        provider_name = provider_row.value_json if provider_row and provider_row.value_json else _DEFAULT_PROVIDER
        model = model_row.value_json if model_row and model_row.value_json else _DEFAULT_MODELS.get(provider_name)
        return _build_provider(provider_name, model)
    finally:
        if owns_session:
            db.close()
