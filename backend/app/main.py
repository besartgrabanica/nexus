import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.config import settings
from app.core.rate_limit import limiter
from app.core.security import hash_password
from app.database import SessionLocal
from app.models import User
from app.routers import (
    access,
    links,
    access_log,
    admin_api_keys,
    ai_query,
    approvals,
    audit,
    auth,
    checkout,
    collabora,
    departments,
    divisions,
    document_shares,
    documents,
    folders,
    grants,
    invitations,
    metadata_fields,
    plane_integration,
    planner,
    platform_settings,
    projects,
    public_share,
    retention,
    share_links,
    sso,
    subscriptions,
    teams,
    threads,
    users,
    wiki,
    wiki_plus,
    wopi,
)

# Without this, every logger.info() call anywhere in the app (SMTP dry-run
# notifications for invitations/password-resets/approvals/subscriptions,
# etc.) is silently dropped under uvicorn — Python's root logger defaults to
# WARNING with no handler attached, so INFO records never reach stdout. Only
# the two standalone cron scripts (app/scripts/*) called their own
# basicConfig; the main server process never did. This is why "SMTP_HOST
# blank = dry-run, logged instead of sent" only ever worked inside pytest
# (caplog forces the level open for capture) and never in a real deployment.
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

logger = logging.getLogger("nexus")


def _seed_bootstrap_admin() -> None:
    if not settings.NEXUS_BOOTSTRAP_ADMIN_EMAIL or not settings.NEXUS_BOOTSTRAP_ADMIN_PASSWORD:
        return
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.email == settings.NEXUS_BOOTSTRAP_ADMIN_EMAIL).first()
        if existing:
            return
        db.add(
            User(
                email=settings.NEXUS_BOOTSTRAP_ADMIN_EMAIL,
                full_name=settings.NEXUS_BOOTSTRAP_ADMIN_NAME,
                hashed_password=hash_password(settings.NEXUS_BOOTSTRAP_ADMIN_PASSWORD),
                platform_role="administrator",
            )
        )
        db.commit()
        logger.info("Created bootstrap Administrator %s", settings.NEXUS_BOOTSTRAP_ADMIN_EMAIL)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    _seed_bootstrap_admin()
    yield


app = FastAPI(title="Nexus", lifespan=lifespan)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(sso.router)
app.include_router(access_log.router)
app.include_router(access.router)
app.include_router(invitations.router)
app.include_router(users.router)
app.include_router(departments.router)
app.include_router(projects.router)
app.include_router(divisions.router)
app.include_router(teams.router)
app.include_router(grants.router)
app.include_router(links.router)  # before documents: /check-duplicate must not be taken for a document id
app.include_router(documents.router)
app.include_router(document_shares.router)
app.include_router(folders.router)
app.include_router(audit.router)
app.include_router(checkout.router)
app.include_router(metadata_fields.router)
app.include_router(collabora.router)
app.include_router(wopi.router)
app.include_router(retention.router)
app.include_router(approvals.router)
app.include_router(subscriptions.router)
app.include_router(share_links.router)
app.include_router(public_share.router)
app.include_router(admin_api_keys.router)
app.include_router(platform_settings.router)
app.include_router(ai_query.router)
app.include_router(threads.router)
app.include_router(planner.router)
app.include_router(plane_integration.router)
app.include_router(wiki.router)
app.include_router(wiki_plus.router)
app.include_router(wiki_plus.documents_router)


@app.get("/health")
def health():
    return {"status": "ok"}
