import mongomock
import pytest

import frontend.app as frontend_app
from database import initialize


@pytest.fixture
def db(monkeypatch):
    database = mongomock.MongoClient()["dorm_market_test"]
    initialize(database)
    monkeypatch.setattr(frontend_app, "connect", lambda: database)
    return database


@pytest.fixture
def client(db):
    frontend_app.app.config.update(TESTING=True, SECRET_KEY="test-secret")
    return frontend_app.app.test_client()

@pytest.fixture
def upload_files(tmp_path, monkeypatch):
    uploads = tmp_path / "uploads"
    uploads.mkdir(exist_ok=True)
    monkeypatch.setattr(frontend_app, "UPLOAD_DIR", uploads)
    return uploads