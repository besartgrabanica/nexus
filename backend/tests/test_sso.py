import time
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwk, jwt

from app.config import settings
from app.core.rate_limit import limiter
from app.core.security import decode_token
from app.models import User
from app.services import oidc

from tests.conftest import make_user

ISSUER = "https://idp.example.test/realms/acme"
CLIENT_ID = "nexus-client"


def _make_key(kid):
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = private.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    public_pem = private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode()
    public_jwk = {**jwk.construct(public_pem, "RS256").to_dict(), "kid": kid, "use": "sig"}
    return pem, public_jwk


_PRIVATE_PEM, _PUBLIC_JWK = _make_key("key-1")
_OTHER_PRIVATE_PEM, _ = _make_key("key-1")  # same kid, different key: a forged signature


class FakeIdp:
    """Stands in for the identity provider's three HTTP endpoints."""

    def __init__(self):
        self.claims = {"sub": "idp-subject-1", "email": "sso.user@example.com", "name": "Sso User"}
        self.overrides = {}
        self.signing_pem = _PRIVATE_PEM
        self.algorithm = "RS256"
        self.token_requests = []
        self.fail_token_exchange = False
        self.nonce = None

    def fetch_json(self, url):
        if url == f"{ISSUER}/.well-known/openid-configuration":
            return {
                "issuer": ISSUER,
                "authorization_endpoint": f"{ISSUER}/authorize",
                "token_endpoint": f"{ISSUER}/token",
                "jwks_uri": f"{ISSUER}/jwks",
                "token_endpoint_auth_methods_supported": ["client_secret_post"],
            }
        if url == f"{ISSUER}/jwks":
            return {"keys": [_PUBLIC_JWK]}
        raise AssertionError(f"unexpected GET {url}")

    def post_form(self, url, data, auth):
        assert url == f"{ISSUER}/token"
        self.token_requests.append(data)
        if self.fail_token_exchange:
            raise RuntimeError("400 invalid_grant")
        now = int(time.time())
        claims = {
            "iss": ISSUER,
            "aud": CLIENT_ID,
            "iat": now,
            "exp": now + 300,
            "nonce": self.nonce,
            **self.claims,
            **self.overrides,
        }
        claims = {k: v for k, v in claims.items() if v is not None}
        key = self.signing_pem if self.algorithm == "RS256" else "shared-secret"
        return {"id_token": jwt.encode(claims, key, algorithm=self.algorithm, headers={"kid": "key-1"})}


@pytest.fixture()
def idp(monkeypatch):
    fake = FakeIdp()
    monkeypatch.setattr(settings, "OIDC_ISSUER_URL", ISSUER)
    monkeypatch.setattr(settings, "OIDC_CLIENT_ID", CLIENT_ID)
    monkeypatch.setattr(settings, "OIDC_CLIENT_SECRET", "client-secret")
    monkeypatch.setattr(settings, "OIDC_PROVIDER_NAME", "Acme ID")
    monkeypatch.setattr(settings, "OIDC_AUTO_PROVISION", False)
    monkeypatch.setattr(settings, "OIDC_ALLOWED_EMAIL_DOMAINS", "")
    monkeypatch.setattr(settings, "PASSWORD_LOGIN_ENABLED", True)
    monkeypatch.setattr(oidc, "_fetch_json", fake.fetch_json)
    monkeypatch.setattr(oidc, "_post_form", fake.post_form)
    oidc.clear_cache()
    # The SSO endpoints are rate-limited per client IP and the limiter's
    # counters outlive a single test — start each one from zero.
    limiter.reset()
    yield fake
    oidc.clear_cache()


def _start(client, idp):
    """Runs /login and returns the `state` the provider would echo back."""
    resp = client.get("/api/auth/sso/login", follow_redirects=False)
    assert resp.status_code == 302
    query = parse_qs(urlsplit(resp.headers["location"]).query)
    idp.nonce = query["nonce"][0]
    return query["state"][0], query


def _finish(client, state, code="auth-code"):
    return client.get("/api/auth/sso/callback", params={"code": code, "state": state}, follow_redirects=False)


def _sign_in(client, idp):
    state, _ = _start(client, idp)
    return _finish(client, state)


def _error(resp):
    assert resp.status_code == 302
    location = urlsplit(resp.headers["location"])
    assert location.path == "/login", resp.headers["location"]
    assert "access_token" not in resp.headers["location"]
    return parse_qs(location.query)["sso_error"][0]


def _tokens(resp):
    assert resp.status_code == 302
    location = urlsplit(resp.headers["location"])
    assert location.path == "/sso/callback", resp.headers["location"]
    assert location.query == ""  # tokens travel in the fragment only
    return {k: v[0] for k, v in parse_qs(location.fragment).items()}


# --- configuration ----------------------------------------------------------


def test_config_reports_disabled_by_default(client, monkeypatch):
    monkeypatch.setattr(settings, "OIDC_ISSUER_URL", "")
    monkeypatch.setattr(settings, "PASSWORD_LOGIN_ENABLED", False)
    body = client.get("/api/auth/sso/config").json()
    # Password login can't be switched off while SSO isn't configured — nobody could get in.
    assert body == {"enabled": False, "provider_name": settings.OIDC_PROVIDER_NAME, "password_login_enabled": True}
    assert _error(client.get("/api/auth/sso/login", follow_redirects=False)) == "not_configured"
    assert _error(client.get("/api/auth/sso/callback?code=x&state=y", follow_redirects=False)) == "not_configured"


def test_config_reports_enabled(client, idp):
    assert client.get("/api/auth/sso/config").json() == {
        "enabled": True,
        "provider_name": "Acme ID",
        "password_login_enabled": True,
    }


# --- the redirect to the provider -------------------------------------------


def test_login_redirects_to_provider_with_pkce_and_state_cookie(client, idp):
    resp = client.get("/api/auth/sso/login", follow_redirects=False)
    location = urlsplit(resp.headers["location"])
    query = {k: v[0] for k, v in parse_qs(location.query).items()}

    assert f"{location.scheme}://{location.netloc}{location.path}" == f"{ISSUER}/authorize"
    assert query["response_type"] == "code"
    assert query["client_id"] == CLIENT_ID
    assert query["redirect_uri"] == f"{settings.FRONTEND_URL}/api/auth/sso/callback"
    assert query["scope"] == "openid email profile"
    assert query["code_challenge_method"] == "S256"
    assert len(query["state"]) >= 32 and len(query["nonce"]) >= 32 and len(query["code_challenge"]) == 43

    cookie = resp.headers["set-cookie"]
    assert "nexus_sso_state=" in cookie and "HttpOnly" in cookie and "Path=/api/auth/sso" in cookie
    assert "samesite=lax" in cookie.lower()


def test_state_cookie_is_secure_when_served_over_https(client, idp, monkeypatch):
    monkeypatch.setattr(settings, "FRONTEND_URL", "https://nexus.example.com")
    resp = client.get("/api/auth/sso/login", follow_redirects=False)
    assert "Secure" in resp.headers["set-cookie"]


def test_unreachable_provider_fails_cleanly(client, idp, monkeypatch):
    def _down(url):
        raise RuntimeError("connection refused")

    monkeypatch.setattr(oidc, "_fetch_json", _down)
    assert _error(client.get("/api/auth/sso/login", follow_redirects=False)) == "provider_unreachable"


def test_discovery_for_a_different_issuer_is_rejected(client, idp, monkeypatch):
    monkeypatch.setattr(settings, "OIDC_ISSUER_URL", "https://idp.example.test/realms/other")
    monkeypatch.setattr(oidc, "_fetch_json", lambda url: idp.fetch_json(f"{ISSUER}/.well-known/openid-configuration"))
    assert _error(client.get("/api/auth/sso/login", follow_redirects=False)) == "provider_misconfigured"


# --- successful sign-in -----------------------------------------------------


def test_existing_user_signs_in_and_is_linked_by_email(client, db, idp):
    user = make_user(db, email="SSO.User@example.com")  # stored with different casing
    db.commit()

    resp = _sign_in(client, idp)
    tokens = _tokens(resp)

    assert decode_token(tokens["access_token"])["sub"] == str(user.id)
    assert decode_token(tokens["refresh_token"])["type"] == "refresh"
    db.refresh(user)
    assert user.oidc_subject == "idp-subject-1"
    # The issued token is a normal Nexus session.
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me.json()["email"] == "SSO.User@example.com"
    # One-time state cookie is cleared; the code was redeemed with the PKCE verifier.
    assert 'nexus_sso_state=""' in resp.headers["set-cookie"] or "Max-Age=0" in resp.headers["set-cookie"]
    request = idp.token_requests[0]
    assert request["grant_type"] == "authorization_code" and request["code"] == "auth-code"
    assert len(request["code_verifier"]) >= 43 and request["client_secret"] == "client-secret"


def test_linked_user_is_matched_by_subject_even_after_email_changes(client, db, idp):
    user = make_user(db, email="sso.user@example.com")
    db.commit()
    _tokens(_sign_in(client, idp))

    idp.claims["email"] = "renamed.user@example.com"
    tokens = _tokens(_sign_in(client, idp))
    assert decode_token(tokens["access_token"])["sub"] == str(user.id)
    assert db.query(User).count() == db.query(User).filter(User.email != "renamed.user@example.com").count()


def test_entra_style_claims_without_email_use_preferred_username(client, db, idp):
    user = make_user(db, email="sso.user@example.com")
    db.commit()
    idp.claims = {"sub": "entra-oid", "preferred_username": "sso.user@example.com", "name": "Sso User"}
    assert decode_token(_tokens(_sign_in(client, idp))["access_token"])["sub"] == str(user.id)


# --- who is allowed in ------------------------------------------------------


def test_unknown_user_is_rejected_unless_auto_provisioning(client, db, idp, monkeypatch):
    assert _error(_sign_in(client, idp)) == "no_account"
    assert db.query(User).filter(User.email == "sso.user@example.com").first() is None

    monkeypatch.setattr(settings, "OIDC_AUTO_PROVISION", True)
    tokens = _tokens(_sign_in(client, idp))
    created = db.query(User).filter(User.email == "sso.user@example.com").one()
    assert decode_token(tokens["access_token"])["sub"] == str(created.id)
    assert (created.full_name, created.oidc_subject, created.platform_role) == ("Sso User", "idp-subject-1", "member")
    # Provisioned with no access at all, and no usable password.
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}).json()
    assert me["grants"] == []
    assert client.post("/api/auth/token", data={"username": created.email, "password": ""}).status_code in (401, 422)


def test_domain_allowlist_applies_even_to_existing_accounts(client, db, idp, monkeypatch):
    make_user(db, email="sso.user@example.com")
    db.commit()
    monkeypatch.setattr(settings, "OIDC_ALLOWED_EMAIL_DOMAINS", "corp.example, @Other.Example")
    assert _error(_sign_in(client, idp)) == "domain_not_allowed"

    monkeypatch.setattr(settings, "OIDC_ALLOWED_EMAIL_DOMAINS", "corp.example, EXAMPLE.com")
    _tokens(_sign_in(client, idp))


def test_deactivated_account_cannot_sign_in(client, db, idp):
    make_user(db, email="sso.user@example.com", active=False)
    db.commit()
    assert _error(_sign_in(client, idp)) == "account_deactivated"


def test_account_linked_to_another_identity_is_not_rebound(client, db, idp):
    user = make_user(db, email="sso.user@example.com")
    user.oidc_subject = "someone-else"
    db.commit()
    assert _error(_sign_in(client, idp)) == "identity_conflict"
    db.refresh(user)
    assert user.oidc_subject == "someone-else"


def test_unverified_email_is_rejected(client, db, idp):
    make_user(db, email="sso.user@example.com")
    db.commit()
    idp.claims["email_verified"] = False
    assert _error(_sign_in(client, idp)) == "email_not_verified"


def test_missing_email_is_rejected(client, idp):
    idp.claims = {"sub": "idp-subject-1", "preferred_username": "not-an-email"}
    assert _error(_sign_in(client, idp)) == "no_email"


# --- forged / replayed / tampered responses ---------------------------------


@pytest.fixture()
def known_user(db):
    user = make_user(db, email="sso.user@example.com")
    db.commit()
    return user


def test_callback_without_state_cookie_is_rejected(client, idp, known_user):
    assert _error(_finish(client, "made-up-state")) == "session_expired"
    assert idp.token_requests == []


def test_callback_with_wrong_state_is_rejected(client, idp, known_user):
    _start(client, idp)
    assert _error(_finish(client, "attacker-chosen-state")) == "state_mismatch"
    assert idp.token_requests == []  # the code is never redeemed


def test_forged_state_cookie_is_rejected(client, idp, known_user):
    forged = jwt.encode(
        {"type": "sso_state", "state": "s", "nonce": "n", "code_verifier": "v", "exp": int(time.time()) + 60},
        "not-the-server-secret",
        algorithm="HS256",
    )
    client.cookies.set("nexus_sso_state", forged, path="/api/auth/sso")
    assert _error(_finish(client, "s")) == "session_expired"


def test_provider_error_is_surfaced(client, idp, known_user):
    _start(client, idp)
    resp = client.get("/api/auth/sso/callback", params={"error": "access_denied"}, follow_redirects=False)
    assert _error(resp) == "access_denied"


def test_failed_code_exchange_is_rejected(client, idp, known_user):
    idp.fail_token_exchange = True
    assert _error(_sign_in(client, idp)) == "token_exchange_failed"


@pytest.mark.parametrize(
    "overrides",
    [
        {"aud": "some-other-client"},
        {"iss": "https://evil.example.test"},
        {"exp": int(time.time()) - 3600},
        {"nonce": "replayed-from-another-login"},
        {"nonce": None},
        {"sub": None},
    ],
    ids=["wrong-audience", "wrong-issuer", "expired", "wrong-nonce", "no-nonce", "no-subject"],
)
def test_id_token_with_bad_claims_is_rejected(client, idp, known_user, overrides):
    state, _ = _start(client, idp)
    idp.overrides = overrides
    assert _error(_finish(client, state)) == "invalid_token"


def test_id_token_signed_by_an_unknown_key_is_rejected(client, idp, known_user):
    idp.signing_pem = _OTHER_PRIVATE_PEM
    assert _error(_sign_in(client, idp)) == "invalid_token"


def test_symmetric_algorithm_is_rejected(client, idp, known_user):
    idp.algorithm = "HS256"
    assert _error(_sign_in(client, idp)) == "invalid_token"


# --- enforcing SSO ----------------------------------------------------------


def test_password_login_can_be_restricted_to_superadmins(client, db, idp, monkeypatch):
    make_user(db, email="regular@example.com")
    make_user(db, email="breakglass@example.com", superadmin=True)
    db.commit()
    monkeypatch.setattr(settings, "PASSWORD_LOGIN_ENABLED", False)

    assert client.get("/api/auth/sso/config").json()["password_login_enabled"] is False
    regular = client.post("/api/auth/token", data={"username": "regular@example.com", "password": "password123"})
    assert regular.status_code == 403
    # A wrong password still looks like any other failed login.
    wrong = client.post("/api/auth/token", data={"username": "regular@example.com", "password": "nope"})
    assert wrong.status_code == 401
    admin = client.post("/api/auth/token", data={"username": "breakglass@example.com", "password": "password123"})
    assert admin.status_code == 200


def test_password_login_restriction_is_ignored_without_sso(client, db, monkeypatch):
    make_user(db, email="regular@example.com")
    db.commit()
    monkeypatch.setattr(settings, "OIDC_ISSUER_URL", "")
    monkeypatch.setattr(settings, "PASSWORD_LOGIN_ENABLED", False)
    resp = client.post("/api/auth/token", data={"username": "regular@example.com", "password": "password123"})
    assert resp.status_code == 200
