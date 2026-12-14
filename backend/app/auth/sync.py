"""Phase 3B.2C identity lifecycle synchronisation (no auth routes mounted)."""

from dataclasses import dataclass
from datetime import datetime
import uuid

import anyio
from fastapi import HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.auth.provider import (
    AuthConfigurationError,
    AuthError,
    AuthProvider,
    AuthProviderUnavailableError,
    InvalidTokenError,
    VerifiedClaims,
    VerifiedUserState,
)
from app.db.context import set_transaction_tenant_context
from app.db.models import User
from app.db.session import create_database_engine

EMAIL_UNIQUE_CONSTRAINT = "uq_users_email_lower"
EXPECTED_AUTH_SYNC_ROLE = "agentcloud_auth_sync"
_DISABLED_STATUSES = frozenset({"suspended", "deleted"})
_UPSERT_SIGNATURE = "public.upsert_identity_user(text,text,text,text,boolean)"


class IdentityConflictError(AuthError):
    """Raised when a distinct (auth_provider, provider_subject) collides on email (ADR-015)."""


class AccountDisabledError(AuthError):
    """Raised when an account status is 'suspended' or 'deleted' (SR-07)."""


class EmailNotVerifiedError(AuthError):
    """Raised when a user's email is not authoritatively verified (AR-03 / FC-04)."""


class IdentitySyncError(AuthError):
    """Raised when identity synchronisation or lookup fails safely without leaking details."""


@dataclass(frozen=True)
class SyncedIdentity:
    """Authoritative, active, email-verified application identity loaded under RLS."""

    user_id: uuid.UUID
    provider: str
    subject: str
    email: str
    full_name: str | None
    status: str
    email_verified: bool
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class RegistrationSyncResult:
    """Non-authenticated registration status returned strictly for pending-email inspection."""

    user_id: uuid.UUID
    status: str
    email_verified: bool


def create_auth_sync_engine(auth_sync_database_url: str, *, environment: str) -> Engine:
    """Build a dedicated SQLAlchemy engine for the least-privilege agentcloud_auth_sync role."""
    return create_database_engine(auth_sync_database_url, environment=environment)


def _verify_auth_sync_role_on_session(session: Session) -> None:
    """
    Execute fail-closed role and privilege verification on the caller's active
    SQLAlchemy Session / connection / transaction (FC-C01).

    Rejects:
    - wrong `current_user` or `session_user`
    - superuser or BYPASSRLS roles
    - any direct SELECT/INSERT/UPDATE/DELETE privilege on `public.users`
    - missing EXECUTE privilege on `public.upsert_identity_user(...)`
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
                    pg_catalog.has_table_privilege(current_user, 'public.users', 'SELECT'),
                    pg_catalog.has_table_privilege(current_user, 'public.users', 'INSERT'),
                    pg_catalog.has_table_privilege(current_user, 'public.users', 'UPDATE'),
                    pg_catalog.has_table_privilege(current_user, 'public.users', 'DELETE'),
                    pg_catalog.has_function_privilege(
                        current_user, :fn_sig, 'EXECUTE'
                    )
                FROM pg_catalog.pg_roles AS r
                WHERE r.rolname = current_user
                """
            ).bindparams(fn_sig=_UPSERT_SIGNATURE)
        ).one_or_none()
    except DBAPIError as exc:
        raise AuthConfigurationError("Unable to verify auth_sync database role.") from exc

    if row is None:
        raise AuthConfigurationError("Unable to verify auth_sync database role.")

    (
        current_role,
        session_role,
        is_super,
        bypass_rls,
        can_select,
        can_insert,
        can_update,
        can_delete,
        can_exec_upsert,
    ) = row

    if current_role != EXPECTED_AUTH_SYNC_ROLE or session_role != EXPECTED_AUTH_SYNC_ROLE:
        raise AuthConfigurationError(
            "auth_sync engine must connect strictly as agentcloud_auth_sync."
        )
    if is_super or bypass_rls:
        raise AuthConfigurationError("auth_sync role must not be superuser or bypass RLS.")
    if any((can_select, can_insert, can_update, can_delete)):
        raise AuthConfigurationError(
            "auth_sync role must not hold direct privileges on public.users."
        )
    if not can_exec_upsert:
        raise AuthConfigurationError(
            "auth_sync role lacks EXECUTE privilege on public.upsert_identity_user."
        )


def verify_auth_sync_role(auth_sync_engine: Engine) -> None:
    """Preflight helper verifying `auth_sync_engine` connects strictly as `agentcloud_auth_sync`."""
    with Session(auth_sync_engine) as session:
        try:
            _verify_auth_sync_role_on_session(session)
        finally:
            session.rollback()


def _is_email_unique_violation(exc: IntegrityError) -> bool:
    """Detect PostgreSQL UniqueViolation specifically on uq_users_email_lower."""
    orig = getattr(exc, "orig", None)
    if orig is None:
        return False
    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    diag = getattr(orig, "diag", None)
    constraint_name = getattr(diag, "constraint_name", None) if diag is not None else None
    if sqlstate == "23505" and constraint_name == EMAIL_UNIQUE_CONSTRAINT:
        return True
    return EMAIL_UNIQUE_CONSTRAINT in str(orig) and (sqlstate in (None, "23505"))


def _is_authoritatively_verified(user_state: VerifiedUserState) -> bool:
    """Require both boolean confirmation and non-null email_confirmed_at timestamp (FC-04)."""
    return bool(user_state.email_confirmed and user_state.email_confirmed_at is not None)


def _assert_subject_binding(claims: VerifiedClaims, user_state: VerifiedUserState) -> None:
    """Enforce exact (provider, subject) binding between verified JWT claims and provider user state."""
    if not isinstance(claims, VerifiedClaims):
        raise InvalidTokenError("Verified token claims are required.")
    if not isinstance(user_state, VerifiedUserState):
        raise InvalidTokenError("Verified user state is required.")
    if claims.provider.strip() != user_state.provider.strip():
        raise InvalidTokenError("Authenticated provider mismatch.")
    if claims.subject.strip() != user_state.subject.strip():
        raise InvalidTokenError("Authenticated subject mismatch.")


def upsert_verified_identity(
    auth_sync_engine: Engine,
    *,
    user_state: VerifiedUserState,
    claims: VerifiedClaims,
) -> uuid.UUID:
    """
    Invoke public.upsert_identity_user(...) via the verified agentcloud_auth_sync engine.

    TRUST BOUNDARY (IC-01):
    - Callers MUST first obtain `claims` and `user_state` from AuthProvider cryptographic
      verification; manual construction is NOT cryptographic verification.
    - `claims` is mandatory and MUST match `user_state` on (provider, subject).
    - `claims` and `user_state` type checks are runtime contracts only — NOT cryptographic
      verification. External callers MUST use `sync_identity_from_access_token()` or
      `sync_pending_registration_state()` (FC-C02).
    - Effective role & privilege verification runs on the **exact same Session, connection,
      and transaction** used for `public.upsert_identity_user(...)` (FC-C01).
    - Email verification is derived strictly from `email_confirmed` AND `email_confirmed_at`.
    - Email collisions fail closed with IdentityConflictError (409, ADR-015).
    - Suspended/deleted statuses are preserved by the DB function (SR-07).
    """
    _assert_subject_binding(claims, user_state)

    provider = (user_state.provider or "").strip()
    subject = (user_state.subject or "").strip()
    email = (user_state.email or "").strip().lower()
    full_name = (user_state.full_name or "").strip() or None
    email_verified = _is_authoritatively_verified(user_state)

    if not provider or not subject or not email:
        raise IdentitySyncError("Verified user state is missing required identity attributes.")

    with Session(auth_sync_engine) as session:
        try:
            _verify_auth_sync_role_on_session(session)
            user_id = session.execute(
                select_upsert_identity_user(
                    provider=provider,
                    subject=subject,
                    email=email,
                    full_name=full_name,
                    email_verified=email_verified,
                )
            ).scalar_one()
            session.commit()
        except AuthConfigurationError:
            session.rollback()
            raise
        except IntegrityError as exc:
            session.rollback()
            if _is_email_unique_violation(exc):
                raise IdentityConflictError("Account identity conflict.") from exc
            raise IdentitySyncError("Identity synchronization conflict.") from exc
        except DBAPIError as exc:
            session.rollback()
            raise IdentitySyncError("Identity synchronization failed.") from exc

    if not isinstance(user_id, uuid.UUID):
        try:
            user_id = uuid.UUID(str(user_id))
        except (TypeError, ValueError) as exc:
            raise IdentitySyncError("Identity synchronization returned an invalid user ID.") from exc

    return user_id


def select_upsert_identity_user(
    *,
    provider: str,
    subject: str,
    email: str,
    full_name: str | None,
    email_verified: bool,
):
    """Build parameterized call to public.upsert_identity_user(...)."""
    return text(
        """
        SELECT public.upsert_identity_user(
            :p_auth_provider,
            :p_provider_subject,
            :p_email,
            :p_full_name,
            :p_email_verified
        )
        """
    ).bindparams(
        p_auth_provider=provider,
        p_provider_subject=subject,
        p_email=email,
        p_full_name=full_name,
        p_email_verified=email_verified,
    )


def fetch_synced_identity(app_engine: Engine, *, user_id: uuid.UUID) -> SyncedIdentity:
    """
    Read the synced user row as agentcloud_app under transaction-local RLS context.
    Never grants or requires direct table privileges on agentcloud_auth_sync.
    """
    with Session(app_engine) as session:
        try:
            set_transaction_tenant_context(session, user_id=user_id)
            row = session.execute(
                select(User).where(User.id == user_id)
            ).scalar_one_or_none()
            if row is None:
                session.rollback()
                raise IdentitySyncError("Synchronized identity record was not found.")
            identity = SyncedIdentity(
                user_id=row.id,
                provider=row.auth_provider or "",
                subject=row.provider_subject or "",
                email=row.email,
                full_name=row.full_name,
                status=row.status,
                email_verified=bool(row.email_verified),
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
            session.commit()
            return identity
        except DBAPIError as exc:
            session.rollback()
            raise IdentitySyncError("Failed to load synchronized identity.") from exc


def ensure_active_verified_identity(identity: SyncedIdentity) -> SyncedIdentity:
    """
    Fail-closed account state gate (SR-07, AR-03, FC-04, IC-02).
    - Blocks 'suspended' and 'deleted' with AccountDisabledError (403).
    - Blocks unverified / 'pending_verification' with EmailNotVerifiedError (403).
    """
    if identity.status in _DISABLED_STATUSES:
        raise AccountDisabledError("Account is not active.")
    if not identity.email_verified or identity.status != "active":
        raise EmailNotVerifiedError("Email address is not verified.")
    return identity


def _sync_db_roundtrip(
    *,
    auth_sync_engine: Engine,
    app_engine: Engine,
    user_state: VerifiedUserState,
    claims: VerifiedClaims,
) -> SyncedIdentity:
    """Execute sync + RLS profile read synchronously in a worker thread (IC-03)."""
    user_id = upsert_verified_identity(
        auth_sync_engine,
        user_state=user_state,
        claims=claims,
    )
    return fetch_synced_identity(app_engine, user_id=user_id)


async def sync_identity_from_access_token(
    access_token: str,
    *,
    provider: AuthProvider,
    auth_sync_engine: Engine,
    app_engine: Engine,
) -> SyncedIdentity:
    """
    Authenticated application identity lifecycle orchestration (routes unmounted until 3B.2D/3B.2E).

    Always enforces (IC-01, IC-02, IC-03, IC-04):
    1. Cryptographic JWT verification via AuthProvider.verify_access_token().
    2. Subject-bound authoritative user state via AuthProvider.fetch_verified_user_state().
    3. Exact (provider, subject) match between claims and user state.
    4. Role-verified `agentcloud_auth_sync` upsert off the event loop (`anyio.to_thread.run_sync`).
    5. RLS-protected read via `agentcloud_app`.
    6. Mandatory active & email-verified status gate (no bypass parameter).
    """
    claims = await provider.verify_access_token(access_token)
    user_state = await provider.fetch_verified_user_state(access_token)
    _assert_subject_binding(claims, user_state)

    identity = await anyio.to_thread.run_sync(
        lambda: _sync_db_roundtrip(
            auth_sync_engine=auth_sync_engine,
            app_engine=app_engine,
            user_state=user_state,
            claims=claims,
        )
    )
    return ensure_active_verified_identity(identity)


async def sync_pending_registration_state(
    access_token: str,
    *,
    provider: AuthProvider,
    auth_sync_engine: Engine,
    app_engine: Engine,
) -> RegistrationSyncResult:
    """
    Separate non-authenticating registration sync helper (IC-02).

    Returns only minimal `RegistrationSyncResult` (never `SyncedIdentity`), and still
    rejects `suspended` / `deleted` accounts with AccountDisabledError (403, SR-07).
    """
    claims = await provider.verify_access_token(access_token)
    user_state = await provider.fetch_verified_user_state(access_token)
    _assert_subject_binding(claims, user_state)

    identity = await anyio.to_thread.run_sync(
        lambda: _sync_db_roundtrip(
            auth_sync_engine=auth_sync_engine,
            app_engine=app_engine,
            user_state=user_state,
            claims=claims,
        )
    )
    if identity.status in _DISABLED_STATUSES:
        raise AccountDisabledError("Account is not active.")
    return RegistrationSyncResult(
        user_id=identity.user_id,
        status=identity.status,
        email_verified=identity.email_verified,
    )


def auth_error_to_http_exception(exc: AuthError) -> HTTPException:
    """Map domain AuthError subclasses to safe, non-leaking HTTPException responses."""
    if isinstance(exc, InvalidTokenError):
        return HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if isinstance(exc, AccountDisabledError):
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is not active.",
        )
    if isinstance(exc, EmailNotVerifiedError):
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email address is not verified.",
        )
    if isinstance(exc, IdentityConflictError):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Account identity conflict.",
        )
    if isinstance(exc, AuthProviderUnavailableError):
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication provider unavailable.",
        )
    if isinstance(exc, (IdentitySyncError, AuthConfigurationError)):
        return HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication service error.",
        )
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Authentication service error.",
    )
