"""Phase 3B.2B authentication foundation (no routes mounted)."""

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

__all__ = [
    "AuthConfigurationError",
    "AuthError",
    "AuthProvider",
    "AuthProviderUnavailableError",
    "InvalidTokenError",
    "LocalTestAuthProvider",
    "SupabaseAuthProvider",
    "VerifiedClaims",
    "VerifiedUserState",
    "get_auth_provider",
    "get_bearer_token",
    "get_verified_claims",
]
