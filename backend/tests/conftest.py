import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.db import Base, get_db, make_engine
from app.main import app
from app.reference.releases import sync_releases


@pytest.fixture
def client(tmp_path, monkeypatch):
    """A test client on a fresh in-memory database. The app's lifespan is not run,
    so the real database file is never touched."""
    # Uploaded files go to a temporary folder, never the real storage.
    monkeypatch.setattr(get_settings(), "attachments_dir", str(tmp_path / "attachments"))
    engine = make_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with TestSession() as db:
        sync_releases(db)

    def override_get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app, headers={"X-User": "tester"})
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture
def release_ids(client):
    return {r["code"]: r["id"] for r in client.get("/api/releases").json()}
