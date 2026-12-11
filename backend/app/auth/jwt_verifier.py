import asyncio
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlparse

import httpx2
import jwt
from jwt.algorithms import ECAlgorithm, OKPAlgorithm, RSAAlgorithm

from app.auth.provider import (
    AuthConfigurationError,
    AuthProviderUnavailableError,
    InvalidTokenError,
    VerifiedClaims,
)

MAX_JWT_BYTES = 16_384
_FORBIDDEN_HEADER_PARAMS = frozenset({"jku", "x5u", "jwk", "x5c"})
_ASYMMETRIC_ALGORITHMS = frozenset({"ES256", "RS256", "EdDSA"})
_ALG_TO_KTY = {
    "ES256": "EC",
    "RS256": "RSA",
    "EdDSA": "OKP",
}


def validate_https_endpoint(url: str, *, label: str) -> str:
    normalized = (url or "").strip()
    parsed = urlparse(normalized)
    if parsed.scheme != "https" or not parsed.netloc:
        raise AuthConfigurationError(f"{label} must be a valid https:// URL")
    return normalized


async def read_bounded_json(
    response: httpx2.Response,
    *,
    max_bytes: int,
    error_prefix: str,
) -> dict[str, Any]:
    """Read an HTTPX2 response body with strict byte bounds (decompression-safe)."""
    content_length = response.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > max_bytes:
                raise AuthProviderUnavailableError(f"{error_prefix}: response exceeds size limit")
        except ValueError as exc:
            raise AuthProviderUnavailableError(f"{error_prefix}: invalid content-length") from exc

    chunks: list[bytes] = []
    total = 0
    async for chunk in response.aiter_bytes():
        total += len(chunk)
        if total > max_bytes:
            raise AuthProviderUnavailableError(f"{error_prefix}: response exceeds size limit")
        chunks.append(chunk)

    try:
        payload = json.loads(b"".join(chunks).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AuthProviderUnavailableError(f"{error_prefix}: malformed JSON payload") from exc

    if not isinstance(payload, dict):
        raise AuthProviderUnavailableError(f"{error_prefix}: expected JSON object")
    return payload


@dataclass(frozen=True)
class _CachedJWK:
    kid: str | None
    kty: str
    alg: str | None
    public_key: Any


class Httpx2JWKSClient:
    """Bounded, concurrency-safe, rate-limited JWKS client backed by httpx2."""

    def __init__(
        self,
        jwks_url: str,
        *,
        cache_ttl_seconds: int = 300,
        refresh_cooldown_seconds: int = 10,
        timeout_seconds: float = 5.0,
        max_bytes: int = 262_144,
        transport: httpx2.AsyncBaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.jwks_url = validate_https_endpoint(jwks_url, label="AUTH_JWKS_URL")
        self.cache_ttl_seconds = cache_ttl_seconds
        self.refresh_cooldown_seconds = refresh_cooldown_seconds
        self.timeout_seconds = timeout_seconds
        self.max_bytes = max_bytes
        self._transport = transport
        self._clock = clock
        self._lock = asyncio.Lock()
        self._keys: list[_CachedJWK] = []
        self._cached_at: float | None = None
        self._last_refresh_attempt: float | None = None

    def _is_cache_valid(self, now: float) -> bool:
        return (
            self._cached_at is not None
            and (now - self._cached_at) < self.cache_ttl_seconds
            and len(self._keys) > 0
        )

    async def get_signing_key(self, *, kid: str | None, alg: str) -> Any:
        now = self._clock()
        if self._is_cache_valid(now):
            match = self._find_matching_key(kid=kid, alg=alg)
            if match is not None:
                return match

        async with self._lock:
            now = self._clock()
            cache_valid = self._is_cache_valid(now)
            if cache_valid:
                match = self._find_matching_key(kid=kid, alg=alg)
                if match is not None:
                    return match
                # Unknown kid on a warm cache: enforce refresh cooldown.
                if (
                    self._last_refresh_attempt is not None
                    and (now - self._last_refresh_attempt) < self.refresh_cooldown_seconds
                ):
                    raise InvalidTokenError("Unknown signing key")

            self._last_refresh_attempt = now
            self._keys = await self._fetch_jwks()
            self._cached_at = self._clock()

            match = self._find_matching_key(kid=kid, alg=alg)
            if match is None:
                raise InvalidTokenError("Unknown or incompatible signing key")
            return match

    def _find_matching_key(self, *, kid: str | None, alg: str) -> Any | None:
        expected_kty = _ALG_TO_KTY.get(alg)
        if expected_kty is None:
            return None
        for entry in self._keys:
            if kid is not None and entry.kid != kid:
                continue
            if entry.kty != expected_kty:
                continue
            if entry.alg is not None and entry.alg != alg:
                continue
            return entry.public_key
        return None

    async def _fetch_jwks(self) -> list[_CachedJWK]:
        timeout = httpx2.Timeout(self.timeout_seconds, connect=self.timeout_seconds)
        client_kwargs: dict[str, Any] = {
            "timeout": timeout,
            "follow_redirects": False,
            "verify": True,
            "trust_env": False,
        }
        if self._transport is not None:
            client_kwargs["transport"] = self._transport

        try:
            async with httpx2.AsyncClient(**client_kwargs) as client:
                async with client.stream(
                    "GET",
                    self.jwks_url,
                    headers={"Accept": "application/json"},
                ) as response:
                    if response.status_code != 200:
                        raise AuthProviderUnavailableError(
                            f"JWKS endpoint returned HTTP {response.status_code}"
                        )
                    payload = await read_bounded_json(
                        response,
                        max_bytes=self.max_bytes,
                        error_prefix="JWKS fetch failed",
                    )
        except AuthProviderUnavailableError:
            raise
        except httpx2.HTTPError as exc:
            raise AuthProviderUnavailableError("JWKS endpoint unreachable") from exc

        raw_keys = payload.get("keys")
        if not isinstance(raw_keys, list) or not raw_keys:
            raise AuthProviderUnavailableError("JWKS payload contained no keys")

        parsed: list[_CachedJWK] = []
        for raw_key in raw_keys:
            if not isinstance(raw_key, dict):
                continue
            kty = raw_key.get("kty")
            use = raw_key.get("use")
            if use is not None and use != "sig":
                continue
            try:
                if kty == "EC":
                    pub = ECAlgorithm.from_jwk(json.dumps(raw_key))
                elif kty == "RSA":
                    pub = RSAAlgorithm.from_jwk(json.dumps(raw_key))
                elif kty == "OKP":
                    pub = OKPAlgorithm.from_jwk(json.dumps(raw_key))
                else:
                    continue
            except Exception:
                continue

            parsed.append(
                _CachedJWK(
                    kid=raw_key.get("kid") if isinstance(raw_key.get("kid"), str) else None,
                    kty=kty,
                    alg=raw_key.get("alg") if isinstance(raw_key.get("alg"), str) else None,
                    public_key=pub,
                )
            )

        if not parsed:
            raise AuthProviderUnavailableError("JWKS payload contained no usable signing keys")
        return parsed


class JWTVerifier:
    """Strict asymmetric JWT verifier with explicit issuer, audience, TTL, and claim checks."""

    def __init__(
        self,
        *,
        provider_name: str,
        issuer: str,
        audience: str,
        jwks_client: Httpx2JWKSClient,
        allowed_algorithms: tuple[str, ...] = ("ES256", "RS256", "EdDSA"),
        clock_skew_seconds: int = 30,
        max_ttl_seconds: int = 600,
        now_provider: Callable[[], datetime] | None = None,
    ) -> None:
        if not issuer or not issuer.strip():
            raise AuthConfigurationError("AUTH_ISSUER must be configured")
        if not audience or not audience.strip():
            raise AuthConfigurationError("AUTH_AUDIENCE must be configured")
        if not allowed_algorithms or not set(allowed_algorithms).issubset(_ASYMMETRIC_ALGORITHMS):
            raise AuthConfigurationError(
                "AUTH_ALLOWED_ALGORITHMS must be a non-empty subset of ES256, RS256, EdDSA"
            )
        if clock_skew_seconds < 0 or clock_skew_seconds > 30:
            raise AuthConfigurationError("clock_skew_seconds must be between 0 and 30")

        self.provider_name = provider_name
        self.issuer = issuer.strip()
        self.audience = audience.strip()
        self.jwks_client = jwks_client
        self.allowed_algorithms = tuple(allowed_algorithms)
        self.clock_skew_seconds = clock_skew_seconds
        self.max_ttl_seconds = max_ttl_seconds
        self._now_provider = now_provider or (lambda: datetime.now(UTC))

    async def verify(self, token: str) -> VerifiedClaims:
        if not isinstance(token, str) or not token or len(token.encode("utf-8")) > MAX_JWT_BYTES:
            raise InvalidTokenError("Invalid or oversized bearer token")
        if token.count(".") != 2:
            raise InvalidTokenError("Malformed JWT structure")

        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise InvalidTokenError("Malformed JWT header") from exc

        if any(param in header for param in _FORBIDDEN_HEADER_PARAMS):
            raise InvalidTokenError("Untrusted JWT header parameter")

        alg = header.get("alg")
        if not isinstance(alg, str) or alg not in self.allowed_algorithms:
            raise InvalidTokenError("Unsupported JWT algorithm")

        kid = header.get("kid")
        if kid is not None and (not isinstance(kid, str) or not kid.strip()):
            raise InvalidTokenError("Invalid JWT kid header")

        public_key = await self.jwks_client.get_signing_key(kid=kid, alg=alg)

        try:
            payload = jwt.decode(
                token,
                key=public_key,
                algorithms=[alg],
                issuer=self.issuer,
                audience=self.audience,
                leeway=timedelta(seconds=self.clock_skew_seconds),
                options={
                    "require": ["exp", "iss", "aud", "sub", "iat"],
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_nbf": True,
                    "verify_iat": True,
                    "verify_iss": True,
                    "verify_aud": True,
                },
            )
        except jwt.PyJWTError as exc:
            raise InvalidTokenError("Invalid or expired bearer token") from exc

        return self._extract_verified_claims(payload, algorithm=alg)

    def _extract_verified_claims(self, payload: dict[str, Any], *, algorithm: str) -> VerifiedClaims:
        subject = payload.get("sub")
        if not isinstance(subject, str) or not subject.strip():
            raise InvalidTokenError("Missing or invalid sub claim")

        # Never fall back from session_id to jti (AR-07).
        session_id = payload.get("session_id")
        if not isinstance(session_id, str) or not session_id.strip():
            raise InvalidTokenError("Missing or invalid session_id claim")

        email = payload.get("email")
        if not isinstance(email, str) or not email.strip():
            raise InvalidTokenError("Missing or invalid email claim")

        iat_raw = payload.get("iat")
        exp_raw = payload.get("exp")
        if not isinstance(iat_raw, (int, float)) or not isinstance(exp_raw, (int, float)):
            raise InvalidTokenError("Invalid iat or exp claim")

        now_ts = self._now_provider().timestamp()
        if iat_raw > now_ts + self.clock_skew_seconds:
            raise InvalidTokenError("Token iat is in the future")
        if exp_raw <= iat_raw:
            raise InvalidTokenError("Token exp must be after iat")
        if (exp_raw - iat_raw) > (self.max_ttl_seconds + self.clock_skew_seconds):
            raise InvalidTokenError("Token lifetime exceeds maximum allowed TTL")

        # Authoritative email verification may ONLY come from server-controlled app_metadata
        # (never user_metadata, aal, or amr). If absent, callers must query fetch_verified_user_state().
        app_meta = payload.get("app_metadata")
        email_verified: bool | None = None
        if isinstance(app_meta, dict) and isinstance(app_meta.get("email_verified"), bool):
            email_verified = app_meta["email_verified"]

        user_meta = payload.get("user_metadata")
        full_name: str | None = None
        if isinstance(user_meta, dict) and isinstance(user_meta.get("full_name"), str):
            trimmed = user_meta["full_name"].strip()
            full_name = trimmed or None

        session_created_at: datetime | None = None
        raw_session_created = payload.get("session_created_at")
        if isinstance(raw_session_created, (int, float)):
            session_created_at = datetime.fromtimestamp(raw_session_created, tz=UTC)
        elif isinstance(raw_session_created, str) and raw_session_created.strip():
            try:
                parsed_dt = datetime.fromisoformat(raw_session_created.replace("Z", "+00:00"))
                session_created_at = (
                    parsed_dt.astimezone(UTC) if parsed_dt.tzinfo else parsed_dt.replace(tzinfo=UTC)
                )
            except ValueError as exc:
                raise InvalidTokenError("Invalid session_created_at claim") from exc

        return VerifiedClaims(
            provider=self.provider_name,
            subject=subject.strip(),
            session_id=session_id.strip(),
            email=email.strip().lower(),
            email_verified=email_verified,
            full_name=full_name,
            issued_at=datetime.fromtimestamp(iat_raw, tz=UTC),
            expires_at=datetime.fromtimestamp(exp_raw, tz=UTC),
            session_created_at=session_created_at,
            algorithm=algorithm,
        )
