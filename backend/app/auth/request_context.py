"""Phase 3B.2E request-scoped database security and verified identity context (EI-R04/R05/R06)."""

from collections.abc import Generator
from dataclasses import dataclass
from threading import Lock

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.auth.audit import emit_auth_audit_event
from app.auth.dependencies import get_auth_provider, get_bearer_token
from app.auth.provider import AuthConfigurationError, AuthError, AuthProvider
from app.auth.sessions import (
    ActiveSessionRecord,
    _verify_session_runtime_role_on_session,
    resolve_session_from_access_token,
)
from app.auth.sync import auth_error_to_http_exception
from app.db.context import set_transaction_tenant_context

# FI-P01-R02: Per-engine compatibility cache to avoid ~8 catalog queries per request.
_COMPAT_CACHE: dict[Engine, bool] = {}
_COMPAT_CACHE_LOCK = Lock()


@dataclass(frozen=True)
class AuthenticatedContext:
    """Verified server-side identity + active local session (never from client payloads)."""

    session: ActiveSessionRecord


def verify_auth_database_compatibility(app_engine: Engine) -> None:
    """
    Fail-closed compatibility gate verifying all required migration 0003-0006 security
    contracts are installed, executable by `agentcloud_app`, and that the legacy unguarded
    3-arg logout-all overload is absent (EI-R06 / F-A05).
    """
    required_funcs = (
        "public.register_auth_session(text,text,text,timestamptz,integer)",
        "public.resolve_active_session(text,text,text)",
        "public.revoke_auth_session(text,text,text,text,timestamptz)",
        "public.revoke_all_user_sessions(text,text,text,timestamptz,text)",
        "public.record_auth_audit_event(uuid,text,text,text,uuid,text,jsonb)",
    )
    with Session(app_engine) as session:
        try:
            _verify_session_runtime_role_on_session(session)
            missing_exec: list[str] = []
            for sig in required_funcs:
                has_exec = session.execute(
                    text(
                        "SELECT pg_catalog.has_function_privilege(current_user, :sig, 'EXECUTE')"
                    ).bindparams(sig=sig)
                ).scalar_one()
                if not has_exec:
                    missing_exec.append(sig)
            has_legacy_logout_all = session.execute(
                text(
                    """
                    SELECT EXISTS (
                        SELECT 1
                        FROM pg_catalog.pg_proc AS p
                        JOIN pg_catalog.pg_namespace AS n ON n.oid = p.pronamespace
                        WHERE n.nspname = 'public'
                          AND p.proname = 'revoke_all_user_sessions'
                          AND p.pronargs = 3
                    )
                    """
                )
            ).scalar_one()
            has_0006_contract = session.execute(
                text(
                    """
                    SELECT EXISTS (
                        SELECT 1
                        FROM pg_catalog.pg_proc AS p
                        JOIN pg_catalog.pg_namespace AS n ON n.oid = p.pronamespace
                        WHERE n.nspname = 'public'
                          AND p.proname = 'record_auth_audit_event'
                          AND p.pronargs = 7
                          AND p.prosrc LIKE '%MISSING_REQUIRED_AUTH_AUDIT_METADATA%'
                    )
                    """
                )
            ).scalar_one()
            session.rollback()
        except (DBAPIError, AuthConfigurationError) as exc:
            session.rollback()
            raise AuthConfigurationError("Authentication database compatibility check failed.") from exc

    if missing_exec:
        raise AuthConfigurationError(f"Missing required executable security functions: {missing_exec}")
    if has_legacy_logout_all:
        raise AuthConfigurationError("Legacy unguarded 3-arg revoke_all_user_sessions() detected.")
    if not has_0006_contract:
        raise AuthConfigurationError("record_auth_audit_event() is missing migration 20261214_0006 contract.")


def get_app_engine(request: Request) -> Engine:
    engine: Engine | None = getattr(request.app.state, "app_db_engine", None)
    if engine is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database service unavailable.",
        )
    return engine


def get_auth_sync_engine(request: Request) -> Engine:
    engine: Engine | None = getattr(request.app.state, "auth_sync_db_engine", None)
    if engine is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Identity sync service unavailable.",
        )
    return engine


def require_auth_db_compatible(
    app_engine: Engine = Depends(get_app_engine),
) -> Engine:
    """Fail-closed per-router compatibility gate blocking auth routes on incompatible DBs (EI-R06)."""
    # FI-P01-R02: Check cache first to avoid redundant catalog queries.
    with _COMPAT_CACHE_LOCK:
        is_compatible = _COMPAT_CACHE.get(app_engine)
    if is_compatible is None:
        try:
            verify_auth_database_compatibility(app_engine)
            with _COMPAT_CACHE_LOCK:
                _COMPAT_CACHE[app_engine] = True
        except AuthConfigurationError as exc:
            with _COMPAT_CACHE_LOCK:
                _COMPAT_CACHE[app_engine] = False
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication service unavailable.",
            ) from exc
    elif not is_compatible:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service unavailable.",
        )
    return app_engine


async def get_active_session_context(
    token: str = Depends(get_bearer_token),
    provider: AuthProvider = Depends(get_auth_provider),
    app_engine: Engine = Depends(require_auth_db_compatible),
) -> AuthenticatedContext:
    """
    Verify JWT, validate session_created_at, and resolve an active, non-revoked,
    non-expired local session before any protected operation executes.
    """
    try:
        active = await resolve_session_from_access_token(
            token, provider=provider, app_engine=app_engine
        )
    except AuthError as exc:
        http_exc = auth_error_to_http_exception(exc)
        await emit_auth_audit_event(
            app_engine,
            event_type="auth.session.denied",
            outcome="denied",
            actor_type="system",
            target_type="auth_session",
            metadata={"reason_code": type(exc).__name__, "http_status": http_exc.status_code},
        )
        raise http_exc from exc
    return AuthenticatedContext(session=active)


def get_authenticated_db_session(
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    app_engine: Engine = Depends(get_app_engine),
) -> Generator[Session, None, None]:
    """
    Provide a request-scoped SQLAlchemy Session bound strictly to verified
    transaction-local identity (`SET LOCAL app.current_user_id`), verifying the
    restricted `agentcloud_app` runtime role on the EXACT SAME connection before
    setting context or executing protected queries (EI-R04).
    """
    db_session = Session(app_engine)
    try:
        _verify_session_runtime_role_on_session(db_session)
        set_transaction_tenant_context(db_session, user_id=ctx.session.user_id)
        yield db_session
        db_session.commit()
    except Exception:
        db_session.rollback()
        raise
    finally:
        db_session.close()
