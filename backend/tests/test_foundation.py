from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db.session import create_database_engine
from app.main import app


def test_health_reports_liveness_only() -> None:
    response = TestClient(app).get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_settings_are_read_from_environment(monkeypatch) -> None:
    monkeypatch.setenv("AGENTCLOUD_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    settings = get_settings()
    assert settings.environment == "test"
    assert settings.database_url == "sqlite://"


def test_engine_factory_does_not_connect_until_used() -> None:
    engine = create_database_engine("sqlite://")
    try:
        assert engine.url.database is None
    finally:
        engine.dispose()
