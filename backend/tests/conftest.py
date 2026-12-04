import itertools

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.db import Base, get_db, make_engine
from app.main import app
from app.models import Role, User
from app.reference.releases import sync_releases
from app.security import hash_password, sync_roles

ADMIN_PASSWORD = "admin-test-password-123"
USER_PASSWORD = "user-test-password-123"
_counter = itertools.count(1)


@pytest.fixture(autouse=True)
def _no_real_shared_folder(tmp_path_factory, monkeypatch):
    """Tests never see this PC's real shared folder (they would copy files into it)."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path_factory.mktemp("localappdata")))
    monkeypatch.setattr(get_settings(), "shared_folder", None)


@pytest.fixture
def db_session(tmp_path, monkeypatch):
    """A fresh in-memory database for each test. The app's lifespan is not run,
    so the real database file is never touched."""
    # Uploaded files go to a temporary folder, never the real storage.
    monkeypatch.setattr(get_settings(), "attachments_dir", str(tmp_path / "attachments"))
    engine = make_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with TestSession() as db:
        sync_releases(db)
        sync_roles(db)

    def override_get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestSession
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture
def anon(db_session):
    """A client that is not signed in (from a non-local address unless told otherwise)."""

    def make(local: bool = False) -> TestClient:
        return TestClient(app, client=("127.0.0.1", 50000) if local else ("203.0.113.5", 50000))

    return make


def sign_in(username: str, password: str) -> TestClient:
    c = TestClient(app)
    resp = c.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return c


@pytest.fixture
def client(db_session):
    """Signed in as the admin (can do everything)."""
    with db_session() as db:
        db.add(User(username="admin", display_name="Admin", is_admin=True, password_hash=hash_password(ADMIN_PASSWORD)))
        db.commit()
    return sign_in("admin", ADMIN_PASSWORD)


@pytest.fixture
def user_as(client, db_session):
    """Create a user with the given role and return a client signed in as them."""

    def make(role: str | None = "Editor", username: str | None = None) -> TestClient:
        username = username or f"user{next(_counter)}"
        with db_session() as db:
            role_obj = db.scalar(select(Role).where(Role.name == role)) if role else None
            db.add(User(username=username, display_name=username.title(), role=role_obj,
                        password_hash=hash_password(USER_PASSWORD)))
            db.commit()
        return sign_in(username, USER_PASSWORD)

    return make


@pytest.fixture
def release_ids(client):
    return {r["code"]: r["id"] for r in client.get("/api/releases").json()}
