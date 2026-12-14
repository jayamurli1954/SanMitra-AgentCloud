# Phase 3B.2C Implementation Report — Identity Lifecycle Management

**Status:** Draft PR Open for Independent Review (Do Not Merge / Do Not Start Phase 3B.2D Yet)  
**Branch:** `phase3b2/identity-lifecycle`  
**Baseline `main`:** `657536474628e7c921f73925e468d3a792da1cc4` (Phase 3B.2B formally closed via PR #11 and PR #12)  
**Initial Implementation SHA:** `bad245a` (PR #14 Linux CI run `49202218408` passed 2/2)  
**Date:** 14 December 2026  
**Additional Expenditure:** **₹0 / $0**

---

## 1. Files Changed

- `backend/app/auth/sync.py` *(new)* — Identity lifecycle synchronisation module (`create_auth_sync_engine`, `upsert_verified_identity`, `fetch_synced_identity`, `ensure_active_verified_identity`, `sync_identity_from_access_token`, `auth_error_to_http_exception`, immutable `SyncedIdentity`, domain error hierarchy).
- `backend/app/core/config.py` — Added optional `auth_sync_database_url` (`AUTH_SYNC_DATABASE_URL`).
- `backend/app/auth/__init__.py` — Exported Phase 3B.2C symbols.
- `.github/workflows/ci.yml` — Added `tests/test_auth_sync.py` to explicit Linux CI auth test execution.
- `backend/tests/test_auth_sync.py` *(new)* — 19 tests (11 unit + 8 live PostgreSQL 16 integration tests against disposable `agentcloud_test`, including concurrency, collision, disabled-account, provider-failure, and DB-failure tests).
- `docs/11_Phase_3B2_Authentication/13_Phase_3B2C_Implementation_Report.md` *(new)* — This report.

**Unchanged:** Zero database migrations, zero dependency manifest or lockfile changes, zero frontend changes, zero changes to `D:\sanmitra_unified-Next` or `D:\SSDV`.

---

## 2. Architecture & Security Compliance

- **Direct Client SDK Auth (`ADR-013` / `FC-06`):** Email/password registration, login, token refresh, and password recovery remain exclusively on the client SDK. **No `/api/v1/auth/*` routes are mounted** (verified by `test_no_auth_routes_mounted_in_phase_3b2c` via `app.openapi()["paths"]`).
- **Authoritative Email Verification (`AR-03` / `FC-04`):** `_is_authoritatively_verified()` requires **both** `email_confirmed=True` **and** non-null `email_confirmed_at`.
- **Cryptographic Subject Binding:** `_assert_subject_binding()` enforces exact `(provider, subject)` match between `VerifiedClaims` and `VerifiedUserState`.
- **Fail-Closed Email Collision (`ADR-015`):** `uq_users_email_lower` (`SQLSTATE 23505`) raises `IdentityConflictError` (`409 Conflict`) without auto-merging or leaking colliding account details.
- **Disabled Account Enforcement (`SR-07`):** `upsert_identity_user()` preserves `suspended`/`deleted`; `ensure_active_verified_identity()` rejects them with `AccountDisabledError` (`403 Forbidden`) and rejects unverified/`pending_verification` with `EmailNotVerifiedError` (`403 Forbidden`).
- **Least-Privilege DB Separation:** Sync executes strictly through a dedicated `agentcloud_auth_sync` engine (`public.upsert_identity_user(...)` only; direct `SELECT` on `public.users` verified denied). Profile read runs as `agentcloud_app` inside transaction-local `set_transaction_tenant_context()` (`FORCE RLS`).
- **Bug Caught & Fixed During Testing:** `fetch_synced_identity()` originally read ORM `User` attributes after `session.commit()`, triggering `DetachedInstanceError`. Fixed by materializing immutable `SyncedIdentity` inside the active session before commit.

---

## 3. Verification Results

- **Local Backend Suite (`backend/.venv` + PostgreSQL 16 `agentcloud_test`):**
  - Command: `python -m pytest tests -rs -q`
  - Result: **`66 passed, 0 failed, 0 skipped, 0 warnings`** (`12.09s`)
  - Breakdown: 11 foundation + 15 PostgreSQL RLS + 21 Phase 3B.2B auth + **19 Phase 3B.2C auth sync** (including concurrent same-identity idempotency and concurrent email-collision race tests).
- **Phase 2 Synthetic PoC Regression:**
  - Command: `python -m pytest validation/phase2 -q`
  - Result: **`21 passed, 0 failed`** (`3.52s`)
- **Dependency Integrity:**
  - `python -m pip check`: `No broken requirements found.`
  - `backend/requirements.lock` and `backend/requirements-dev.lock` untouched (same 0-vulnerability locks verified in Phase 3B.2B).
- **Linux CI (initial PR #14 commit `bad245a`):**
  - [Run 49202218408](https://github.com/jayamurli1954/SanMitra-AgentCloud/actions/runs/49202218408): `python-syntax` **Passed** (`5s`), `postgres-rls-integration` **Passed** (`1m1s`). *(New CI run will execute on push of the expanded test suite + report.)*

---

## 4. Outstanding Gates & Expenditure

- **Preserved Open Gates:** `IS-03` (`auth_sessions` revocation — Phase 3B.2D), `IS-04`, `IS-05`, `SR-07`, `C-01`–`C-06`, identity lifecycle `audit_events` emission (Phase 3B.2E with `auth_sessions` & request-scoped DB session), live Supabase API & Custom Access Token Hook verification, email-verification freshness, `SECURITY DEFINER` privilege review, revocation tombstone retention, legacy DB `PUBLIC` `CONNECT` review, and production secret management.
- **Note on Audit Events:** Phase 3B.2C provides safe domain errors and transaction rollback without logging tokens/PII; persistent `audit_events` rows for auth lifecycle actions remain scoped to **Phase 3B.2E** alongside request-scoped DB sessions and mounted `/api/v1/auth/*` routes (`docs/11_Phase_3B2_Authentication/07_Implementation_and_Test_Plan.md`).
- **Additional Expenditure:** **₹0 / $0**.
- **Environment:** `backend/.env` remains gitignored, untracked, and ACL-protected.

---

## 5. Next Step

Await Linux CI pass on updated **draft PR #14** and independent review. **Do not merge Phase 3B.2C or start Phase 3B.2D without separate Founder authorization.**
