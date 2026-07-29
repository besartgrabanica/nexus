from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Required — fail fast if missing from the environment/.env
    DATABASE_URL: str
    SECRET_KEY: str
    NEXUS_ROOT_ADMIN_KEY: str

    # Auth
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    PASSWORD_RESET_EXPIRE_HOURS: int = 2
    INVITATION_EXPIRE_DAYS: int = 7

    # Storage
    STORAGE_ROOT: str = "/var/nexus/storage"
    MAX_UPLOAD_SIZE_MB: int = 100

    # Bootstrap superadmin (idempotent — created on first startup if no users exist)
    NEXUS_BOOTSTRAP_ADMIN_EMAIL: str | None = None
    NEXUS_BOOTSTRAP_ADMIN_PASSWORD: str | None = None
    NEXUS_BOOTSTRAP_ADMIN_NAME: str = "Nexus Admin"

    # Email (SMTP) — used for invitation and password-reset links
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "Nexus <noreply@example.com>"
    SMTP_TLS: bool = True

    FRONTEND_URL: str = "http://localhost:3000"

    # Collabora Online / WOPI integration
    WOPI_TOKEN_TTL_MINUTES: int = 480
    COLLABORA_WOPI_HOST_REGEX: str = ""

    # AI / embeddings — provider API keys. Which provider/model is actually
    # active is chosen at runtime via the platform_settings table (superadmin-
    # editable), not here; these are just the secrets each provider needs.
    MISTRAL_API_KEY: str | None = None
    VOYAGE_API_KEY: str | None = None
    ANTHROPIC_API_KEY: str | None = None
    OPENAI_API_KEY: str | None = None
    GEMINI_API_KEY: str | None = None

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
