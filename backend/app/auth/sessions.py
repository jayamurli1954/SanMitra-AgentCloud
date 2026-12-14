"""Phase 3B.2D session management orchestration (IS-03; no auth routes mounted)."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import uuid

import anyio
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.orm import Session

from app.auth.audit import AuthAuditPersistenceError, _insert_auth_audit_event_on_session
from app.auth.provider import (
    AuthConfigurationError,
    AuthError,
    AuthProvider,
    AuthProviderUnavailableError,
    InvalidTokenError,
    VerifiedClaims,
    VerifiedUserState,
)
from app.auth.sync import AccountDisabledError, EmailNotVerifiedError

EXPECTED_APP_ROLE = "agentcloud_app"
MAX_SESSION_LIFETIME_SECONDS = 604_800
_REGISTER_SIG = "public.register_auth_session(text,text,text,timestamptz,integer)"
_RESOLVE_SIG = "public.resolve_active_session(text,text,text)"
_REVOKE_SIG = "public.revoke_auth_session(text,text,text,text,timestamptz)"
_REVOKE_ALL_SIG = "public.revoke_all_user_sessions(text,text,text,timestamptz,text)"
_DISABLED_STATUSES = frozenset({"suspended", "deleted"})


class SessionRevokedError(InvalidTokenError):
    """Raised when a session is revoked or precedes users.session_revoked_after."""


class SessionExpiredError(InvalidTokenError):
    """Raised when a session's immutable absolute lifetime has elapsed."""


class SessionConflictError(AuthError):
    """Raised on session ownership or original authentication timestamp conflicts."""


class SessionRetryableError(AuthError):
    """Raised on retryable serialization or deadlock failures (SQLSTATE 40001 / 40P01)."""


@dataclass(frozen=True)
class ActiveSessionRecord:
    """Authorized, active application session verified against PostgreSQL (IS-03)."""

    session_id: uuid.UUID
    user_id: uuid.UUID
    provider: str
    subject: str
    provider_session_id: str
    status: str
    authenticated_at: datetime
    expires_at: datetime


@dataclass(frozen=True)
class SessionRevocationResult:
    """Structured result for single-session logout (local commit precedes provider call)."""

    provider_session_id: str
    outcome: str
    local_revoked: bool
    provider_revoked: bool


@dataclass(frozen=True)
class LogoutAllResult:
    """Structured result for atomic logout-all (local cutoff + revocation precedes provider call)."""

    revoked_active_count: int
    local_revoked: bool
    provider_revoked: bool


def _require_canonical_session_created_at(
    claims: VerifiedClaims,
    *,
    clock_skew_seconds: int = 30,
) -> datetime:
    """
    Validate and return authoritative session-bound `session_created_at` (D-IMP03 / D-IMP05).
    Never falls back to JWT `iat`, account-level `last_sign_in_at`, or local registration time.
    """
    if not isinstance(claims, VerifiedClaims):
        raise InvalidTokenError("Verified token claims are required.")
    raw = claims.session_created_at
    if raw is None or not isinstance(raw, datetime):
        raise InvalidTokenError("Missing authoritative session_created_at claim.")
    if raw.tzinfo is None:
        raise InvalidTokenError("session_created_at must be timezone-aware.")
    auth_at = raw.astimezone(UTC)
    now = datetime.now(UTC)
    skew = timedelta(seconds=max(0, min(30, int(clock_skew_seconds))))
    if auth_at > now + skew:
        raise InvalidTokenError("session_created_at is in the future.")
    if claims.issued_at is not None and auth_at > claims.issued_at.astimezone(UTC) + skew:
        raise InvalidTokenError("session_created_at exceeds token issued_at.")
    return auth_at


def _verify_authoritative_user_state(
    claims: VerifiedClaims,
    user_state: VerifiedUserState,
) -> None:
    """Enforce exact (provider, subject) binding and authoritative email confirmation (D-IMP05)."""
    if not isinstance(user_state, VerifiedUserState):
        raise InvalidTokenError("Verified user state is required.")
    if claims.provider.strip() != user_state.provider.strip():
        raise InvalidTokenError("Authenticated provider mismatch.")
    if claims.subject.strip() != user_state.subject.strip():
        raise InvalidTokenError("Authenticated subject mismatch.")
    if not (user_state.email_confirmed and user_state.email_confirmed_at is not None):
        raise EmailNotVerifiedError("Email address is not verified.")


def _verify_session_runtime_role_on_session(session: Session) -> None:
    """
    Fail-closed verification on the caller's active Session/connection/transaction (FC-C01 / SD-R08):
    - current_user == session_user == 'agentcloud_app'
    - NOT superuser, NOT bypassrls
    - ZERO direct SELECT/INSERT/UPDATE/DELETE privileges on public.auth_sessions
    - EXECUTE privilege on all 4 session lifecycle functions
    """
    try:
        row = session.execute(
            text(
                """
                SELECT
                    current_user,
                    session_user,
                    r.rolsuper,
                    r.rolbypassrls,
                    pg_catalog.has_table_privilege(current_user, 'public.auth_sessions', 'SELECT'),
                    pg_catalog.has_table_privilege(current_user, 'public.auth_sessions', 'INSERT'),
                    pg_catalog.has_table_privilege(current_user, 'public.auth_sessions', 'UPDATE'),
                    pg_catalog.has_table_privilege(current_user, 'public.auth_sessions', 'DELETE'),
                    pg_catalog.has_function_privilege(current_user, :fn_reg, 'EXECUTE'),
                    pg_catalog.has_function_privilege(current_user, :fn_res, 'EXECUTE'),
                    pg_catalog.has_function_privilege(current_user, :fn_rev, 'EXECUTE'),
                    pg_catalog.has_function_privilege(current_user, :fn_all, 'EXECUTE')
                FROM pg_catalog.pg_roles AS r
                WHERE r.rolname = current_user
                """
            ).bindparams(
                fn_reg=_REGISTER_SIG,
                fn_res=_RESOLVE_SIG,
                fn_rev=_REVOKE_SIG,
                fn_all=_REVOKE_ALL_SIG,
            )
        ).one_or_none()
    except DBAPIError as exc:
        raise AuthConfigurationError("Unable to verify session runtime database role.") from exc

    if row is None:
        raise AuthConfigurationError("Unable to verify session runtime database role.")

    (
        current_role,
        session_role,
        is_super,
        bypass_rls,
        can_sel,
        can_ins,
        can_upd,
        can_del,
        can_reg,
        can_res,
        can_rev,
        can_all,
    ) = row

    if current_role != EXPECTED_APP_ROLE or session_role != EXPECTED_APP_ROLE:
        raise AuthConfigurationError(
            "Session engine must connect strictly as agentcloud_app."
        )
    if is_super or bypass_rls:
        raise AuthConfigurationError("Session runtime role must not be superuser or bypass RLS.")
    if any((can_sel, can_ins, can_upd, can_del)):
        raise AuthConfigurationError(
            "Session runtime role must not hold direct privileges on public.auth_sessions."
        )
    if not all((can_reg, can_res, can_rev, can_all)):
        raise AuthConfigurationError(
            "Session runtime role lacks EXECUTE privilege on required session functions."
        )


def verify_session_runtime_role(app_engine: Engine) -> None:
    """Preflight helper verifying `app_engine` holds least-privilege session function access."""
    with Session(app_engine) as session:
        try:
            _verify_session_runtime_role_on_session(session)
        finally:
            session.rollback()


def _translate_db_error(exc: DBAPIError) -> AuthError:
    """
    Map PostgreSQL SQLSTATE + controlled error identifiers to safe domain exceptions (DI-R05).
    Never leaks SQL statements, parameters, credentials, or raw tokens.
    """
    orig = getattr(exc, "orig", None)
    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    msg = str(orig or exc)

    if sqlstate == "42501":
        if "USER_NOT_ACTIVE" in msg:
            return AccountDisabledError("Account is not active.")
        if "SESSION_EXPIRED" in msg:
            return SessionExpiredError("Session has expired.")
        if "SESSION_NOT_ACTIVE" in msg or "SESSION_REVOKED_BY_CUTOFF" in msg:
            return SessionRevokedError("Session has been revoked.")
        return AuthConfigurationError("Insufficient session database privileges.")
    if sqlstate == "P0002":
        if "SESSION_NOT_FOUND" in msg:
            return SessionRevokedError("Session is not registered or active.")
        if "USER_NOT_FOUND" in msg:
            return InvalidTokenError("Authenticated account was not found.")
    if sqlstate == "23505" and "SESSION_OWNERSHIP_CONFLICT" in msg:
        return SessionConflictError("Session ownership conflict.")
    if sqlstate == "22023":
        if "SESSION_AUTH_TIME_MISMATCH" in msg:
            return SessionConflictError("Session authentication timestamp mismatch.")
        return InvalidTokenError("Invalid session evidence.")
    if sqlstate in ("40001", "40P01"):
        return SessionRetryableError("Concurrent session conflict; retry required.")
    if isinstance(exc, OperationalError) or (
        isinstance(sqlstate, str) and (sqlstate.startswith("08") or sqlstate in ("57P01", "57P02", "57P03"))
    ):
        return AuthProviderUnavailableError("Session store temporarily unavailable.")
    return AuthConfigurationError("Unexpected session storage error.")


def _register_session_sync(
    app_engine: Engine,
    *,
    claims: VerifiedClaims,
    authenticated_at: datetime,
    max_lifetime_seconds: int,
    emit_audit: bool = False,
) -> ActiveSessionRecord:
    if max_lifetime_seconds <= 0 or max_lifetime_seconds > MAX_SESSION_LIFETIME_SECONDS:
        raise AuthConfigurationError("max_lifetime_seconds must be between 1 and 604800.")

    with Session(app_engine) as session:
        try:
            _verify_session_runtime_role_on_session(session)
            row = session.execute(
                text(
                    """
                    SELECT session_id, user_id, session_status, authenticated_at, expires_at, outcome
                    FROM public.register_auth_session(
                        :p_auth_provider,
                        :p_provider_subject,
                        :p_provider_session_id,
                        :p_authenticated_at,
                        :p_max_lifetime_seconds
                    )
                    """
                ).bindparams(
                    p_auth_provider=claims.provider.strip(),
                    p_provider_subject=claims.subject.strip(),
                    p_provider_session_id=claims.session_id.strip(),
                    p_authenticated_at=authenticated_at,
                    p_max_lifetime_seconds=max_lifetime_seconds,
                )
            ).one()

            session_id, user_id, status_val, auth_at, expires_at, outcome = row
            if outcome in ("revoked", "revoked_by_cutoff") or status_val == "revoked":
                session.commit()
                raise SessionRevokedError("Session has been revoked.")
            if outcome in ("expired", "expired_at_registration") or status_val == "expired":
                session.commit()
                raise SessionExpiredError("Session has expired.")
            if session_id is None or outcome not in ("created", "existing_active") or status_val != "active":
                session.rollback()
                raise SessionRevokedError("Session is not active.")

            # FE-02: Atomic session registration + mandatory audit in the SAME transaction.
            # If audit insert fails, BOTH roll back — no unaudited active session is ever visible.
            if emit_audit:
                audit_event = (
                    "auth.session.created" if outcome == "created" else "auth.session.reused"
                )
                try:
                    _insert_auth_audit_event_on_session(
                        session,
                        event_type=audit_event,
                        outcome="success",
                        actor_type="user",
                        actor_user_id=user_id,
                        target_type="auth_session",
                        target_id=session_id,
                        metadata={
                            "provider": claims.provider.strip(),
                            "session_outcome": "active",
                        },
                    )
                except (DBAPIError, ValueError, AuthConfigurationError) as exc:
                    session.rollback()
                    raise AuthAuditPersistenceError(
                        "Authentication audit storage unavailable."
                    ) from exc

            session.commit()
        except (AuthConfigurationError, AuthAuditPersistenceError, SessionRevokedError, SessionExpiredError):
            if session.in_transaction():
                session.rollback()
            raise
        except DBAPIError as exc:
            session.rollback()
            raise _translate_db_error(exc) from exc

    return ActiveSessionRecord(
        session_id=session_id,
        user_id=user_id,
        provider=claims.provider.strip(),
        subject=claims.subject.strip(),
        provider_session_id=claims.session_id.strip(),
        status=status_val,
        authenticated_at=auth_at,
        expires_at=expires_at,
    )


def _resolve_session_sync(
    app_engine: Engine,
    *,
    claims: VerifiedClaims,
    expected_authenticated_at: datetime,
) -> ActiveSessionRecord:
    with Session(app_engine) as session:
        try:
            _verify_session_runtime_role_on_session(session)
            row = session.execute(
                text(
                    """
                    SELECT session_id, user_id, user_status, email_verified,
                           session_status, authenticated_at, expires_at, session_revoked_after
                    FROM public.resolve_active_session(
                        :p_auth_provider,
                        :p_provider_subject,
                        :p_provider_session_id
                    )
                    """
                ).bindparams(
                    p_auth_provider=claims.provider.strip(),
                    p_provider_subject=claims.subject.strip(),
                    p_provider_session_id=claims.session_id.strip(),
                )
            ).one_or_none()
            session.commit()
        except AuthConfigurationError:
            session.rollback()
            raise
        except DBAPIError as exc:
            session.rollback()
            raise _translate_db_error(exc) from exc

    if row is None:
        raise SessionRevokedError("Session is not registered or active.")

    (
        session_id,
        user_id,
        user_status,
        email_verified,
        session_status,
        auth_at,
        expires_at,
        revoked_after,
    ) = row

    if session_status == "revoked":
        raise SessionRevokedError("Session has been revoked.")
    if session_status == "expired" or expires_at <= datetime.now(UTC):
        raise SessionExpiredError("Session has expired.")
    if session_status != "active":
        raise SessionRevokedError("Session is not in an active state.")
    if auth_at.astimezone(UTC) != expected_authenticated_at:
        raise SessionConflictError("Session authentication timestamp mismatch.")
    if revoked_after is not None and auth_at <= revoked_after:
        raise SessionRevokedError("Session precedes logout-all revocation cutoff.")
    if user_status in _DISABLED_STATUSES:
        raise AccountDisabledError("Account is not active.")
    if user_status != "active" or not email_verified:
        raise EmailNotVerifiedError("Email address is not verified.")

    return ActiveSessionRecord(
        session_id=session_id,
        user_id=user_id,
        provider=claims.provider.strip(),
        subject=claims.subject.strip(),
        provider_session_id=claims.session_id.strip(),
        status=session_status,
        authenticated_at=auth_at,
        expires_at=expires_at,
    )


def _revoke_session_sync(
    app_engine: Engine,
    *,
    claims: VerifiedClaims,
    reason: str,
    authenticated_at: datetime | None,
) -> str:
    with Session(app_engine) as session:
        try:
            _verify_session_runtime_role_on_session(session)
            outcome = session.execute(
                text(
                    """
                    SELECT public.revoke_auth_session(
                        :p_auth_provider,
                        :p_provider_subject,
                        :p_provider_session_id,
                        :p_reason,
                        :p_authenticated_at
                    )
                    """
                ).bindparams(
                    p_auth_provider=claims.provider.strip(),
                    p_provider_subject=claims.subject.strip(),
                    p_provider_session_id=claims.session_id.strip(),
                    p_reason=reason,
                    p_authenticated_at=authenticated_at,
                )
            ).scalar_one()
            session.commit()
            return str(outcome)
        except AuthConfigurationError:
            session.rollback()
            raise
        except DBAPIError as exc:
            session.rollback()
            raise _translate_db_error(exc) from exc


def _revoke_all_sessions_sync(
    app_engine: Engine,
    *,
    claims: VerifiedClaims,
    authenticated_at: datetime,
    reason: str,
) -> int:
    with Session(app_engine) as session:
        try:
            _verify_session_runtime_role_on_session(session)
            count = session.execute(
                text(
                    """
                    SELECT public.revoke_all_user_sessions(
                        :p_auth_provider,
                        :p_provider_subject,
                        :p_provider_session_id,
                        :p_authenticated_at,
                        :p_reason
                    )
                    """
                ).bindparams(
                    p_auth_provider=claims.provider.strip(),
                    p_provider_subject=claims.subject.strip(),
                    p_provider_session_id=claims.session_id.strip(),
                    p_authenticated_at=authenticated_at,
                    p_reason=reason,
                )
            ).scalar_one()
            session.commit()
            return int(count)
        except AuthConfigurationError:
            session.rollback()
            raise
        except DBAPIError as exc:
            session.rollback()
            raise _translate_db_error(exc) from exc


async def register_session_from_access_token(
    access_token: str,
    *,
    provider: AuthProvider,
    app_engine: Engine,
    max_lifetime_seconds: int = MAX_SESSION_LIFETIME_SECONDS,
    clock_skew_seconds: int = 30,
    emit_audit: bool = False,
) -> ActiveSessionRecord:
    """
    Verify JWT + authoritative provider user state, validate session_created_at,
    and register (or idempotently resolve) an active application session (IS-03 / D-IMP05).

    When `emit_audit=True`, mandatory `auth.session.created` / `auth.session.reused`
    is inserted inside the EXACT SAME SQLAlchemy transaction (FE-02).

    Contract (DI-R03): Requires a previously synchronized local `public.users` row created
    via Phase 3B.2C (`sync_identity_from_access_token`). Does NOT implicitly create users.
    """
    claims = await provider.verify_access_token(access_token)
    auth_at = _require_canonical_session_created_at(claims, clock_skew_seconds=clock_skew_seconds)
    user_state = await provider.fetch_verified_user_state(access_token)
    _verify_authoritative_user_state(claims, user_state)

    return await anyio.to_thread.run_sync(
        lambda: _register_session_sync(
            app_engine,
            claims=claims,
            authenticated_at=auth_at,
            max_lifetime_seconds=max_lifetime_seconds,
            emit_audit=emit_audit,
        )
    )


async def resolve_session_from_access_token(
    access_token: str,
    *,
    provider: AuthProvider,
    app_engine: Engine,
    clock_skew_seconds: int = 30,
) -> ActiveSessionRecord:
    """
    Verify JWT, validate authoritative `session_created_at` (DI-R01), and resolve
    an active, non-revoked, non-expired session under lock (IS-03 / D-IMP02).
    """
    claims = await provider.verify_access_token(access_token)
    expected_auth_at = _require_canonical_session_created_at(
        claims, clock_skew_seconds=clock_skew_seconds
    )
    return await anyio.to_thread.run_sync(
        lambda: _resolve_session_sync(
            app_engine,
            claims=claims,
            expected_authenticated_at=expected_auth_at,
        )
    )


async def logout_session_from_access_token(
    access_token: str,
    *,
    provider: AuthProvider,
    app_engine: Engine,
    reason: str = "user_logout",
    clock_skew_seconds: int = 30,
) -> SessionRevocationResult:
    """
    Validate authoritative `session_created_at` (DI-R02), commit immediate local revocation
    (including pre-registration tombstone per D-IMP01), then perform best-effort bounded
    provider logout. Provider failure never restores local access.
    """
    claims = await provider.verify_access_token(access_token)
    auth_at = _require_canonical_session_created_at(claims, clock_skew_seconds=clock_skew_seconds)

    outcome = await anyio.to_thread.run_sync(
        lambda: _revoke_session_sync(
            app_engine,
            claims=claims,
            reason=reason,
            authenticated_at=auth_at,
        )
    )
    local_revoked = outcome in ("revoked", "already_revoked", "already_expired")

    try:
        provider_revoked = bool(await provider.revoke_provider_session(access_token, scope="local"))
    except (AuthProviderUnavailableError, InvalidTokenError, AuthError):
        provider_revoked = False

    return SessionRevocationResult(
        provider_session_id=claims.session_id.strip(),
        outcome=outcome,
        local_revoked=local_revoked,
        provider_revoked=provider_revoked,
    )


async def logout_all_sessions_from_access_token(
    access_token: str,
    *,
    provider: AuthProvider,
    app_engine: Engine,
    reason: str = "user_logout_all",
    clock_skew_seconds: int = 30,
) -> LogoutAllResult:
    """
    Validate authoritative `session_created_at`, atomically verify active initiating session
    and advance users.session_revoked_after inside a single serialized DB transaction (E-02),
    then perform bounded best-effort global provider logout.
    """
    claims = await provider.verify_access_token(access_token)
    auth_at = _require_canonical_session_created_at(claims, clock_skew_seconds=clock_skew_seconds)

    revoked_count = await anyio.to_thread.run_sync(
        lambda: _revoke_all_sessions_sync(
            app_engine,
            claims=claims,
            authenticated_at=auth_at,
            reason=reason,
        )
    )

    try:
        provider_revoked = bool(
            await provider.revoke_provider_session(access_token, scope="global")
        )
    except (AuthProviderUnavailableError, InvalidTokenError, AuthError):
        provider_revoked = False

    return LogoutAllResult(
        revoked_active_count=revoked_count,
        local_revoked=True,
        provider_revoked=provider_revoked,
    )
