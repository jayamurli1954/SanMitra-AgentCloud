from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol


class AuthError(Exception):
    """Base authentication error."""


class InvalidTokenError(AuthError):
    """Raised when a bearer token or its claims are invalid, expired, or untrusted."""


class AuthProviderUnavailableError(AuthError):
    """Raised when the external auth provider or JWKS endpoint is unreachable or invalid."""


class AuthConfigurationError(AuthError):
    """Raised when auth provider settings are missing or unsafe."""


@dataclass(frozen=True)
class VerifiedClaims:
    """Cryptographically verified JWT claims (NOT yet an authorized app session)."""

    provider: str
    subject: str
    session_id: str
    email: str
    email_verified: bool | None
    full_name: str | None
    issued_at: datetime
    expires_at: datetime
    session_created_at: datetime | None
    algorithm: str


@dataclass(frozen=True)
class VerifiedUserState:
    """Authoritative user state fetched from the authentication provider."""

    provider: str
    subject: str
    email: str
    email_confirmed: bool
    email_confirmed_at: datetime | None
    full_name: str | None
    last_sign_in_at: datetime | None


class AuthProvider(Protocol):
    """Provider-independent interface for JWT verification and provider session calls."""

    async def verify_access_token(self, token: str) -> VerifiedClaims:
        """Verify an access JWT cryptographically and return immutable VerifiedClaims."""
        ...

    async def fetch_verified_user_state(
        self,
        access_token: str,
        *,
        expected_subject: str | None = None,
    ) -> VerifiedUserState:
        """Fetch authoritative user verification state from the provider."""
        ...

    async def revoke_provider_session(
        self,
        access_token: str,
        *,
        scope: Literal["local", "global"] = "local",
    ) -> bool:
        """Best-effort revocation of the provider session(s) associated with access_token."""
        ...

    async def aclose(self) -> None:
        """Release any underlying async HTTP client resources."""
        ...
