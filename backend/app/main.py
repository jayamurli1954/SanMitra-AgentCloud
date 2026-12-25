import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.api.health import router as health_router
from app.api.v1.agents import router as agents_router
from app.api.v1.auth import router as auth_router
from app.api.v1.cfo import router as cfo_router
from app.api.v1.cfo_actions import router as cfo_actions_router
from app.api.v1.cfo_capex import router as cfo_capex_router
from app.api.v1.cfo_compliance import router as cfo_compliance_router
from app.api.v1.cfo_cost_strategy import router as cfo_cost_strategy_router
from app.api.v1.cfo_diagnostics import router as cfo_diagnostics_router
from app.api.v1.cfo_planning import router as cfo_planning_router
from app.api.v1.cfo_risk_growth import router as cfo_risk_growth_router
from app.api.v1.cfo_transform import router as cfo_transform_router
from app.api.v1.financial_ingestion import router as financial_ingestion_router
from app.api.v1.onboarding import router as onboarding_router
from app.api.v1.workspaces import router as workspaces_router
from app.auth.dependencies import build_auth_provider
from app.auth.sync import create_auth_sync_engine
from app.core.config import get_settings, validate_auth_settings
from app.db.session import create_database_engine

logger = logging.getLogger("agentcloud")


class SafeErrorMiddleware:
    """Return a generic 500 and log only a route template and exception class."""

    def __init__(self, app: Callable[..., Awaitable[None]]) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Callable[..., Awaitable[Any]], send: Callable[..., Awaitable[None]]) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False
        response_completed = False

        async def track_response(message: dict[str, Any]) -> None:
            nonlocal response_started, response_completed
            if message["type"] == "http.response.start":
                response_started = True
            elif message["type"] == "http.response.body" and not message.get("more_body", False):
                response_completed = True
            await send(message)

        try:
            await self.app(scope, receive, track_response)
        except Exception as exc:
            route = scope.get("route")
            route_template = getattr(route, "path", "unmatched")
            # A JSON log event avoids logging request values or exception text/tracebacks.
            logger.error(
                "unhandled_request %s",
                json.dumps(
                    {"route_template": route_template, "error_category": type(exc).__name__},
                    separators=(",", ":"),
                ),
            )
            if not response_started:
                response = JSONResponse(
                    status_code=500,
                    content={"detail": "An unexpected error occurred."},
                )
                await response(scope, receive, send)
            elif not response_completed:
                # Let the server terminate the failed stream; never synthesize a successful end-of-body.
                raise RuntimeError("Response failed after start.") from None


class SecurityHeadersMiddleware:
    """Attach baseline security headers and default no-store caching on /api/v1/* responses."""

    def __init__(self, app: Callable[..., Awaitable[None]]) -> None:
        self.app = app

    async def __call__(
        self,
        scope: dict[str, Any],
        receive: Callable[..., Awaitable[Any]],
        send: Callable[..., Awaitable[None]],
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = str(scope.get("path") or "")
        is_sensitive_api = path.startswith("/api/v1/")

        async def send_with_headers(message: dict[str, Any]) -> None:
            if message["type"] == "http.response.start":
                raw_headers = list(message.get("headers") or [])
                existing = {k.decode("latin-1").lower() for k, _ in raw_headers}
                defaults: list[tuple[bytes, bytes]] = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"no-referrer"),
                ]
                if is_sensitive_api:
                    defaults.append((b"cache-control", b"private, no-store"))
                    defaults.append((b"pragma", b"no-cache"))
                for name, value in defaults:
                    if name.decode("latin-1") not in existing:
                        raw_headers.append((name, value))
                message = {**message, "headers": raw_headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)


def create_app() -> FastAPI:
    settings = get_settings()
    validate_auth_settings(settings)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.auth_provider_settings = settings
        if settings.auth_provider == "local_test" or settings.auth_issuer:
            application.state.auth_provider = build_auth_provider(settings)
        else:
            application.state.auth_provider = None
        application.state.app_db_engine = (
            create_database_engine(settings.database_url, environment=settings.environment)
            if settings.database_url
            else None
        )
        application.state.auth_sync_db_engine = (
            create_auth_sync_engine(settings.auth_sync_database_url, environment=settings.environment)
            if settings.auth_sync_database_url
            else None
        )
        try:
            yield
        finally:
            provider = getattr(application.state, "auth_provider", None)
            if provider is not None:
                await provider.aclose()
                application.state.auth_provider = None
            for attr in ("app_db_engine", "auth_sync_db_engine"):
                eng = getattr(application.state, attr, None)
                if eng is not None:
                    eng.dispose()
                    setattr(application.state, attr, None)

    application = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
    application.add_middleware(SafeErrorMiddleware)
    application.add_middleware(SecurityHeadersMiddleware)
    application.include_router(health_router, prefix="/api")
    application.include_router(agents_router, prefix="/api")
    application.include_router(auth_router, prefix="/api")
    application.include_router(cfo_router, prefix="/api")
    application.include_router(cfo_actions_router, prefix="/api")
    application.include_router(cfo_capex_router, prefix="/api")
    application.include_router(cfo_compliance_router, prefix="/api")
    application.include_router(cfo_cost_strategy_router, prefix="/api")
    application.include_router(cfo_diagnostics_router, prefix="/api")
    application.include_router(cfo_planning_router, prefix="/api")
    application.include_router(cfo_risk_growth_router, prefix="/api")
    application.include_router(cfo_transform_router, prefix="/api")
    application.include_router(financial_ingestion_router, prefix="/api")
    application.include_router(onboarding_router, prefix="/api")
    application.include_router(workspaces_router, prefix="/api")
    return application


app = create_app()
