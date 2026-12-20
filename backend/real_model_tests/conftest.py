import os
import threading

os.environ["ARENAHUB_ENV"] = "test"
os.environ["ARENAHUB_DATABASE_URL"] = "sqlite://"
os.environ["ARENAHUB_SECRET_KEY"] = "synthetic-real-model-test-secret-not-for-production"
os.environ["ARENAHUB_AI_ENABLED"] = "true"

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.database import Base, get_db
from app.main import app
from app.routers import ai as ai_router


test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSession = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)


def override_get_db():
    db = TestSession()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="session", autouse=True)
def require_local_ollama():
    settings = get_settings()
    from urllib.parse import urlsplit

    host = urlsplit(settings.ollama_base_url).hostname
    if host not in {"127.0.0.1", "localhost", "::1"}:
        pytest.skip("Real-model tests permit only a loopback Ollama URL.")

    try:
        response = httpx.get(
            f"{settings.ollama_base_url}/api/tags",
            timeout=3,
        )
        response.raise_for_status()
    except (httpx.HTTPError, ValueError):
        pytest.skip("Local Ollama is unavailable.")

    models = {model.get("name") for model in response.json().get("models", [])}
    if settings.ollama_model not in models:
        pytest.skip(f"Configured local model {settings.ollama_model!r} is not available.")


@pytest.fixture(autouse=True)
def isolate_database_and_controls(monkeypatch):
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    original_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr(ai_router, "_rate_limiter", ai_router.ProcessLocalRateLimiter())
    monkeypatch.setattr(
        ai_router,
        "_provider_slots",
        threading.BoundedSemaphore(ai_router.MAX_CONCURRENT_PROVIDER_REQUESTS),
    )
    yield
    app.dependency_overrides.clear()
    app.dependency_overrides.update(original_overrides)


@pytest.fixture
def db():
    session = TestSession()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
