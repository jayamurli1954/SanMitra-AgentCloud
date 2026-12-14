"""Phase 3B.2E authentication API router (/api/v1/auth/*)."""

from datetime import datetime
import uuid

import anyio
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.auth.audit import emit_auth_audit_event
from app.auth.dependencies import get_auth_provider, get_bearer_token
from app.auth.provider import AuthError, AuthProvider, AuthProviderUnavailableError
from app.auth.request_context import (
    AuthenticatedContext,
    get_active_session_context,
    get_app_engine,
    get_auth_sync_engine,
    get_authenticated_db_session,
)
from app.auth.sessions import (
    SessionConflictError,
    SessionRetryableError,
    logout_all_sessions_from_access_token,
    logout_session_from_access_token,
    register_session_from_access_token,
)
from app.auth.sync import (
    AccountDisabledError,
    IdentityConflictError,
    auth_error_to_http_exception,
    sync_identity_from_access_token,
)
from app.core.config import Settings, get_settings
from app.db.models import User

router = APIRouter(prefix="/v1/auth", tags=["authentication"])


class UserProfileResponse(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str | None
    status: str
    email_verified: bool


class SessionResponse(BaseModel):
    session_id: uuid.UUID
    provider_session_id: str
    status: str
    authenticated_at: datetime
    expires_at: datetime


class AuthSessionEstablishmentResponse(BaseModel):
    user: UserProfileResponse
    session: SessionResponse


class LogoutResponse(BaseModel):
    outcome: str
    local_revoked: bool
    provider_revoked: bool


class LogoutAllResponse(BaseModel):
    revoked_active_count: int
    local_revoked: bool
    provider_revoked: bool


def _map_auth_http_error(exc: AuthError) -> HTTPException:
    if isinstance(exc, SessionConflictError):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Session conflict.",
        )
    if isinstance(exc, SessionRetryableError):
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Concurrent session conflict; please retry.",
        )
    return auth_error_to_http_exception(exc)


@router.post("/session", response_model=AuthSessionEstablishmentResponse)
async def create_or_refresh_session(
    token: str = Depends(get_bearer_token),
    provider: AuthProvider = Depends(get_auth_provider),
    app_engine: Engine = Depends(get_app_engine),
    auth_sync_engine: Engine = Depends(get_auth_sync_engine),
    settings: Settings = Depends(get_settings),
) -> AuthSessionEstablishmentResponse:
    """Verify provider JWT, sync local identity via agentcloud_auth_sync, and register local session."""
    try:
        identity = await sync_identity_from_access_token(
            token,
            provider=provider,
            auth_sync_engine=auth_sync_engine,
            app_engine=app_engine,
        )
    except AuthError as exc:
        http_exc = _map_auth_http_error(exc)
        event_name = (
            "auth.identity.conflict"
            if isinstance(exc, IdentityConflictError)
            else "auth.identity.disabled"
            if isinstance(exc, AccountDisabledError)
            else "auth.provider.failure"
            if isinstance(exc, AuthProviderUnavailableError)
            else "auth.session.denied"
        )
        await emit_auth_audit_event(
            app_engine,
            event_type=event_name,
            outcome="failure" if isinstance(exc, AuthProviderUnavailableError) else "denied",
            actor_type="system",
            target_type="user",
            metadata={"error_category": type(exc).__name__, "http_status": http_exc.status_code},
        )
        raise http_exc from exc

    await emit_auth_audit_event(
        app_engine,
        event_type="auth.identity.synced",
        outcome="success",
        actor_type="user",
        actor_user_id=identity.user_id,
        target_type="user",
        target_id=identity.user_id,
        metadata={"provider": identity.provider},
    )

    try:
        active = await register_session_from_access_token(
            token,
            provider=provider,
            app_engine=app_engine,
            max_lifetime_seconds=settings.auth_session_max_lifetime_seconds,
            clock_skew_seconds=settings.auth_clock_skew_seconds,
        )
    except AuthError as exc:
        http_exc = _map_auth_http_error(exc)
        await emit_auth_audit_event(
            app_engine,
            event_type="auth.session.denied",
            outcome="denied",
            actor_type="user",
            actor_user_id=identity.user_id,
            target_type="auth_session",
            metadata={"reason_code": type(exc).__name__, "http_status": http_exc.status_code},
        )
        raise http_exc from exc

    await emit_auth_audit_event(
        app_engine,
        event_type="auth.session.created",
        outcome="success",
        actor_type="user",
        actor_user_id=identity.user_id,
        target_type="auth_session",
        target_id=active.session_id,
        metadata={"provider": active.provider, "session_outcome": active.status},
    )

    return AuthSessionEstablishmentResponse(
        user=UserProfileResponse(
            id=identity.user_id,
            email=identity.email,
            full_name=identity.full_name,
            status=identity.status,
            email_verified=identity.email_verified,
        ),
        session=SessionResponse(
            session_id=active.session_id,
            provider_session_id=active.provider_session_id,
            status=active.status,
            authenticated_at=active.authenticated_at,
            expires_at=active.expires_at,
        ),
    )


@router.get("/me", response_model=UserProfileResponse)
async def get_current_user_profile(
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    db: Session = Depends(get_authenticated_db_session),
) -> UserProfileResponse:
    """Return verified public.users profile under transaction-local FORCE RLS."""
    def _load() -> UserProfileResponse:
        row = db.execute(select(User).where(User.id == ctx.session.user_id)).scalar_one_or_none()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authenticated account was not found.",
            )
        return UserProfileResponse(
            id=row.id,
            email=row.email,
            full_name=row.full_name,
            status=row.status,
            email_verified=bool(row.email_verified),
        )

    return await anyio.to_thread.run_sync(_load)


@router.post("/logout", response_model=LogoutResponse)
async def logout_current_session(
    token: str = Depends(get_bearer_token),
    provider: AuthProvider = Depends(get_auth_provider),
    app_engine: Engine = Depends(get_app_engine),
    settings: Settings = Depends(get_settings),
) -> LogoutResponse:
    """Immediately revoke current session locally (incl. D-IMP01 tombstone), then best-effort provider logout."""
    try:
        res = await logout_session_from_access_token(
            token,
            provider=provider,
            app_engine=app_engine,
            clock_skew_seconds=settings.auth_clock_skew_seconds,
        )
    except AuthError as exc:
        http_exc = _map_auth_http_error(exc)
        await emit_auth_audit_event(
            app_engine,
            event_type="auth.session.denied",
            outcome="denied",
            actor_type="system",
            target_type="auth_session",
            metadata={"reason_code": type(exc).__name__, "http_status": http_exc.status_code},
        )
        raise http_exc from exc

    await emit_auth_audit_event(
        app_engine,
        event_type="auth.logout.succeeded",
        outcome="success",
        actor_type="system",
        target_type="auth_session",
        metadata={"session_outcome": res.outcome, "provider_revoked": res.provider_revoked},
    )
    return LogoutResponse(
        outcome=res.outcome,
        local_revoked=res.local_revoked,
        provider_revoked=res.provider_revoked,
    )


@router.post("/logout-all", response_model=LogoutAllResponse)
async def logout_all_user_sessions(
    token: str = Depends(get_bearer_token),
    provider: AuthProvider = Depends(get_auth_provider),
    app_engine: Engine = Depends(get_app_engine),
    settings: Settings = Depends(get_settings),
) -> LogoutAllResponse:
    """Atomically verify active initiating session and revoke all user sessions (E-02)."""
    try:
        res = await logout_all_sessions_from_access_token(
            token,
            provider=provider,
            app_engine=app_engine,
            clock_skew_seconds=settings.auth_clock_skew_seconds,
        )
    except AuthError as exc:
        http_exc = _map_auth_http_error(exc)
        await emit_auth_audit_event(
            app_engine,
            event_type="auth.session.denied",
            outcome="denied",
            actor_type="system",
            target_type="auth_session",
            metadata={"reason_code": type(exc).__name__, "http_status": http_exc.status_code},
        )
        raise http_exc from exc

    await emit_auth_audit_event(
        app_engine,
        event_type="auth.logout_all.succeeded",
        outcome="success",
        actor_type="system",
        target_type="auth_session",
        metadata={"revoked_count": res.revoked_active_count, "provider_revoked": res.provider_revoked},
    )
    return LogoutAllResponse(
        revoked_active_count=res.revoked_active_count,
        local_revoked=res.local_revoked,
        provider_revoked=res.provider_revoked,
    )
