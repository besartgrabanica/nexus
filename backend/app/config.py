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

    # Bootstrap Administrator (idempotent — created on first startup if no users exist)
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

    # Single sign-on (OpenID Connect). Enabled when OIDC_ISSUER_URL and
    # OIDC_CLIENT_ID are both set. Works with any standards-compliant
    # provider (Microsoft Entra ID, Google Workspace, Keycloak, Okta, ...).
    # Register {FRONTEND_URL}/api/auth/sso/callback as the redirect URI.
    OIDC_ISSUER_URL: str = ""
    OIDC_CLIENT_ID: str = ""
    OIDC_CLIENT_SECRET: str = ""
    OIDC_SCOPES: str = "openid email profile"
    # Label on the login page's SSO button: "Sign in with <name>".
    OIDC_PROVIDER_NAME: str = "SSO"
    # False (default): SSO only signs in people who already have a Nexus
    # account (matched by email). True: a first-time SSO sign-in creates
    # the account, with no grants — they see nothing until given access.
    OIDC_AUTO_PROVISION: bool = False
    # Optional comma-separated allowlist (e.g. "example.com,example.org")
    # applied to every SSO sign-in. Empty = any domain the provider vouches for.
    OIDC_ALLOWED_EMAIL_DOMAINS: str = ""
    # False: only Superadmins may still sign in with a password (break-glass
    # for when the identity provider is unreachable); everyone else must use SSO.
    PASSWORD_LOGIN_ENABLED: bool = True

    # Collabora Online / WOPI integration
    WOPI_TOKEN_TTL_MINUTES: int = 480
    # Where the backend itself can reach Collabora (e.g. http://collabora:9980) —
    # used to turn office files into pages for people without the download
    # right when LibreOffice is not installed next to the backend.
    COLLABORA_INTERNAL_URL: str = ""
    COLLABORA_WOPI_HOST_REGEX: str = ""

    # AI / embeddings — provider API keys. Which provider/model is actually
    # active is chosen at runtime via the platform_settings table (Administrator-
    # editable), not here; these are just the secrets each provider needs.
    MISTRAL_API_KEY: str | None = None
    VOYAGE_API_KEY: str | None = None
    ANTHROPIC_API_KEY: str | None = None
    OPENAI_API_KEY: str | None = None
    GEMINI_API_KEY: str | None = None

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def oidc_enabled(self) -> bool:
        return bool(self.OIDC_ISSUER_URL.strip() and self.OIDC_CLIENT_ID.strip())

    @property
    def oidc_allowed_email_domains(self) -> set[str]:
        return {d.strip().lower().lstrip("@") for d in self.OIDC_ALLOWED_EMAIL_DOMAINS.split(",") if d.strip()}


settings = Settings()
