import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import httpx2
import jwt
from cryptography.hazmat.primitives.asymmetric import ec

from app.auth.jwt_verifier import Httpx2JWKSClient, JWTVerifier
from app.auth.provider import (
    AuthConfigurationError,
    InvalidTokenError,
    VerifiedClaims,
    VerifiedUserState,
)

_ALLOWED_LOCAL_TEST_ENVS = frozenset({"development", "test"})
LOCAL_TEST_ISSUER = "https://local-test.sanmitra.internal/auth/v1"
LOCAL_TEST_AUDIENCE = "sanmitra-local-test"
LOCAL_TEST_JWKS_URL = f"{LOCAL_TEST_ISSUER}/.well-known/jwks.json"


class LocalTestAuthProvider:
    """
    Isolated ephemeral ES256 AuthProvider for local development and tests only.
    Strictly prohibited in production, staging, or unset/unrecognized environments.
    """

    def __init__(
        self,
        *,
        environment: str,
        issuer: str = LOCAL_TEST_ISSUER,
        audience: str = LOCAL_TEST_AUDIENCE,
        clock_skew_seconds: int = 30,
        max_ttl_seconds: int = 600,
    ) -> None:
        normalized_env = (environment or "").strip().lower()
        if normalized_env not in _ALLOWED_LOCAL_TEST_ENVS:
            raise AuthConfigurationError(
                "LocalTestAuthProvider is strictly limited to 'development' or 'test' environments"
            )

        self.issuer = issuer
        self.audience = audience
        self._keys: dict[str, ec.EllipticCurvePrivateKey] = {}
        self._active_kid = f"local-test-{uuid.uuid4().hex[:8]}"
        # ES256 (RFC 7518) requires P-256 (SECP256R1); dev/test-only provider.
        # nosemgrep: python.cryptography.security.insufficient-ec-key-size.insufficient-ec-key-size
        self._keys[self._active_kid] = ec.generate_private_key(ec.SECP256R1())
        self._users: dict[str, VerifiedUserState] = {}
        self.revoked_calls: list[tuple[str, str]] = []

        def _jwks_handler(request: httpx2.Request) -> httpx2.Response:
            jwks_keys = []
            for kid, priv in self._keys.items():
                jwk_dict = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(priv.public_key()))
                jwk_dict["kid"] = kid
                jwk_dict["use"] = "sig"
                jwk_dict["alg"] = "ES256"
                jwks_keys.append(jwk_dict)
            return httpx2.Response(200, json={"keys": jwks_keys})

        self._jwks_client = Httpx2JWKSClient(
            LOCAL_TEST_JWKS_URL,
            cache_ttl_seconds=300,
            refresh_cooldown_seconds=0,
            transport=httpx2.MockTransport(_jwks_handler),
        )
        self._verifier = JWTVerifier(
            provider_name="local_test",
            issuer=self.issuer,
            audience=self.audience,
            jwks_client=self._jwks_client,
            allowed_algorithms=("ES256",),
            clock_skew_seconds=clock_skew_seconds,
            max_ttl_seconds=max_ttl_seconds,
        )

    def rotate_signing_key(self) -> str:
        """Generate a new ephemeral ES256 keypair in memory while keeping prior keys for grace period."""
        new_kid = f"local-test-{uuid.uuid4().hex[:8]}"
        # ES256 (RFC 7518) requires P-256 (SECP256R1); dev/test-only provider.
        # nosemgrep: python.cryptography.security.insufficient-ec-key-size.insufficient-ec-key-size
        self._keys[new_kid] = ec.generate_private_key(ec.SECP256R1())
        self._active_kid = new_kid
        return new_kid

    def mint_test_token(
        self,
        *,
        subject: str = "11111111-1111-1111-1111-111111111111",
        session_id: str = "22222222-2222-2222-2222-222222222222",
        email: str = "founder@example.com",
        email_confirmed: bool = True,
        full_name: str | None = "Test User",
        ttl_seconds: int = 600,
        issued_at: datetime | None = None,
        not_before: datetime | None = None,
        extra_claims: dict[str, Any] | None = None,
    ) -> str:
        now = issued_at or datetime.now(UTC)
        exp = now + timedelta(seconds=ttl_seconds)
        self._users[subject] = VerifiedUserState(
            provider="local_test",
            subject=subject,
            email=email.lower(),
            email_confirmed=email_confirmed,
            email_confirmed_at=now if email_confirmed else None,
            full_name=full_name,
            last_sign_in_at=now,
        )
        payload: dict[str, Any] = {
            "iss": self.issuer,
            "aud": self.audience,
            "sub": subject,
            "session_id": session_id,
            "email": email,
            "iat": int(now.timestamp()),
            "exp": int(exp.timestamp()),
            "session_created_at": int(now.timestamp()),
            "app_metadata": {"email_verified": email_confirmed},
            "user_metadata": {"full_name": full_name} if full_name else {},
        }
        if not_before is not None:
            payload["nbf"] = int(not_before.timestamp())
        if extra_claims:
            payload.update(extra_claims)
        return jwt.encode(
            payload,
            self._keys[self._active_kid],
            algorithm="ES256",
            headers={"kid": self._active_kid},
        )

    async def verify_access_token(self, token: str) -> VerifiedClaims:
        return await self._verifier.verify(token)

    async def fetch_verified_user_state(self, access_token: str) -> VerifiedUserState:
        claims = await self.verify_access_token(access_token)
        state = self._users.get(claims.subject)
        if state is None or state.subject != claims.subject:
            raise InvalidTokenError("Unknown or mismatched test user")
        return state

    async def revoke_provider_session(
        self,
        access_token: str,
        *,
        scope: Literal["local", "global"] = "local",
    ) -> bool:
        claims = await self.verify_access_token(access_token)
        self.revoked_calls.append((claims.session_id, scope))
        return True

    async def aclose(self) -> None:
        await self._jwks_client.aclose()
