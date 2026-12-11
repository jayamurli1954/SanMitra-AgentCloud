from fastapi import Depends, Header, HTTPException, Request, status

from app.auth.local_test_provider import LocalTestAuthProvider
from app.auth.provider import (
    AuthConfigurationError,
    AuthProvider,
    AuthProviderUnavailableError,
    InvalidTokenError,
    VerifiedClaims,
)
from app.auth.supabase_provider import SupabaseAuthProvider
from app.core.config import Settings, get_settings, validate_auth_settings


def build_auth_provider(settings: Settings) -> AuthProvider:
    """Construct a validated AuthProvider instance for the given Settings."""
    try:
        validate_auth_settings(settings)
    except ValueError as exc:
        raise AuthConfigurationError(str(exc)) from exc

    if settings.auth_provider == "local_test":
        return LocalTestAuthProvider(
            environment=settings.environment,
            clock_skew_seconds=settings.auth_clock_skew_seconds,
            max_ttl_seconds=settings.auth_access_token_max_ttl_seconds,
        )

    if not settings.auth_issuer:
        raise AuthConfigurationError("AUTH_ISSUER must be configured for SupabaseAuthProvider")

    return SupabaseAuthProvider(
        issuer=settings.auth_issuer,
        audience=settings.auth_audience,
        jwks_url=settings.auth_jwks_url,
        publishable_key=settings.auth_supabase_publishable_key,
        allowed_algorithms=settings.auth_allowed_algorithms,
        cache_ttl_seconds=settings.auth_jwks_cache_ttl_seconds,
        refresh_cooldown_seconds=settings.auth_jwks_refresh_cooldown_seconds,
        clock_skew_seconds=settings.auth_clock_skew_seconds,
        max_ttl_seconds=settings.auth_access_token_max_ttl_seconds,
        timeout_seconds=settings.auth_http_timeout_seconds,
        max_bytes=settings.auth_jwks_max_bytes,
    )


def get_auth_provider(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> AuthProvider:
    """
    Return the immutable application-lifespan-scoped AuthProvider stored on app.state.
    Fails closed if the provider is uninitialized or if runtime Settings changed (FR-04).
    """
    cached_provider: AuthProvider | None = getattr(request.app.state, "auth_provider", None)
    cached_settings: Settings | None = getattr(request.app.state, "auth_provider_settings", None)

    if cached_settings is not None and cached_settings != settings:
        raise AuthConfigurationError(
            "Runtime authentication settings changed; restart the application cleanly"
        )
    if cached_provider is None:
        raise AuthConfigurationError(
            "Authentication provider is not initialized for this application lifespan"
        )
    return cached_provider


def get_bearer_token(authorization: str | None = Header(default=None)) -> str:
    """Extract a Bearer token without logging headers or token values."""
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization header.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return parts[1].strip()


async def get_verified_claims(
    token: str = Depends(get_bearer_token),
    provider: AuthProvider = Depends(get_auth_provider),
) -> VerifiedClaims:
    """
    Verify JWT signature and claims via AuthProvider.
    NOTE: VerifiedClaims is cryptographic identity only — NOT an authorized
    AgentCloud application session (requires Phase 3B.2D/3B.2E auth_sessions & RLS).
    """
    try:
        return await provider.verify_access_token(token)
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except AuthProviderUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication provider unavailable.",
        ) from exc
