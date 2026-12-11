import asyncio
import json
from datetime import UTC, datetime, timedelta

import httpx2
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from app.auth.jwt_verifier import Httpx2JWKSClient
from app.auth.provider import AuthConfigurationError, AuthProviderUnavailableError, InvalidTokenError
from app.auth.supabase_provider import SupabaseAuthProvider

ISSUER = "https://proj.supabase.co/auth/v1"
JWKS_URL = f"{ISSUER}/.well-known/jwks.json"


def _make_jwk(priv: ec.EllipticCurvePrivateKey, kid: str) -> dict:
    return {**json.loads(jwt.algorithms.ECAlgorithm.to_jwk(priv.public_key())), "kid": kid, "use": "sig", "alg": "ES256"}


def _make_token(priv: ec.EllipticCurvePrivateKey, kid: str) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "iss": ISSUER,
            "aud": "authenticated",
            "sub": "11111111-1111-1111-1111-111111111111",
            "session_id": "22222222-2222-2222-2222-222222222222",
            "email": "user@example.com",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(seconds=600)).timestamp()),
        },
        priv,
        algorithm="ES256",
        headers={"kid": kid},
    )


def test_jwks_cache_hit_expiry_rotation_and_cooldown() -> None:
    async def _run() -> None:
        priv1 = ec.generate_private_key(ec.SECP256R1())
        priv2 = ec.generate_private_key(ec.SECP256R1())
        keys = [_make_jwk(priv1, "kid-1")]
        calls = 0
        clock_now = 1000.0

        def handler(request: httpx2.Request) -> httpx2.Response:
            nonlocal calls
            calls += 1
            return httpx2.Response(200, json={"keys": keys})

        client = Httpx2JWKSClient(
            JWKS_URL,
            cache_ttl_seconds=300,
            refresh_cooldown_seconds=10,
            transport=httpx2.MockTransport(handler),
            clock=lambda: clock_now,
        )

        assert await client.get_signing_key(kid="kid-1", alg="ES256") is not None
        assert calls == 1

        clock_now += 5.0
        assert await client.get_signing_key(kid="kid-1", alg="ES256") is not None
        assert calls == 1

        # Unknown kid within 10s cooldown -> rejected without hitting network
        with pytest.raises(InvalidTokenError):
            await client.get_signing_key(kid="kid-2", alg="ES256")
        assert calls == 1

        keys.append(_make_jwk(priv2, "kid-2"))
        clock_now += 15.0
        assert await client.get_signing_key(kid="kid-2", alg="ES256") is not None
        assert calls == 2

        clock_now += 305.0
        assert await client.get_signing_key(kid="kid-2", alg="ES256") is not None
        assert calls == 3

    asyncio.run(_run())


def test_jwks_concurrent_refresh_runs_once() -> None:
    async def _run() -> None:
        priv = ec.generate_private_key(ec.SECP256R1())
        jwk = _make_jwk(priv, "kid-1")
        calls = 0

        async def handler(request: httpx2.Request) -> httpx2.Response:
            nonlocal calls
            calls += 1
            await asyncio.sleep(0.02)
            return httpx2.Response(200, json={"keys": [jwk]})

        client = Httpx2JWKSClient(
            JWKS_URL,
            transport=httpx2.MockTransport(handler),
        )
        results = await asyncio.gather(*[client.get_signing_key(kid="kid-1", alg="ES256") for _ in range(10)])
        assert len(results) == 10
        assert calls == 1

    asyncio.run(_run())


def test_jwks_rejects_outage_invalid_oversized_redirect_and_non_https() -> None:
    async def _run() -> None:
        with pytest.raises(AuthConfigurationError):
            Httpx2JWKSClient("http://insecure.example/jwks.json")

        outage = Httpx2JWKSClient(
            JWKS_URL,
            transport=httpx2.MockTransport(lambda req: httpx2.Response(503)),
        )
        with pytest.raises(AuthProviderUnavailableError):
            await outage.get_signing_key(kid="k1", alg="ES256")

        def net_fail(req: httpx2.Request) -> httpx2.Response:
            raise httpx2.ConnectError("network down", request=req)

        conn_err = Httpx2JWKSClient(JWKS_URL, transport=httpx2.MockTransport(net_fail))
        with pytest.raises(AuthProviderUnavailableError):
            await conn_err.get_signing_key(kid="k1", alg="ES256")

        bad_json = Httpx2JWKSClient(
            JWKS_URL,
            transport=httpx2.MockTransport(lambda req: httpx2.Response(200, content=b"{not-json")),
        )
        with pytest.raises(AuthProviderUnavailableError):
            await bad_json.get_signing_key(kid="k1", alg="ES256")

        empty_keys = Httpx2JWKSClient(
            JWKS_URL,
            transport=httpx2.MockTransport(lambda req: httpx2.Response(200, json={"keys": []})),
        )
        with pytest.raises(AuthProviderUnavailableError):
            await empty_keys.get_signing_key(kid="k1", alg="ES256")

        oversized = Httpx2JWKSClient(
            JWKS_URL,
            max_bytes=128,
            transport=httpx2.MockTransport(lambda req: httpx2.Response(200, content=b"x" * 512)),
        )
        with pytest.raises(AuthProviderUnavailableError):
            await oversized.get_signing_key(kid="k1", alg="ES256")

        redirected = Httpx2JWKSClient(
            JWKS_URL,
            transport=httpx2.MockTransport(
                lambda req: httpx2.Response(302, headers={"Location": "https://other.example/jwks.json"})
            ),
        )
        with pytest.raises(AuthProviderUnavailableError):
            await redirected.get_signing_key(kid="k1", alg="ES256")

    asyncio.run(_run())


def test_supabase_provider_user_state_and_logout() -> None:
    async def _run() -> None:
        priv = ec.generate_private_key(ec.SECP256R1())
        jwk = _make_jwk(priv, "k1")

        def handler(request: httpx2.Request) -> httpx2.Response:
            if request.url.path.endswith("/.well-known/jwks.json"):
                return httpx2.Response(200, json={"keys": [jwk]})
            if request.url.path.endswith("/user"):
                return httpx2.Response(
                    200,
                    json={
                        "id": "11111111-1111-1111-1111-111111111111",
                        "email": "User@Example.com",
                        "email_confirmed_at": "2026-12-11T10:00:00Z",
                        "last_sign_in_at": "2026-12-11T10:05:00Z",
                        "user_metadata": {"full_name": "Founder"},
                    },
                )
            if request.url.path.endswith("/logout"):
                return httpx2.Response(204)
            return httpx2.Response(404)

        provider = SupabaseAuthProvider(issuer=ISSUER, transport=httpx2.MockTransport(handler))
        tok = _make_token(priv, "k1")
        claims = await provider.verify_access_token(tok)
        assert claims.provider == "supabase"

        user_state = await provider.fetch_verified_user_state(tok)
        assert user_state.email_confirmed is True
        assert user_state.email == "user@example.com"
        assert await provider.revoke_provider_session(tok, scope="global") is True

    asyncio.run(_run())
