from datetime import UTC, datetime
from typing import Any, Literal

import httpx2

from app.auth.jwt_verifier import (
    Httpx2JWKSClient,
    JWTVerifier,
    read_bounded_json,
    validate_https_endpoint,
)
from app.auth.provider import (
    AuthConfigurationError,
    AuthProviderUnavailableError,
    InvalidTokenError,
    VerifiedClaims,
    VerifiedUserState,
)


def _parse_iso_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)


class SupabaseAuthProvider:
    """Supabase Auth implementation of AuthProvider using httpx2 and PyJWT."""

    def __init__(
        self,
        *,
        issuer: str,
        audience: str = "authenticated",
        jwks_url: str | None = None,
        allowed_algorithms: tuple[str, ...] = ("ES256", "RS256", "EdDSA"),
        cache_ttl_seconds: int = 300,
        refresh_cooldown_seconds: int = 10,
        clock_skew_seconds: int = 30,
        max_ttl_seconds: int = 600,
        timeout_seconds: float = 5.0,
        max_bytes: int = 262_144,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        self.issuer = validate_https_endpoint(issuer, label="AUTH_ISSUER").rstrip("/")
        resolved_jwks = jwks_url or f"{self.issuer}/.well-known/jwks.json"
        self.timeout_seconds = timeout_seconds
        self.max_bytes = max_bytes
        self._transport = transport

        self._jwks_client = Httpx2JWKSClient(
            resolved_jwks,
            cache_ttl_seconds=cache_ttl_seconds,
            refresh_cooldown_seconds=refresh_cooldown_seconds,
            timeout_seconds=timeout_seconds,
            max_bytes=max_bytes,
            transport=transport,
        )
        self._verifier = JWTVerifier(
            provider_name="supabase",
            issuer=self.issuer,
            audience=audience,
            jwks_client=self._jwks_client,
            allowed_algorithms=allowed_algorithms,
            clock_skew_seconds=clock_skew_seconds,
            max_ttl_seconds=max_ttl_seconds,
        )

    async def verify_access_token(self, token: str) -> VerifiedClaims:
        return await self._verifier.verify(token)

    async def fetch_verified_user_state(self, access_token: str) -> VerifiedUserState:
        """Query Supabase /auth/v1/user for authoritative email_confirmed_at."""
        if not access_token or not access_token.strip():
            raise InvalidTokenError("Missing access token")

        timeout = httpx2.Timeout(self.timeout_seconds, connect=self.timeout_seconds)
        client_kwargs: dict[str, Any] = {
            "timeout": timeout,
            "follow_redirects": False,
            "verify": True,
            "trust_env": False,
        }
        if self._transport is not None:
            client_kwargs["transport"] = self._transport

        url = f"{self.issuer}/user"
        try:
            async with httpx2.AsyncClient(**client_kwargs) as client:
                async with client.stream(
                    "GET",
                    url,
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "Accept": "application/json",
                    },
                ) as response:
                    if response.status_code in (401, 403):
                        raise InvalidTokenError("Provider rejected access token")
                    if response.status_code != 200:
                        raise AuthProviderUnavailableError(
                            f"Provider user lookup returned HTTP {response.status_code}"
                        )
                    payload = await read_bounded_json(
                        response,
                        max_bytes=self.max_bytes,
                        error_prefix="Provider user lookup failed",
                    )
        except (InvalidTokenError, AuthProviderUnavailableError):
            raise
        except httpx2.HTTPError as exc:
            raise AuthProviderUnavailableError("Provider user endpoint unreachable") from exc

        subject = payload.get("id")
        email = payload.get("email")
        if not isinstance(subject, str) or not subject.strip():
            raise AuthProviderUnavailableError("Provider user payload missing id")
        if not isinstance(email, str) or not email.strip():
            raise AuthProviderUnavailableError("Provider user payload missing email")

        confirmed_at = _parse_iso_datetime(payload.get("email_confirmed_at")) or _parse_iso_datetime(
            payload.get("confirmed_at")
        )
        user_meta = payload.get("user_metadata")
        full_name: str | None = None
        if isinstance(user_meta, dict) and isinstance(user_meta.get("full_name"), str):
            full_name = user_meta["full_name"].strip() or None

        return VerifiedUserState(
            provider="supabase",
            subject=subject.strip(),
            email=email.strip().lower(),
            email_confirmed=confirmed_at is not None,
            email_confirmed_at=confirmed_at,
            full_name=full_name,
            last_sign_in_at=_parse_iso_datetime(payload.get("last_sign_in_at")),
        )

    async def revoke_provider_session(
        self,
        access_token: str,
        *,
        scope: Literal["local", "global"] = "local",
    ) -> bool:
        if scope not in ("local", "global"):
            raise AuthConfigurationError(f"Unsupported logout scope: {scope!r}")
        if not access_token or not access_token.strip():
            return False

        timeout = httpx2.Timeout(self.timeout_seconds, connect=self.timeout_seconds)
        client_kwargs: dict[str, Any] = {
            "timeout": timeout,
            "follow_redirects": False,
            "verify": True,
            "trust_env": False,
        }
        if self._transport is not None:
            client_kwargs["transport"] = self._transport

        url = f"{self.issuer}/logout"
        try:
            async with httpx2.AsyncClient(**client_kwargs) as client:
                response = await client.post(
                    url,
                    params={"scope": scope},
                    headers={"Authorization": f"Bearer {access_token}"},
                )
            return response.status_code in (200, 204)
        except httpx2.HTTPError:
            return False
