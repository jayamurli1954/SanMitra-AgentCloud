import json
import logging
import os
from pathlib import Path
import subprocess
import sys

import pytest
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db.session import create_database_engine, validate_database_url
from app.main import SafeErrorMiddleware, create_app


def test_health_reports_liveness_only() -> None:
    response = TestClient(create_app()).get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_settings_are_read_from_environment(monkeypatch) -> None:
    monkeypatch.setenv("AGENTCLOUD_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    settings = get_settings()
    assert settings.environment == "test"
    assert settings.database_url == "sqlite://"


def test_settings_default_to_safe_environment(monkeypatch) -> None:
    monkeypatch.delenv("AGENTCLOUD_ENV", raising=False)
    assert get_settings().environment == "production"


def test_engine_factory_does_not_connect_until_used() -> None:
    engine = create_database_engine("sqlite://", environment="development")
    try:
        assert engine.url.database is None
    finally:
        engine.dispose()


def test_engine_factory_restricts_sqlite_to_local_environments() -> None:
    with pytest.raises(ValueError, match="development or test"):
        create_database_engine("sqlite:///agentcloud.db", environment="production")


def test_engine_factory_rejects_blank_url() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        create_database_engine("   ", environment="development")


def test_validate_database_url_normalizes_whitespace_and_rejects_case_variants() -> None:
    assert validate_database_url("  sqlite://  ", environment="development") == "sqlite://"
    with pytest.raises(ValueError, match="development or test"):
        validate_database_url("  SQLITE:///agentcloud.db  ", environment="production")


@pytest.mark.parametrize(
    ("database_url", "expected_error"),
    [
        ("   ", "non-empty URL"),
        ("  SQLITE:///agentcloud.db  ", "development or test"),
    ],
)
def test_alembic_enforces_database_url_safeguards(database_url: str, expected_error: str) -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["DATABASE_URL"] = database_url
    env["AGENTCLOUD_ENV"] = "production"
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "current"],
        cwd=backend_dir,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert expected_error in result.stderr


def test_unexpected_error_returns_generic_response_and_safe_structured_log(caplog) -> None:
    application = FastAPI()
    application.add_middleware(SafeErrorMiddleware)

    @application.get("/api/items/{item_id}")
    async def fail_request(item_id: str) -> None:
        raise RuntimeError("sensitive financial payload and credential")

    with caplog.at_level(logging.ERROR, logger="agentcloud"):
        response = TestClient(application).get("/api/items/customer-secret-id")

    assert response.status_code == 500
    assert response.json() == {"detail": "An unexpected error occurred."}
    assert "sensitive financial payload" not in caplog.text
    assert "customer-secret-id" not in caplog.text
    assert "Traceback" not in caplog.text
    event = json.loads(caplog.records[0].message.removeprefix("unhandled_request "))
    assert event == {
        "route_template": "/api/items/{item_id}",
        "error_category": "RuntimeError",
    }

def test_partial_response_failure_is_not_marked_complete(caplog) -> None:
    application = FastAPI()
    application.add_middleware(SafeErrorMiddleware)

    @application.get("/api/reports/{report_id}")
    async def partial_report(report_id: str) -> StreamingResponse:
        async def chunks():
            yield b'{"status":"partial"'
            raise RuntimeError("sensitive financial report payload")

        return StreamingResponse(chunks(), media_type="application/json")

    with caplog.at_level(logging.ERROR, logger="agentcloud"):
        with pytest.raises(RuntimeError, match="Response failed after start"):
            TestClient(application).get("/api/reports/customer-secret-id")

    assert "sensitive financial report payload" not in caplog.text
    assert "customer-secret-id" not in caplog.text
    event = json.loads(caplog.records[0].message.removeprefix("unhandled_request "))
    assert event == {
        "route_template": "/api/reports/{report_id}",
        "error_category": "RuntimeError",
    }


def test_security_headers_middleware_defaults() -> None:
    from app.main import SecurityHeadersMiddleware

    application = FastAPI()
    application.add_middleware(SafeErrorMiddleware)
    application.add_middleware(SecurityHeadersMiddleware)

    @application.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/api/v1/secret")
    async def secret() -> dict[str, str]:
        return {"ok": "yes"}

    @application.get("/api/v1/boom")
    async def boom() -> None:
        raise RuntimeError("boom")

    client = TestClient(application)
    r_health = client.get("/api/health")
    assert r_health.headers["x-content-type-options"] == "nosniff"
    assert r_health.headers["x-frame-options"] == "DENY"
    assert r_health.headers["referrer-policy"] == "no-referrer"
    assert "cache-control" not in r_health.headers

    r_secret = client.get("/api/v1/secret")
    assert r_secret.headers["x-content-type-options"] == "nosniff"
    assert r_secret.headers["cache-control"] == "private, no-store"
    assert r_secret.headers["pragma"] == "no-cache"

    r_boom = client.get("/api/v1/boom")
    assert r_boom.status_code == 500
    assert r_boom.headers["x-content-type-options"] == "nosniff"
    assert r_boom.headers["cache-control"] == "private, no-store"
