import mongomock
import pytest
import backend.app as backend_app
from database import initialize


@pytest.fixture
def db(monkeypatch):
    database = mongomock.MongoClient(tz_aware=True)["dorm_market_test"]
    initialize(database)
    monkeypatch.setattr(backend_app, "connect", lambda: database)
    return database


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setitem(backend_app.app.config, "TESTING", True)
    return backend_app.app.test_client()