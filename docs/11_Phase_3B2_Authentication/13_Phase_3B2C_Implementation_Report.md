# Phase 3B.2C Implementation Report — Identity Lifecycle Management

**Status:** **Formally Closed** — Merged via PR #14 at `eb44be0452b5c50210a753506c8397d3385469e8` (`2026-12-14T03:23:25Z`)  
**Approved Implementation SHA:** `341fd39ff1a022c5d998e475e5b11a368a7c18a4`  
**Branch:** `phase3b2/identity-lifecycle` (merged and deleted)  
**Baseline `main`:** `9ae48d4bd3f73a8190bab12d4bf5146c5ce48097` (PR #13 merged `2026-12-14T03:09:06Z` on top of Phase 3B.2B closure `657536474628e7c921f73925e468d3a792da1cc4`)  
**Linux CI Run:** [49204256050](https://github.com/jayamurli1954/SanMitra-AgentCloud/actions/runs/49204256050) (`python-syntax` 7s + `postgres-rls-integration` 1m8s: `71 passed in 3.96s`)  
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
  - Result: **`71 passed, 0 failed, 0 skipped, 0 warnings`** (`10.70s`)
  - Breakdown: 11 foundation + 15 PostgreSQL RLS + 21 Phase 3B.2B auth + **24 Phase 3B.2C auth sync** (including `IC-01`–`IC-04` and `FC-C01`–`FC-C02`).
- **Phase 2 Synthetic PoC Regression:**
  - Command: `python -m pytest validation/phase2 -q`
  - Result: **`21 passed, 0 failed`** (`1.91s`)
- **Total Passing Tests:** **`92 passed, 0 failed, 0 skipped`**.
- **Dependency Integrity & Audits:**
  - `python -m pip check`: `No broken requirements found.`
  - `pip_audit` (runtime lock, dev lock, installed `.venv`): **`No known vulnerabilities found`** (0 findings across all 3).
  - `backend/requirements.lock` and `backend/requirements-dev.lock` untouched.
- **Linux CI:** [Run 49204256050](https://github.com/jayamurli1954/SanMitra-AgentCloud/actions/runs/49204256050) — `python-syntax` **pass** (`7s`), `postgres-rls-integration` **pass** (`1m8s`: **`71 passed in 3.96s`, 0 failed, 0 skipped**).
- **Standalone PostgreSQL Security Preflight:** **`PREFLIGHT_OK`** (`dev_runtime=agentcloud_app@agentcloud_dev`, `test_migrator=agentcloud_migrator@agentcloud_test` at `20261211_0002` with `5` `FORCE RLS` tables, `test_app=agentcloud_app@agentcloud_test`, `test_auth_sync=agentcloud_auth_sync@agentcloud_test` passing `verify_auth_sync_role`; all roles `super=False, bypassrls=False`).
- **PR #14 Merge:** Merged `2026-12-14T03:23:25Z` at **`eb44be0452b5c50210a753506c8397d3385469e8`** (`0` unresolved review threads).

---

## 4. Outstanding Gates & Expenditure

- **Preserved Open Gates:** `IS-03` (`auth_sessions` revocation — Phase 3B.2D), `IS-04`, `IS-05`, `SR-07`, `C-01`–`C-06`, identity lifecycle `audit_events` emission (Phase 3B.2E with `auth_sessions` & request-scoped DB session), live Supabase API & Custom Access Token Hook verification, email-verification freshness, `SECURITY DEFINER` privilege review, revocation tombstone retention, legacy DB `PUBLIC` `CONNECT` review, and production secret management.
- **Note on Audit Events:** Phase 3B.2C provides safe domain errors and transaction rollback without logging tokens/PII; persistent `audit_events` rows for auth lifecycle actions remain scoped to **Phase 3B.2E** alongside request-scoped DB sessions and mounted `/api/v1/auth/*` routes (`docs/11_Phase_3B2_Authentication/07_Implementation_and_Test_Plan.md`).
- **Additional Expenditure:** **₹0 / $0**.
- **Environment:** `backend/.env` remains gitignored, untracked, and ACL-protected.

---

## 5. Next Step

Phase 3B.2C is **formally closed** (not production authentication readiness). **Await separate Founder authorization before commencing Phase 3B.2D — Session Management.**
