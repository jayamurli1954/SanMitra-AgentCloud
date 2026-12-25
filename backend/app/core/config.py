import os
from dataclasses import dataclass

_ALLOWED_LOCAL_TEST_ENVS = frozenset({"development", "test"})
_ALLOWED_AUTH_PROVIDERS = frozenset({"supabase", "local_test"})


@dataclass(frozen=True)
class Settings:
    app_name: str = "SanMitra AgentCloud API"
    environment: str = "production"
    database_url: str | None = None
    auth_sync_database_url: str | None = None
    auth_provider: str = "supabase"
    auth_issuer: str | None = None
    auth_audience: str = "authenticated"
    auth_jwks_url: str | None = None
    auth_supabase_publishable_key: str | None = None
    auth_allowed_algorithms: tuple[str, ...] = ("ES256", "RS256", "EdDSA")
    auth_jwks_cache_ttl_seconds: int = 300
    auth_jwks_refresh_cooldown_seconds: int = 10
    auth_clock_skew_seconds: int = 30
    auth_access_token_max_ttl_seconds: int = 600
    auth_session_max_lifetime_seconds: int = 604_800
    auth_http_timeout_seconds: float = 5.0
    auth_jwks_max_bytes: int = 262_144


def validate_auth_settings(settings: Settings) -> None:
    """Enforce fail-closed auth provider and LocalTestAuthProvider environment isolation."""
    provider = settings.auth_provider.strip().lower()
    env = settings.environment.strip().lower()
    if provider not in _ALLOWED_AUTH_PROVIDERS:
        raise ValueError(f"Unsupported AUTH_PROVIDER: {settings.auth_provider!r}")
    if provider == "local_test" and env not in _ALLOWED_LOCAL_TEST_ENVS:
        raise ValueError(
            "LocalTestAuthProvider is strictly prohibited outside explicit 'development' or 'test' environments"
        )
    if settings.auth_clock_skew_seconds < 0 or settings.auth_clock_skew_seconds > 30:
        raise ValueError("AUTH_CLOCK_SKEW_SECONDS must be between 0 and 30")
    if settings.auth_access_token_max_ttl_seconds <= 0:
        raise ValueError("AUTH_ACCESS_TOKEN_MAX_TTL_SECONDS must be positive")
    max_allowed_access_ttl = 28_800 if env in _ALLOWED_LOCAL_TEST_ENVS else 3_600
    if settings.auth_access_token_max_ttl_seconds > max_allowed_access_ttl:
        raise ValueError(
            f"AUTH_ACCESS_TOKEN_MAX_TTL_SECONDS must be <= {max_allowed_access_ttl} for environment {env!r}"
        )
    if (
        settings.auth_session_max_lifetime_seconds <= 0
        or settings.auth_session_max_lifetime_seconds > 604_800
    ):
        raise ValueError("AUTH_SESSION_MAX_LIFETIME_SECONDS must be between 1 and 604800")
    if settings.auth_jwks_cache_ttl_seconds <= 0:
        raise ValueError("AUTH_JWKS_CACHE_TTL_SECONDS must be positive")


def get_settings() -> Settings:
    raw_algs = os.getenv("AUTH_ALLOWED_ALGORITHMS", "ES256,RS256,EdDSA")
    algs = tuple(part.strip() for part in raw_algs.split(",") if part.strip())
    return Settings(
        environment=os.getenv("AGENTCLOUD_ENV", "production"),
        database_url=os.getenv("DATABASE_URL"),
        auth_sync_database_url=os.getenv("AUTH_SYNC_DATABASE_URL") or None,
        auth_provider=os.getenv("AUTH_PROVIDER", "supabase").strip().lower(),
        auth_issuer=os.getenv("AUTH_ISSUER") or None,
        auth_audience=os.getenv("AUTH_AUDIENCE", "authenticated"),
        auth_jwks_url=os.getenv("AUTH_JWKS_URL") or None,
        auth_supabase_publishable_key=os.getenv("AUTH_SUPABASE_PUBLISHABLE_KEY") or None,
        auth_allowed_algorithms=algs,
        auth_jwks_cache_ttl_seconds=int(os.getenv("AUTH_JWKS_CACHE_TTL_SECONDS", "300")),
        auth_jwks_refresh_cooldown_seconds=int(
            os.getenv("AUTH_JWKS_REFRESH_COOLDOWN_SECONDS", "10")
        ),
        auth_clock_skew_seconds=int(os.getenv("AUTH_CLOCK_SKEW_SECONDS", "30")),
        auth_access_token_max_ttl_seconds=int(
            os.getenv("AUTH_ACCESS_TOKEN_MAX_TTL_SECONDS", "600")
        ),
        auth_session_max_lifetime_seconds=int(
            os.getenv("AUTH_SESSION_MAX_LIFETIME_SECONDS", "604800")
        ),
        auth_http_timeout_seconds=float(os.getenv("AUTH_HTTP_TIMEOUT_SECONDS", "5.0")),
        auth_jwks_max_bytes=int(os.getenv("AUTH_JWKS_MAX_BYTES", "262144")),
    )
