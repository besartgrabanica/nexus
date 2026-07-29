from sqlalchemy.orm import Session

from app.config import settings

_DEFAULT_PROVIDER = "mistral"
_DEFAULT_MODELS = {
    "mistral": "mistral-large-latest",
    "anthropic": "claude-sonnet-5",
}


def _build_provider(name: str, model: str):
    if name == "mistral":
        from app.services.generation.mistral import MistralGenerationProvider

        if not settings.MISTRAL_API_KEY:
            raise RuntimeError("MISTRAL_API_KEY is not configured")
        return MistralGenerationProvider(api_key=settings.MISTRAL_API_KEY, model=model)
    if name == "anthropic":
        from app.services.generation.anthropic_provider import AnthropicGenerationProvider

        if not settings.ANTHROPIC_API_KEY:
            raise RuntimeError("ANTHROPIC_API_KEY is not configured")
        return AnthropicGenerationProvider(api_key=settings.ANTHROPIC_API_KEY, model=model)
    raise ValueError(f"Unknown generation provider: {name!r}")


def get_generation_provider(db: Session | None = None):
    """Mirrors app.services.embeddings.registry.get_embedding_provider —
    reads ai.generation_provider/ai.generation_model from platform_settings,
    falls back to Mistral if unset. Unlike embeddings, switching generation
    provider is a free runtime toggle (it doesn't touch stored data)."""
    owns_session = db is None
    if owns_session:
        from app.database import SessionLocal

        db = SessionLocal()
    try:
        from app.models import PlatformSetting

        provider_row = db.query(PlatformSetting).filter(PlatformSetting.key == "ai.generation_provider").first()
        model_row = db.query(PlatformSetting).filter(PlatformSetting.key == "ai.generation_model").first()

        provider_name = provider_row.value_json if provider_row and provider_row.value_json else _DEFAULT_PROVIDER
        model = model_row.value_json if model_row and model_row.value_json else _DEFAULT_MODELS.get(provider_name)
        return _build_provider(provider_name, model)
    finally:
        if owns_session:
            db.close()
