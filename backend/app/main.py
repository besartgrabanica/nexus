import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.core.security import hash_password
from app.database import SessionLocal
from app.models import User
from app.routers import (
    admin_api_keys,
    auth,
    departments,
    divisions,
    documents,
    grants,
    invitations,
    platform_settings,
    projects,
    users,
)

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
                is_superadmin=True,
            )
        )
        db.commit()
        logger.info("Created bootstrap superadmin %s", settings.NEXUS_BOOTSTRAP_ADMIN_EMAIL)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    _seed_bootstrap_admin()
    yield


app = FastAPI(title="Nexus", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(invitations.router)
app.include_router(users.router)
app.include_router(departments.router)
app.include_router(projects.router)
app.include_router(divisions.router)
app.include_router(grants.router)
app.include_router(documents.router)
app.include_router(admin_api_keys.router)
app.include_router(platform_settings.router)


@app.get("/health")
def health():
    return {"status": "ok"}
