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


def test_jwks_outage_backoff_and_no_expired_key_fallback() -> None:
    async def _run() -> None:
        priv = ec.generate_private_key(ec.SECP256R1())
        jwk = _make_jwk(priv, "kid-1")
        calls = 0
        fail_now = False
        clock_now = 1000.0

        def handler(request: httpx2.Request) -> httpx2.Response:
            nonlocal calls
            calls += 1
            if fail_now:
                return httpx2.Response(503)
            return httpx2.Response(200, json={"keys": [jwk]})

        client = Httpx2JWKSClient(
            JWKS_URL,
            cache_ttl_seconds=60,
            refresh_cooldown_seconds=15,
            transport=httpx2.MockTransport(handler),
            clock=lambda: clock_now,
        )

        # Warm cache
        assert await client.get_signing_key(kid="kid-1", alg="ES256") is not None
        assert calls == 1

        # Expire cache and trigger outage
        clock_now += 70.0
        fail_now = True
        with pytest.raises(AuthProviderUnavailableError):
            await client.get_signing_key(kid="kid-1", alg="ES256")
        assert calls == 2

        # Sequential & concurrent requests within backoff window do NOT hit network or use expired key
        with pytest.raises(AuthProviderUnavailableError):
            await client.get_signing_key(kid="kid-1", alg="ES256")
        results = await asyncio.gather(
            *[client.get_signing_key(kid="kid-1", alg="ES256") for _ in range(5)],
            return_exceptions=True,
        )
        assert all(isinstance(r, AuthProviderUnavailableError) for r in results)
        assert calls == 2

    asyncio.run(_run())


def test_jwks_rejects_duplicate_private_weak_and_wrong_curve_keys() -> None:
    async def _run() -> None:
        from cryptography.hazmat.primitives.asymmetric import rsa

        priv = ec.generate_private_key(ec.SECP256R1())
        jwk = _make_jwk(priv, "dup-kid")

        dup_client = Httpx2JWKSClient(
            JWKS_URL,
            transport=httpx2.MockTransport(lambda req: httpx2.Response(200, json={"keys": [jwk, jwk]})),
        )
        with pytest.raises(AuthProviderUnavailableError):
            await dup_client.get_signing_key(kid="dup-kid", alg="ES256")

        priv_leak = {**jwk, "d": "secret-private-scalar"}
        leak_client = Httpx2JWKSClient(
            JWKS_URL,
            transport=httpx2.MockTransport(lambda req: httpx2.Response(200, json={"keys": [priv_leak]})),
        )
        with pytest.raises(AuthProviderUnavailableError):
            await leak_client.get_signing_key(kid="dup-kid", alg="ES256")

        p384_priv = ec.generate_private_key(ec.SECP384R1())
        p384_jwk = {**json.loads(jwt.algorithms.ECAlgorithm.to_jwk(p384_priv.public_key())), "kid": "p384", "use": "sig"}
        p384_client = Httpx2JWKSClient(
            JWKS_URL,
            transport=httpx2.MockTransport(lambda req: httpx2.Response(200, json={"keys": [p384_jwk]})),
        )
        with pytest.raises(AuthProviderUnavailableError):
            await p384_client.get_signing_key(kid="p384", alg="ES256")

        weak_rsa = rsa.generate_private_key(public_exponent=65537, key_size=1024)
        weak_jwk = {**json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(weak_rsa.public_key())), "kid": "weak-rsa", "use": "sig"}
        rsa_client = Httpx2JWKSClient(
            JWKS_URL,
            transport=httpx2.MockTransport(lambda req: httpx2.Response(200, json={"keys": [weak_jwk]})),
        )
        with pytest.raises(AuthProviderUnavailableError):
            await rsa_client.get_signing_key(kid="weak-rsa", alg="RS256")

    asyncio.run(_run())


def test_http_transport_rejects_compressed_bad_length_slow_stream_and_origin_mismatch() -> None:
    async def _run() -> None:
        compressed = Httpx2JWKSClient(
            JWKS_URL,
            transport=httpx2.MockTransport(
                lambda req: httpx2.Response(200, headers={"Content-Encoding": "gzip"}, content=b"{}")
            ),
        )
        with pytest.raises(AuthProviderUnavailableError):
            await compressed.get_signing_key(kid="k1", alg="ES256")

        bad_len = Httpx2JWKSClient(
            JWKS_URL,
            transport=httpx2.MockTransport(
                lambda req: httpx2.Response(200, headers={"Content-Length": "abc"}, content=b"{}")
            ),
        )
        with pytest.raises(AuthProviderUnavailableError):
            await bad_len.get_signing_key(kid="k1", alg="ES256")

        class _SlowStream(httpx2.AsyncByteStream):
            async def __aiter__(self):
                await asyncio.sleep(0.2)
                yield b'{"keys": []}'

        slow_client = Httpx2JWKSClient(
            JWKS_URL,
            timeout_seconds=0.05,
            transport=httpx2.MockTransport(lambda req: httpx2.Response(200, stream=_SlowStream())),
        )
        with pytest.raises(AuthProviderUnavailableError):
            await slow_client.get_signing_key(kid="k1", alg="ES256")

        with pytest.raises(AuthConfigurationError):
            SupabaseAuthProvider(issuer=ISSUER, jwks_url="https://evil.example/.well-known/jwks.json")

        # Subject mismatch and apikey header check
        priv = ec.generate_private_key(ec.SECP256R1())
        jwk = _make_jwk(priv, "k1")
        seen_headers: dict[str, str] = {}

        def handler(request: httpx2.Request) -> httpx2.Response:
            seen_headers.update(dict(request.headers))
            if request.url.path.endswith("/user"):
                return httpx2.Response(200, json={"id": "99999999-9999-9999-9999-999999999999", "email": "a@b.com"})
            return httpx2.Response(200, json={"keys": [jwk]})

        provider = SupabaseAuthProvider(
            issuer=ISSUER,
            publishable_key="sb-pub-key",
            transport=httpx2.MockTransport(handler),
        )
        tok = _make_token(priv, "k1")
        with pytest.raises(InvalidTokenError):
            await provider.fetch_verified_user_state(tok)
        assert seen_headers.get("apikey") == "sb-pub-key"
        assert seen_headers.get("accept-encoding") == "identity"

        # Invalid/forged token fails before trusting /user
        with pytest.raises(InvalidTokenError):
            await provider.fetch_verified_user_state("forged.token.value")

    asyncio.run(_run())


def test_email_confirmation_rejects_confirmed_at_fallback_and_malformed_dates() -> None:
    async def _run() -> None:
        priv = ec.generate_private_key(ec.SECP256R1())
        jwk = _make_jwk(priv, "k1")
        tok = _make_token(priv, "k1")
        user_payload: dict = {}

        def handler(request: httpx2.Request) -> httpx2.Response:
            if request.url.path.endswith("/user"):
                return httpx2.Response(200, json=user_payload)
            return httpx2.Response(200, json={"keys": [jwk]})

        provider = SupabaseAuthProvider(issuer=ISSUER, transport=httpx2.MockTransport(handler))

        # 1. confirmed_at present, email_confirmed_at missing -> NOT email confirmed (FR-01)
        user_payload = {
            "id": "11111111-1111-1111-1111-111111111111",
            "email": "user@example.com",
            "confirmed_at": "2026-12-11T10:00:00Z",
        }
        state = await provider.fetch_verified_user_state(tok)
        assert state.email_confirmed is False
        assert state.email_confirmed_at is None

        # 2. null email_confirmed_at -> NOT email confirmed
        user_payload = {
            "id": "11111111-1111-1111-1111-111111111111",
            "email": "user@example.com",
            "email_confirmed_at": None,
        }
        assert (await provider.fetch_verified_user_state(tok)).email_confirmed is False

        # 3. malformed email_confirmed_at -> NOT email confirmed
        user_payload = {
            "id": "11111111-1111-1111-1111-111111111111",
            "email": "user@example.com",
            "email_confirmed_at": "not-a-timestamp",
        }
        assert (await provider.fetch_verified_user_state(tok)).email_confirmed is False

    asyncio.run(_run())


def test_logout_enforces_bounded_streaming_timeout_and_compression_checks() -> None:
    async def _run() -> None:
        priv = ec.generate_private_key(ec.SECP256R1())
        tok = _make_token(priv, "k1")

        # Oversized logout body -> False
        oversized = SupabaseAuthProvider(
            issuer=ISSUER,
            max_bytes=64,
            transport=httpx2.MockTransport(lambda req: httpx2.Response(204, content=b"x" * 256)),
        )
        assert await oversized.revoke_provider_session(tok) is False

        # Compressed logout response -> False
        compressed = SupabaseAuthProvider(
            issuer=ISSUER,
            transport=httpx2.MockTransport(
                lambda req: httpx2.Response(200, headers={"Content-Encoding": "gzip"}, content=b"{}")
            ),
        )
        assert await compressed.revoke_provider_session(tok) is False

        # Slow/delayed logout stream -> False
        class _SlowLogout(httpx2.AsyncByteStream):
            async def __aiter__(self):
                await asyncio.sleep(0.2)
                yield b"{}"

        delayed = SupabaseAuthProvider(
            issuer=ISSUER,
            timeout_seconds=0.05,
            transport=httpx2.MockTransport(lambda req: httpx2.Response(200, stream=_SlowLogout())),
        )
        assert await delayed.revoke_provider_session(tok) is False

        # Unsuccessful 500 or redirect -> False
        err_500 = SupabaseAuthProvider(
            issuer=ISSUER,
            transport=httpx2.MockTransport(lambda req: httpx2.Response(500)),
        )
        assert await err_500.revoke_provider_session(tok) is False

    asyncio.run(_run())
