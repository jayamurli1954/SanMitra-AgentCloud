"""Phase 3B.2B/3B.2C authentication foundation and identity lifecycle (no routes mounted)."""

from app.auth.dependencies import get_auth_provider, get_bearer_token, get_verified_claims
from app.auth.local_test_provider import LocalTestAuthProvider
from app.auth.provider import (
    AuthConfigurationError,
    AuthError,
    AuthProvider,
    AuthProviderUnavailableError,
    InvalidTokenError,
    VerifiedClaims,
    VerifiedUserState,
)
from app.auth.supabase_provider import SupabaseAuthProvider
from app.auth.sync import (
    AccountDisabledError,
    EmailNotVerifiedError,
    IdentityConflictError,
    IdentitySyncError,
    RegistrationSyncResult,
    SyncedIdentity,
    auth_error_to_http_exception,
    create_auth_sync_engine,
    ensure_active_verified_identity,
    fetch_synced_identity,
    sync_identity_from_access_token,
    sync_pending_registration_state,
    upsert_verified_identity,
    verify_auth_sync_role,
)

__all__ = [
    "AccountDisabledError",
    "AuthConfigurationError",
    "AuthError",
    "AuthProvider",
    "AuthProviderUnavailableError",
    "EmailNotVerifiedError",
    "IdentityConflictError",
    "IdentitySyncError",
    "InvalidTokenError",
    "LocalTestAuthProvider",
    "RegistrationSyncResult",
    "SupabaseAuthProvider",
    "SyncedIdentity",
    "VerifiedClaims",
    "VerifiedUserState",
    "auth_error_to_http_exception",
    "create_auth_sync_engine",
    "ensure_active_verified_identity",
    "fetch_synced_identity",
    "get_auth_provider",
    "get_bearer_token",
    "get_verified_claims",
    "sync_identity_from_access_token",
    "sync_pending_registration_state",
    "upsert_verified_identity",
    "verify_auth_sync_role",
]
