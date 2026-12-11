import asyncio
import json
import logging

import httpx2
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.auth.dependencies import get_auth_provider, get_verified_claims
from app.auth.local_test_provider import LocalTestAuthProvider
from app.auth.provider import AuthConfigurationError, VerifiedClaims
from app.auth.supabase_provider import SupabaseAuthProvider
from app.core.config import Settings, validate_auth_settings
from app.main import create_app


def test_local_test_provider_env_isolation(monkeypatch) -> None:
    assert LocalTestAuthProvider(environment="development") is not None
    assert LocalTestAuthProvider(environment="test") is not None

    for forbidden_env in ("production", "staging", "", "qa"):
        with pytest.raises(AuthConfigurationError):
            LocalTestAuthProvider(environment=forbidden_env)

        with pytest.raises(ValueError):
            validate_auth_settings(Settings(environment=forbidden_env, auth_provider="local_test"))

        monkeypatch.setenv("AGENTCLOUD_ENV", forbidden_env)
        monkeypatch.setenv("AUTH_PROVIDER", "local_test")
        with pytest.raises(ValueError):
            create_app()

    monkeypatch.delenv("AGENTCLOUD_ENV", raising=False)
    monkeypatch.setenv("AUTH_PROVIDER", "local_test")
    with pytest.raises(ValueError):
        create_app()


def test_production_verifier_rejects_local_test_tokens() -> None:
    async def _run() -> None:
        local_provider = LocalTestAuthProvider(environment="test")
        test_token = local_provider.mint_test_token()

        import jwt

        jwks_payload = {
            "keys": [
                {
                    **json.loads(jwt.algorithms.ECAlgorithm.to_jwk(priv.public_key())),
                    "kid": kid,
                    "use": "sig",
                    "alg": "ES256",
                }
                for kid, priv in local_provider._keys.items()
            ]
        }
        prod_provider = SupabaseAuthProvider(
            issuer="https://prod.supabase.co/auth/v1",
            audience="authenticated",
            transport=httpx2.MockTransport(lambda req: httpx2.Response(200, json=jwks_payload)),
        )
        from app.auth.provider import InvalidTokenError

        with pytest.raises(InvalidTokenError):
            await prod_provider.verify_access_token(test_token)

    asyncio.run(_run())


def test_no_auth_routes_mounted_and_no_secret_logs(caplog) -> None:
    app = create_app()
    app_client = TestClient(app)
    assert app_client.get("/api/health").status_code == 200
    assert app_client.get("/api/v1/auth/me").status_code == 404
    assert app_client.post("/api/v1/auth/session").status_code == 404

    # Verify dependency behavior and zero token leakage in logs using an isolated test app.
    local_provider = LocalTestAuthProvider(environment="test")
    test_app = FastAPI()
    test_app.dependency_overrides[get_auth_provider] = lambda: local_provider

    @test_app.get("/_test/protected")
    async def protected(claims: VerifiedClaims = Depends(get_verified_claims)) -> dict:
        return {"sub": claims.subject}

    client = TestClient(test_app)
    valid_token = local_provider.mint_test_token()
    assert client.get("/_test/protected", headers={"Authorization": f"Bearer {valid_token}"}).status_code == 200

    secret_bad_token = "eyJhbGciOiJub25lIn0.eyJzdWIiOiJzZWNyZXQifQ.forged"
    with caplog.at_level(logging.DEBUG):
        resp_missing = client.get("/_test/protected")
        resp_bad = client.get("/_test/protected", headers={"Authorization": f"Bearer {secret_bad_token}"})

    assert resp_missing.status_code == 401
    assert resp_bad.status_code == 401
    assert secret_bad_token not in caplog.text
