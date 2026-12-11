import asyncio
import json
from datetime import UTC, datetime, timedelta

import httpx2
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa

from app.auth.jwt_verifier import MAX_JWT_BYTES, Httpx2JWKSClient, JWTVerifier
from app.auth.provider import InvalidTokenError

ISSUER = "https://example.supabase.co/auth/v1"
AUDIENCE = "authenticated"
JWKS_URL = f"{ISSUER}/.well-known/jwks.json"


def _build_verifier_with_jwk(
    jwk_dict: dict,
    *,
    allowed_algorithms: tuple[str, ...] = ("ES256", "RS256", "EdDSA"),
    clock_skew_seconds: int = 30,
    max_ttl_seconds: int = 600,
) -> JWTVerifier:
    transport = httpx2.MockTransport(
        lambda req: httpx2.Response(200, json={"keys": [jwk_dict]})
    )
    jwks_client = Httpx2JWKSClient(
        JWKS_URL,
        cache_ttl_seconds=300,
        refresh_cooldown_seconds=0,
        transport=transport,
    )
    return JWTVerifier(
        provider_name="supabase",
        issuer=ISSUER,
        audience=AUDIENCE,
        jwks_client=jwks_client,
        allowed_algorithms=allowed_algorithms,
        clock_skew_seconds=clock_skew_seconds,
        max_ttl_seconds=max_ttl_seconds,
    )


def _base_payload(*, offset_sec: int = 0, ttl_sec: int = 600) -> dict:
    now = datetime.now(UTC) + timedelta(seconds=offset_sec)
    return {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": "11111111-1111-1111-1111-111111111111",
        "session_id": "22222222-2222-2222-2222-222222222222",
        "email": "User@Example.com",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl_sec)).timestamp()),
    }


def test_valid_asymmetric_tokens_es256_rs256_eddsa() -> None:
    async def _run() -> None:
        ec_priv = ec.generate_private_key(ec.SECP256R1())
        ec_jwk = {**json.loads(jwt.algorithms.ECAlgorithm.to_jwk(ec_priv.public_key())), "kid": "ec-1", "use": "sig", "alg": "ES256"}
        ec_verifier = _build_verifier_with_jwk(ec_jwk)
        ec_tok = jwt.encode(_base_payload(), ec_priv, algorithm="ES256", headers={"kid": "ec-1"})
        claims = await ec_verifier.verify(ec_tok)
        assert claims.algorithm == "ES256"
        assert claims.email == "user@example.com"
        assert claims.email_verified is None

        rsa_priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        rsa_jwk = {**json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(rsa_priv.public_key())), "kid": "rsa-1", "use": "sig", "alg": "RS256"}
        rsa_verifier = _build_verifier_with_jwk(rsa_jwk)
        rsa_tok = jwt.encode(_base_payload(), rsa_priv, algorithm="RS256", headers={"kid": "rsa-1"})
        assert (await rsa_verifier.verify(rsa_tok)).algorithm == "RS256"

        ed_priv = ed25519.Ed25519PrivateKey.generate()
        ed_jwk = {**json.loads(jwt.algorithms.OKPAlgorithm.to_jwk(ed_priv.public_key())), "kid": "ed-1", "use": "sig", "alg": "EdDSA"}
        ed_verifier = _build_verifier_with_jwk(ed_jwk)
        ed_tok = jwt.encode(_base_payload(), ed_priv, algorithm="EdDSA", headers={"kid": "ed-1"})
        assert (await ed_verifier.verify(ed_tok)).algorithm == "EdDSA"

    asyncio.run(_run())


def test_rejects_expired_and_not_yet_valid_tokens() -> None:
    async def _run() -> None:
        priv = ec.generate_private_key(ec.SECP256R1())
        jwk = {**json.loads(jwt.algorithms.ECAlgorithm.to_jwk(priv.public_key())), "kid": "k1", "use": "sig"}
        verifier = _build_verifier_with_jwk(jwk, clock_skew_seconds=30)

        expired = jwt.encode(_base_payload(offset_sec=-700, ttl_sec=600), priv, algorithm="ES256", headers={"kid": "k1"})
        with pytest.raises(InvalidTokenError):
            await verifier.verify(expired)

        future_nbf = _base_payload()
        future_nbf["nbf"] = int((datetime.now(UTC) + timedelta(seconds=120)).timestamp())
        nbf_tok = jwt.encode(future_nbf, priv, algorithm="ES256", headers={"kid": "k1"})
        with pytest.raises(InvalidTokenError):
            await verifier.verify(nbf_tok)

    asyncio.run(_run())


def test_rejects_invalid_signature_wrong_issuer_and_audience() -> None:
    async def _run() -> None:
        priv = ec.generate_private_key(ec.SECP256R1())
        other_priv = ec.generate_private_key(ec.SECP256R1())
        jwk = {**json.loads(jwt.algorithms.ECAlgorithm.to_jwk(priv.public_key())), "kid": "k1", "use": "sig"}
        verifier = _build_verifier_with_jwk(jwk)

        bad_sig = jwt.encode(_base_payload(), other_priv, algorithm="ES256", headers={"kid": "k1"})
        with pytest.raises(InvalidTokenError):
            await verifier.verify(bad_sig)

        bad_iss = jwt.encode({**_base_payload(), "iss": "https://evil.example/auth/v1"}, priv, algorithm="ES256", headers={"kid": "k1"})
        with pytest.raises(InvalidTokenError):
            await verifier.verify(bad_iss)

        bad_aud = jwt.encode({**_base_payload(), "aud": "anon"}, priv, algorithm="ES256", headers={"kid": "k1"})
        with pytest.raises(InvalidTokenError):
            await verifier.verify(bad_aud)

    asyncio.run(_run())


def test_rejects_missing_claims_and_no_jti_fallback() -> None:
    async def _run() -> None:
        priv = ec.generate_private_key(ec.SECP256R1())
        jwk = {**json.loads(jwt.algorithms.ECAlgorithm.to_jwk(priv.public_key())), "kid": "k1", "use": "sig"}
        verifier = _build_verifier_with_jwk(jwk)

        for required_claim in ("sub", "session_id", "email", "exp", "iat"):
            payload = _base_payload()
            del payload[required_claim]
            if required_claim == "session_id":
                payload["jti"] = "should-not-fallback-to-jti"
            tok = jwt.encode(payload, priv, algorithm="ES256", headers={"kid": "k1"})
            with pytest.raises(InvalidTokenError):
                await verifier.verify(tok)

        blank_sub = jwt.encode({**_base_payload(), "sub": "   "}, priv, algorithm="ES256", headers={"kid": "k1"})
        with pytest.raises(InvalidTokenError):
            await verifier.verify(blank_sub)

        blank_sid = jwt.encode({**_base_payload(), "session_id": ""}, priv, algorithm="ES256", headers={"kid": "k1"})
        with pytest.raises(InvalidTokenError):
            await verifier.verify(blank_sid)

    asyncio.run(_run())


def test_rejects_unsupported_unsigned_symmetric_and_key_mismatch() -> None:
    async def _run() -> None:
        priv = ec.generate_private_key(ec.SECP256R1())
        jwk = {**json.loads(jwt.algorithms.ECAlgorithm.to_jwk(priv.public_key())), "kid": "k1", "use": "sig"}
        verifier = _build_verifier_with_jwk(jwk, allowed_algorithms=("ES256",))

        none_tok = jwt.encode(_base_payload(), None, algorithm=None)
        with pytest.raises(InvalidTokenError):
            await verifier.verify(none_tok)

        hs_tok = jwt.encode(_base_payload(), "secret-key-should-fail-at-least-32-bytes", algorithm="HS256", headers={"kid": "k1"})
        with pytest.raises(InvalidTokenError):
            await verifier.verify(hs_tok)

        rsa_priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        rs_tok = jwt.encode(_base_payload(), rsa_priv, algorithm="RS256", headers={"kid": "k1"})
        with pytest.raises(InvalidTokenError):
            await verifier.verify(rs_tok)

        both_verifier = _build_verifier_with_jwk(jwk, allowed_algorithms=("ES256", "RS256"))
        with pytest.raises(InvalidTokenError):
            await both_verifier.verify(rs_tok)

    asyncio.run(_run())


def test_rejects_malformed_oversized_future_iat_excess_ttl_and_header_urls() -> None:
    async def _run() -> None:
        priv = ec.generate_private_key(ec.SECP256R1())
        jwk = {**json.loads(jwt.algorithms.ECAlgorithm.to_jwk(priv.public_key())), "kid": "k1", "use": "sig"}
        verifier = _build_verifier_with_jwk(jwk)

        with pytest.raises(InvalidTokenError):
            await verifier.verify("not.a.jwt.with.extra")
        with pytest.raises(InvalidTokenError):
            await verifier.verify("a" * (MAX_JWT_BYTES + 1))

        future_iat = jwt.encode(_base_payload(offset_sec=120, ttl_sec=600), priv, algorithm="ES256", headers={"kid": "k1"})
        with pytest.raises(InvalidTokenError):
            await verifier.verify(future_iat)

        excess_ttl = jwt.encode(_base_payload(ttl_sec=3600), priv, algorithm="ES256", headers={"kid": "k1"})
        with pytest.raises(InvalidTokenError):
            await verifier.verify(excess_ttl)

        for forbidden_header in ("jku", "x5u", "jwk", "crit"):
            tok = jwt.encode(
                _base_payload(),
                priv,
                algorithm="ES256",
                headers={"kid": "k1", forbidden_header: ["exp"] if forbidden_header == "crit" else "https://attacker.example/jwks.json"},
            )
            with pytest.raises(InvalidTokenError):
                await verifier.verify(tok)

        no_kid_tok = jwt.encode(_base_payload(), priv, algorithm="ES256")
        with pytest.raises(InvalidTokenError):
            await verifier.verify(no_kid_tok)

        # 610s lifetime rejected even with 30s clock skew (IR-06)
        over_600_tok = jwt.encode(_base_payload(ttl_sec=610), priv, algorithm="ES256", headers={"kid": "k1"})
        with pytest.raises(InvalidTokenError):
            await verifier.verify(over_600_tok)

    asyncio.run(_run())


def test_rejects_non_uuid_and_invalid_timestamp_claims() -> None:
    async def _run() -> None:
        priv = ec.generate_private_key(ec.SECP256R1())
        jwk = {**json.loads(jwt.algorithms.ECAlgorithm.to_jwk(priv.public_key())), "kid": "k1", "use": "sig"}
        verifier = _build_verifier_with_jwk(jwk)

        bad_sub = jwt.encode({**_base_payload(), "sub": "not-a-uuid"}, priv, algorithm="ES256", headers={"kid": "k1"})
        with pytest.raises(InvalidTokenError):
            await verifier.verify(bad_sub)

        bad_sid = jwt.encode({**_base_payload(), "session_id": "not-a-uuid"}, priv, algorithm="ES256", headers={"kid": "k1"})
        with pytest.raises(InvalidTokenError):
            await verifier.verify(bad_sid)

        # Boolean or out-of-range iat/nbf/exp rejected cleanly
        bool_nbf = jwt.encode({**_base_payload(), "nbf": True}, priv, algorithm="ES256", headers={"kid": "k1"})
        with pytest.raises(InvalidTokenError):
            await verifier.verify(bool_nbf)

        huge_nbf = jwt.encode({**_base_payload(), "nbf": 1e20}, priv, algorithm="ES256", headers={"kid": "k1"})
        with pytest.raises(InvalidTokenError):
            await verifier.verify(huge_nbf)

        # Non-finite iat rejected via direct _extract_verified_claims boundary
        with pytest.raises(InvalidTokenError):
            verifier._extract_verified_claims({**_base_payload(), "iat": float("nan")}, algorithm="ES256")

    asyncio.run(_run())


def test_ignores_client_controlled_email_verified_and_aal() -> None:
    async def _run() -> None:
        priv = ec.generate_private_key(ec.SECP256R1())
        jwk = {**json.loads(jwt.algorithms.ECAlgorithm.to_jwk(priv.public_key())), "kid": "k1", "use": "sig"}
        verifier = _build_verifier_with_jwk(jwk)

        payload = {
            **_base_payload(),
            "aal": "aal2",
            "user_metadata": {"email_verified": True, "full_name": "Client Name"},
        }
        tok = jwt.encode(payload, priv, algorithm="ES256", headers={"kid": "k1"})
        claims = await verifier.verify(tok)
        assert claims.email_verified is None
        assert claims.full_name == "Client Name"

    asyncio.run(_run())
