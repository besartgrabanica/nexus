"""OpenID Connect client (authorization-code flow with PKCE).

Provider-agnostic: everything provider-specific comes from the issuer's
discovery document. No extra dependencies — httpx for the three HTTP calls
and python-jose for ID-token verification, both already in use.
"""

import base64
import hashlib
import logging
import secrets
import threading
import time
from urllib.parse import urlencode

import httpx
from jose import JWTError, jwt

from app.config import settings

logger = logging.getLogger("nexus.oidc")

# Asymmetric algorithms only. In particular never HS256: with a symmetric
# algorithm the "public" client secret would double as the signing key.
_ALLOWED_ALGORITHMS = {"RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512"}
_CACHE_TTL_SECONDS = 3600
_HTTP_TIMEOUT = 10.0


class OidcError(Exception):
    """Sign-in could not be completed. `code` is a short machine-readable
    reason shown (mapped to a friendly message) on the login page."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.code = code


_lock = threading.Lock()
_cache: dict[str, tuple[float, dict]] = {}


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def _fetch_json(url: str) -> dict:
    response = httpx.get(url, timeout=_HTTP_TIMEOUT, headers={"Accept": "application/json"})
    response.raise_for_status()
    return response.json()


def _post_form(url: str, data: dict, auth: tuple[str, str] | None) -> dict:
    response = httpx.post(url, data=data, auth=auth, timeout=_HTTP_TIMEOUT, headers={"Accept": "application/json"})
    if response.status_code >= 400:
        # The body can name the cause (e.g. invalid_client) — worth logging,
        # never worth showing to the person signing in.
        logger.warning("OIDC token endpoint returned %s: %s", response.status_code, response.text[:500])
        response.raise_for_status()
    return response.json()


def _cached(key: str, loader, *, force: bool = False) -> dict:
    now = time.monotonic()
    with _lock:
        hit = _cache.get(key)
        if hit and not force and now - hit[0] < _CACHE_TTL_SECONDS:
            return hit[1]
    value = loader()
    with _lock:
        _cache[key] = (now, value)
    return value


def _issuer() -> str:
    return settings.OIDC_ISSUER_URL.strip().rstrip("/")


def redirect_uri() -> str:
    return f"{settings.FRONTEND_URL.rstrip('/')}/api/auth/sso/callback"


def discovery() -> dict:
    def _load() -> dict:
        document = _fetch_json(f"{_issuer()}/.well-known/openid-configuration")
        # The document must describe the issuer we asked for — otherwise a
        # misconfigured URL could silently point sign-in at another tenant.
        if str(document.get("issuer", "")).rstrip("/") != _issuer():
            raise OidcError("provider_misconfigured", f"Discovery issuer {document.get('issuer')!r} != {_issuer()!r}")
        for field in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
            if not document.get(field):
                raise OidcError("provider_misconfigured", f"Discovery document is missing {field}")
        return document

    try:
        return _cached("discovery", _load)
    except OidcError:
        raise
    except Exception as exc:
        raise OidcError("provider_unreachable", f"Could not load OIDC discovery document: {exc}") from exc


def _jwks(*, force: bool = False) -> dict:
    try:
        return _cached("jwks", lambda: _fetch_json(discovery()["jwks_uri"]), force=force)
    except OidcError:
        raise
    except Exception as exc:
        raise OidcError("provider_unreachable", f"Could not load OIDC signing keys: {exc}") from exc


def new_pkce_pair() -> tuple[str, str]:
    """Returns (code_verifier, code_challenge) for the S256 method."""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return verifier, base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def authorization_url(*, state: str, nonce: str, code_challenge: str) -> str:
    params = {
        "response_type": "code",
        "client_id": settings.OIDC_CLIENT_ID,
        "redirect_uri": redirect_uri(),
        "scope": settings.OIDC_SCOPES,
        "state": state,
        "nonce": nonce,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    endpoint = discovery()["authorization_endpoint"]
    return f"{endpoint}{'&' if '?' in endpoint else '?'}{urlencode(params)}"


def exchange_code(*, code: str, code_verifier: str) -> dict:
    """Swaps the one-time authorization code for tokens. Returns the token
    response (must contain id_token)."""
    document = discovery()
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri(),
        "code_verifier": code_verifier,
        "client_id": settings.OIDC_CLIENT_ID,
    }
    auth = None
    if settings.OIDC_CLIENT_SECRET:
        methods = document.get("token_endpoint_auth_methods_supported") or ["client_secret_basic"]
        if "client_secret_post" in methods:
            data["client_secret"] = settings.OIDC_CLIENT_SECRET
        else:
            auth = (settings.OIDC_CLIENT_ID, settings.OIDC_CLIENT_SECRET)
    try:
        tokens = _post_form(document["token_endpoint"], data, auth)
    except Exception as exc:
        raise OidcError("token_exchange_failed", f"Token endpoint request failed: {exc}") from exc
    if not tokens.get("id_token"):
        raise OidcError("token_exchange_failed", "Token response contained no id_token")
    return tokens


def _signing_key(kid: str | None, algorithm: str) -> dict:
    def _find(keys: list[dict]) -> dict | None:
        candidates = [k for k in keys if k.get("use", "sig") == "sig"]
        if kid is not None:
            return next((k for k in candidates if k.get("kid") == kid), None)
        return candidates[0] if len(candidates) == 1 else None

    key = _find(_jwks().get("keys", []))
    if key is None:
        # Providers rotate keys — refetch once before giving up.
        key = _find(_jwks(force=True).get("keys", []))
    if key is None:
        raise OidcError("invalid_token", f"No signing key matches kid={kid!r}")
    return key


def verify_id_token(id_token: str, *, nonce: str, access_token: str | None = None) -> dict:
    """Verifies signature, issuer, audience, expiry and nonce. Returns the claims."""
    try:
        header = jwt.get_unverified_header(id_token)
    except JWTError as exc:
        raise OidcError("invalid_token", f"Malformed ID token: {exc}") from exc

    algorithm = header.get("alg")
    if algorithm not in _ALLOWED_ALGORITHMS:
        raise OidcError("invalid_token", f"ID token algorithm {algorithm!r} is not accepted")

    key = _signing_key(header.get("kid"), algorithm)
    try:
        claims = jwt.decode(
            id_token,
            key,
            algorithms=[algorithm],
            audience=settings.OIDC_CLIENT_ID,
            issuer=discovery()["issuer"],
            access_token=access_token,
            options={
                "require_exp": True,
                "require_iat": True,
                "require_sub": True,
                # at_hash can only be checked when the provider also returned an access token.
                "verify_at_hash": access_token is not None,
            },
        )
    except JWTError as exc:
        raise OidcError("invalid_token", f"ID token rejected: {exc}") from exc

    if not nonce or not secrets.compare_digest(str(claims.get("nonce", "")), nonce):
        raise OidcError("invalid_token", "ID token nonce does not match this sign-in attempt")
    return claims


def email_from_claims(claims: dict) -> str:
    """The signed-in person's email. Providers that put a real mailbox in
    `preferred_username`/`upn` instead of `email` (Microsoft Entra ID without
    the optional email claim) are covered by the fallbacks."""
    if claims.get("email_verified") is False:
        raise OidcError("email_not_verified", "The identity provider reports this email as unverified")
    for name in ("email", "preferred_username", "upn"):
        value = claims.get(name)
        if isinstance(value, str) and "@" in value and " " not in value.strip():
            return value.strip().lower()
    raise OidcError("no_email", "The identity provider did not supply an email address")
