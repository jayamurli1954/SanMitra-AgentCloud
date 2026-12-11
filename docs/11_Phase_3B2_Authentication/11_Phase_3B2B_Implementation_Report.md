# Phase 3B.2B Implementation Report — Authentication Foundation

**Status:** **Completed & Merged (PR #11 merged into `main` at `2bd6718c3934822a4c621d6ba4dff2dcd6bb777f` on `2026-12-11T17:47:25Z`)**
**Branch:** `phase3b2/auth-foundation` (PR #11, merged; final implementation SHA `539f3ef1b76794eb5b587e3ead13f99ce5377b3c`; Linux CI run `48839548686` — `python-syntax` 6s + `postgres-rls-integration` 57s: `21/21` auth, `47/47` total)
**Baseline `main`:** `ef2b263a5c51f5a858783ede405823a7f093fe41` (Phase 3B.2A closed)
**Date:** 11 December 2026
**Additional Expenditure:** **₹0 / $0**

---

## 1. Approved Dependency Decision & Audit Evidence

Under Founder approval of **Option A**, `PyJWT[crypto]==2.15.1` and `httpx2==2.18.1` were added to `backend/requirements.txt`, and legacy `httpx==0.29.0` was removed from `backend/requirements-dev.txt` (because `httpx2==2.18.1` is provided via `-r requirements.txt`, eliminating both the `httpx <= 0.29.0` decompression advisory and `StarletteDeprecationWarning`).

- **Approved Direct & Key Transitive Versions:**
  - `PyJWT[crypto]==2.15.1` (MIT) → `pyjwt==2.15.1`, `cryptography==51.0.1` (`Apache-2.0 OR BSD-3-Clause`), `cffi==2.1.1`, `pycparser==3.12`
  - `httpx2==2.18.1` (`BSD-3-Clause`, Pydantic Services Inc.) → `httpcore2==2.18.1`, `truststore==0.10.5`, `h11==0.16.0`, `anyio==4.16.0`, `idna==3.21`
- **Lockfiles Compiled (`--no-upgrade --generate-hashes --python-version 3.11`):** `backend/requirements.lock` (28 packages) and `backend/requirements-dev.lock` (59 packages; zero `httpx==0.29.0`).
- **Vulnerability & Consistency Checks:**
  - `pip-audit -r backend/requirements.lock --require-hashes --disable-pip`: **No known vulnerabilities found** (`EXIT=0`).
  - `pip-audit -r backend/requirements-dev.lock --require-hashes --disable-pip`: **No known vulnerabilities found** (`EXIT=0`).
  - `uv pip sync --require-hashes backend/requirements-dev.lock` into `backend/.venv`, followed by `python -m pip check` (`No broken requirements found.`) and `python -m pip_audit` (`No known vulnerabilities found`).

---

## 2. Implemented Modules & Security Controls

| Module | Purpose & Key Controls |
|---|---|
| `backend/app/core/config.py` & `backend/app/main.py` | Added non-secret auth settings (`600s` max TTL, `30s` max clock skew, `300s` JWKS cache TTL, `10s` refresh cooldown, `262,144` byte JWKS cap, optional `AUTH_SUPABASE_PUBLISHABLE_KEY`), `validate_auth_settings()` failing closed on `local_test` outside `development`/`test`, and FastAPI `lifespan` managing an application-scoped `AuthProvider` on `app.state` with async `aclose()` cleanup (`IR-02`). |
| `backend/app/auth/provider.py` | Provider-independent `AuthProvider` protocol, immutable `VerifiedClaims` & `VerifiedUserState` dataclasses, and `InvalidTokenError` / `AuthProviderUnavailableError` / `AuthConfigurationError` hierarchy. |
| `backend/app/auth/jwt_verifier.py` | `Httpx2JWKSClient` (HTTPS-only, `follow_redirects=False`, `verify=True`, `trust_env=False`, overall `asyncio.timeout` deadline, `Accept-Encoding: identity` + compressed-response rejection, `max_bytes` cap, failure backoff across cold/expired/outage states (`IR-03`), strict duplicate/private-key/curve/RSA-2048 JWK validation (`IR-04`)) + `JWTVerifier` (requires `kid`, rejects `crit`/`jku`/`x5u`/`jwk`/`x5c`, UUID validation for Supabase `sub`/`session_id`, rejects boolean/non-finite/out-of-range timestamps, enforces `600s` max TTL independently of `30s` clock skew (`IR-06`)). |
| `backend/app/auth/supabase_provider.py` | `SupabaseAuthProvider` enforcing `AUTH_JWKS_URL` origin == `AUTH_ISSUER` origin, `apikey` + `Authorization` + `Accept-Encoding: identity` headers, mandatory cryptographic token verification + `claims.subject` binding inside `fetch_verified_user_state()` (`FR-02`), strict `email_confirmed_at` only (no `confirmed_at` fallback, `FR-01`), and bounded streaming `POST /logout?scope=local\|global` (`FR-03`) over `httpx2`. |
| `backend/app/auth/local_test_provider.py` | `LocalTestAuthProvider` strictly isolated to `development`/`test` environments, generating ephemeral in-memory ES256 keypairs with separate `LOCAL_TEST_ISSUER`/`LOCAL_TEST_AUDIENCE` (`MockTransport` JWKS, zero committed keys) and mandatory subject binding (`FR-02`). |
| `backend/app/auth/dependencies.py` | Immutable application-lifespan-scoped `get_auth_provider(request)` on `app.state` failing closed on config mismatch (`FR-04`), `get_bearer_token()`, and `get_verified_claims()` (`InvalidTokenError` → `401`, `AuthProviderUnavailableError` → `503`; zero token logging). **No `/api/v1/auth/*` routes mounted.** |
| `.github/workflows/ci.yml` | Explicitly runs `pytest tests/test_auth_*.py -v -rs` and full `pytest tests -rs -v` in Linux CI (`IR-01`). |

---

## 3. Verification & Regression Results

- **Python Syntax (`compileall -q app tests`):** **Passed** (`exit 0`).
- **Full Backend Suite (`backend/.venv`, `tests/`):** **`47 passed, 0 failed, 0 skipped, 0 warnings`** (`11.61s`):
  - `test_foundation.py`: `11/11` passed
  - `test_postgres_rls.py`: `15/15` passed
  - `test_auth_jwt.py` (`8`), `test_auth_provider.py` (`9`), `test_auth_environment.py` (`4`): `21/21` passed
- **Phase 2 Synthetic Regression (`validation/phase2`):** **`21 passed`** (`2.84s`).
- **Hygiene:** `backend/.env` remains gitignored, untracked, and ACL-protected (`AreAccessRulesProtected : True`).

---

## 4. Preserved Gates (Not Closed by Phase 3B.2B)

`IS-03` (DB `auth_sessions` revocation), `IS-04`, `IS-05` (residency/DPA), `SR-07`, `C-01`–`C-06`, Supabase Custom Access Token Hook live verification, email-verification freshness testing (`3B.2C`/`3B.2D`), `SECURITY DEFINER` privilege review (`3B.2D`), revocation tombstone retention, legacy DB `PUBLIC` `CONNECT` review, and production secrets management remain open gates.
