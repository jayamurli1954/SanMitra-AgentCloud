"""Phase 3B.2E request-scoped database security and verified identity context."""

from collections.abc import Generator
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.auth.audit import emit_auth_audit_event
from app.auth.dependencies import get_auth_provider, get_bearer_token
from app.auth.provider import AuthError, AuthProvider
from app.auth.sessions import ActiveSessionRecord, resolve_session_from_access_token
from app.auth.sync import auth_error_to_http_exception
from app.db.context import set_transaction_tenant_context


@dataclass(frozen=True)
class AuthenticatedContext:
    """Verified server-side identity + active local session (never from client payloads)."""

    session: ActiveSessionRecord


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


async def get_active_session_context(
    token: str = Depends(get_bearer_token),
    provider: AuthProvider = Depends(get_auth_provider),
    app_engine: Engine = Depends(get_app_engine),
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
    transaction-local identity (`SET LOCAL app.current_user_id`), guaranteeing
    rollback on error and clean connection release to the pool.
    """
    db_session = Session(app_engine)
    try:
        set_transaction_tenant_context(db_session, user_id=ctx.session.user_id)
        yield db_session
        db_session.commit()
    except Exception:
        db_session.rollback()
        raise
    finally:
        db_session.close()
