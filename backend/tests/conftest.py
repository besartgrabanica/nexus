import os
import shutil
import tempfile

os.environ.setdefault("DATABASE_URL", "postgresql://nexus_user:nexus_pass@localhost:55432/nexus_test")
os.environ.setdefault("SECRET_KEY", "test-secret-key")
os.environ.setdefault("NEXUS_ROOT_ADMIN_KEY", "test-root-admin-key")

_storage_dir = tempfile.mkdtemp(prefix="nexus_test_storage_")
os.environ["STORAGE_ROOT"] = _storage_dir

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.core.security import create_access_token, hash_password
from app.database import Base, get_db
from app.main import app
from app.models import Department, User

engine = create_engine(settings.DATABASE_URL)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False)


@pytest.fixture(scope="session", autouse=True)
def _cleanup_storage():
    yield
    shutil.rmtree(_storage_dir, ignore_errors=True)


@pytest.fixture()
def db():
    connection = engine.connect()
    transaction = connection.begin()
    session = TestingSessionLocal(bind=connection)

    nested = connection.begin_nested()

    @event.listens_for(session, "after_transaction_end")
    def restart_savepoint(sess, trans):
        nonlocal nested
        if not nested.is_active:
            nested = connection.begin_nested()

    yield session

    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture()
def client(db):
    def _get_db_override():
        yield db

    app.dependency_overrides[get_db] = _get_db_override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def operations_department(db):
    return db.query(Department).filter(Department.name == "Operations").first()


def make_user(db, email="user@example.com", *, superadmin=False, active=True) -> User:
    user = User(
        email=email,
        full_name="Test User",
        hashed_password=hash_password("password123"),
        is_superadmin=superadmin,
        is_active=active,
    )
    db.add(user)
    db.flush()
    return user


def auth_headers(user: User) -> dict:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}
