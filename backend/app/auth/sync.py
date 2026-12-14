"""Phase 3B.2C identity lifecycle synchronisation (no auth routes mounted)."""

from dataclasses import dataclass
from datetime import datetime
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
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
_DISABLED_STATUSES = frozenset({"suspended", "deleted"})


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
    """Authoritative application identity loaded from public.users under RLS."""

    user_id: uuid.UUID
    provider: str
    subject: str
    email: str
    full_name: str | None
    status: str
    email_verified: bool
    created_at: datetime
    updated_at: datetime


def create_auth_sync_engine(auth_sync_database_url: str, *, environment: str) -> Engine:
    """Build a dedicated SQLAlchemy engine for the least-privilege agentcloud_auth_sync role."""
    return create_database_engine(auth_sync_database_url, environment=environment)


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
    # Fallback for wrapped driver exceptions that preserve constraint name in text.
    return EMAIL_UNIQUE_CONSTRAINT in str(orig) and (sqlstate in (None, "23505"))


def _is_authoritatively_verified(user_state: VerifiedUserState) -> bool:
    """Require both boolean confirmation and non-null email_confirmed_at timestamp (FC-04)."""
    return bool(user_state.email_confirmed and user_state.email_confirmed_at is not None)


def _assert_subject_binding(claims: VerifiedClaims, user_state: VerifiedUserState) -> None:
    """Enforce exact (provider, subject) binding between verified JWT claims and provider user state."""
    if claims.provider.strip() != user_state.provider.strip():
        raise InvalidTokenError("Authenticated provider mismatch.")
    if claims.subject.strip() != user_state.subject.strip():
        raise InvalidTokenError("Authenticated subject mismatch.")


def upsert_verified_identity(
    auth_sync_engine: Engine,
    *,
    user_state: VerifiedUserState,
    claims: VerifiedClaims | None = None,
) -> uuid.UUID:
    """
    Invoke public.upsert_identity_user(...) via the dedicated agentcloud_auth_sync engine.

    Security invariants:
    - If `claims` is provided, (provider, subject) must match `user_state` exactly.
    - Email verification is derived strictly from `email_confirmed` AND `email_confirmed_at`.
    - Email collisions across distinct (provider, subject) fail closed with IdentityConflictError (409).
    - Suspended/deleted statuses are preserved by the DB function (SR-07).
    """
    if claims is not None:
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
    from sqlalchemy import text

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
    Fail-closed account state gate (SR-07, AR-03, FC-04).
    - Blocks 'suspended' and 'deleted' with AccountDisabledError (403).
    - Blocks unverified / 'pending_verification' with EmailNotVerifiedError (403).
    """
    if identity.status in _DISABLED_STATUSES:
        raise AccountDisabledError("Account is not active.")
    if not identity.email_verified or identity.status != "active":
        raise EmailNotVerifiedError("Email address is not verified.")
    return identity


async def sync_identity_from_access_token(
    access_token: str,
    *,
    provider: AuthProvider,
    auth_sync_engine: Engine,
    app_engine: Engine,
    require_active: bool = True,
) -> SyncedIdentity:
    """
    Full Phase 3B.2C verified identity lifecycle orchestration (routes unmounted until 3B.2D/3B.2E):
    1. Cryptographically verify JWT via AuthProvider.verify_access_token().
    2. Fetch subject-bound authoritative user state via AuthProvider.fetch_verified_user_state().
    3. Verify exact (provider, subject) match between claims and user state.
    4. Sync public.users exclusively through agentcloud_auth_sync -> public.upsert_identity_user().
    5. Load authoritative public.users row as agentcloud_app under FORCE RLS.
    6. Enforce active & email-verified status unless caller explicitly disables `require_active`.
    """
    claims = await provider.verify_access_token(access_token)
    user_state = await provider.fetch_verified_user_state(access_token)
    _assert_subject_binding(claims, user_state)

    user_id = upsert_verified_identity(
        auth_sync_engine,
        user_state=user_state,
        claims=claims,
    )
    identity = fetch_synced_identity(app_engine, user_id=user_id)
    if require_active:
        return ensure_active_verified_identity(identity)
    return identity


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
