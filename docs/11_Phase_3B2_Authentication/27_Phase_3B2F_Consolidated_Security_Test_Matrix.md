# Phase 3B.2F Consolidated Security Test Matrix

**Status:** **Formally Closed — PR #21 Merged at `273ee52eb43d62dd921086eb27fc82ebdb23ad05` (`2026-12-14T08:53:40Z`; Linux CI `49248275753` Passed 2/2: `106 passed in 6.80s`; Do Not Start Phase 3B.3)**  
**Branch:** `phase3b2/authentication-security-acceptance`  
**Approved Baseline `main`:** `64d3729ad7ab6787f20496a6416333854d75deec`  
**Database Revision:** `20261214_0006` (zero new migrations)  
**Date:** 14 December 2026  

---

## 1. Transferred Mandatory Gates (`F-A01`–`F-A07`)

| ID | Requirement | Module | Test File & Function | Key Assertion | Local / CI |
|---|---|---|---|---|---|
| **F-A01** | Concurrent session visibility before mandatory audit commit | `sessions.py`, `audit.py` | `test_auth_security_acceptance_3b2f.py::test_fa01_concurrent_session_visibility_before_commit` | Uncommitted writer transaction invisible to second connection (`sess_before==0`, `audit_before==0`, `resolve_active_session` returns `None`); both rows visible (`1`/`1`) after commit | **PASS (5× repeat)** / CI |
| **F-A02** | Authentication denial during actual audit-storage failure | `audit.py`, `request_context.py`, `auth.py` | `test_auth_security_acceptance_3b2f.py::test_fa02_auth_denial_during_audit_storage_outage` | Invalid JWT remains `401` during `OperationalError` audit outage; sanitized `auth_audit_persist_failed` alert logged; logout commits local revocation (`status='revoked'`) and returns `401` on replay | **PASS** / CI |
| **F-A03** | Request cancellation & connection cleanup | `request_context.py`, `db/context.py` | `test_auth_security_acceptance_3b2f.py::test_fa03_cancellation_and_connection_cleanup` | `asyncio.CancelledError` rolls back and releases `pool_size=1` connection; identical `id(dbapi_connection)` returns `app.current_user_id IS NULL` | **PASS (5× repeat)** / CI |
| **F-A04** | Concurrent authenticated request isolation | `request_context.py`, RLS | `test_auth_security_acceptance_3b2f.py::test_fa04_concurrent_authenticated_request_isolation` | 8-worker barrier concurrent requests with spoofed `X-User-Id` return strictly each caller's own `uid`; post-traffic pool checkout has `NULL` identity; cross-user `SELECT` returns `[]` | **PASS (5× repeat)** / CI |
| **F-A05** | Database compatibility gate & `0006` contract | `request_context.py` | `test_auth_security_acceptance_3b2f.py::test_fa05_database_compatibility_gate_covers_0006` | Verifies all 5 executable security functions, absence of legacy 3-arg `revoke_all_user_sessions`, and `MISSING_REQUIRED_AUTH_AUDIT_METADATA` contract in `record_auth_audit_event()`; rejects wrong roles; returns `503` on auth routes while `/api/health` stays `200` | **PASS** / CI |
| **F-A06** | Operational log redaction | `auth.py`, `audit.py`, logging | `test_auth_security_acceptance_3b2f.py::test_fa06_operational_logs_redact_secrets_and_tokens` | Captured `DEBUG` logs contain zero valid tokens, synthetic invalid tokens, `Bearer` headers, or DB passwords | **PASS** / CI |
| **F-A07** | Account eligibility & `logout-all` rejection | `sessions.py`, `20261214_0004` | `test_auth_security_acceptance_3b2f.py::test_fa07_logout_all_account_eligibility_and_ownership` | Rejects missing, wrong-owner, wrong-timestamp, expired, `suspended`, `deleted`, and `email_verified=false` accounts (`SessionRevokedError`/`SessionConflictError`/`SessionExpiredError`/`AccountDisabledError`); `session_revoked_after` remains `NULL` | **PASS** / CI |
| **FA-F01** | **Actual** PostgreSQL audit rejection (real `BEFORE INSERT` trigger, `SQLSTATE 53300`) | `audit.py`, `sessions.py`, `auth.py` | `test_auth_security_acceptance_3b2f.py::test_faf01_real_postgres_audit_rejection_end_to_end` | Real PG trigger on `agentcloud_test` only (dropped in `finally`): invalid JWT stays `401` + sanitized alert, new `POST /session` returns `503` with `0` rows persisted, `POST /logout` commits `status='revoked'`, `POST /logout-all` commits `session_revoked_after IS NOT NULL` | **PASS (real PG)** / CI |
| **FA-F02** | **Actual** `verify_auth_database_compatibility()` against real incompatible PG16 states | `request_context.py` | `test_auth_security_acceptance_3b2f.py::test_faf02_real_db_compatibility_states` | Valid `0006` passes; wrong roles (`migrator`, `auth_sync`) fail closed; unavailable DB fails closed; `migrator` cannot `REVOKE EXECUTE` on definer-owned audit fn (`ProgrammingError`); real `alembic downgrade 20261214_0005` on `agentcloud_test` fails verifier & returns HTTP `503` while `/api/health` stays `200`; `0006` restored in `finally`. *(Note: `prosrc` marker is a compatibility indicator, not semantic proof.)* | **PASS (real PG)** / CI |
| **FA-F03** | Extended operational log redaction matrix | `auth.py`, `audit.py`, logging | `test_auth_security_acceptance_3b2f.py::test_faf03_extended_log_redaction_matrix` | Captures `DEBUG` logs across success, `logout-all`, invalid token, and audit failure with synthetic secrets inside exception message; asserts zero leakage of tokens, `Bearer` headers, DB password, or synthetic secrets | **PASS** / CI |
| **FA-F04** | Scope precision (`F-A01`, `F-A03`, `F-A04`, `F-A07`) | `sessions.py`, `request_context.py` | Cross-referenced above + `test_auth_e2e_audit_rls.py` | `F-A02` simulated test explicitly distinguished from `FA-F01` real PG trigger; `F-A03` explicitly scoped to dependency-level `asyncio.CancelledError` cleanup (not every possible ASGI/network interruption); `FA-F02` distinguishes mocked `503` test from real PG compatibility tests | **Documented** |

---

## 2. Consolidated Original Architecture & Review Matrix (`AR-01`–`AR-08`, `FC-01`–`FC-06`, `IS-03`, `IS-04`, `SR-07`)

| ID | Summary | Primary Implementation | Verified Test Evidence | Status / Remaining Gate |
|---|---|---|---|---|
| **AR-01 / FC-01** | Prevent revoked session reactivation; durable tombstones | `20261214_0003`, `sessions.py` | `test_auth_sessions_rls.py` (`test_revoked_cannot_reactivate`, `test_logout_before_registration`, `test_physical_delete_restricted`) | **PASS** (live IdP retention policy open) |
| **AR-02 / FC-02** | Session-bound `session_created_at`, `FOR UPDATE` `logout-all` | `20261214_0003`, `20261214_0004`, `sessions.py` | `test_logout_all_cutoff_same_second_and_count_sd_03_sd_04` (10×), `test_concurrent_logout_all_and_lock_wait_revocation_ei_r07` | **PASS** (live Supabase hook open) |
| **AR-03 / FC-04** | Authoritative email confirmation (`email_confirmed_at` only) | `supabase_provider.py`, `sync.py` | `test_auth_provider.py`, `test_auth_sync.py` | **PASS** (live IdP freshness open) |
| **AR-04 / FC-06** | Auth bootstrap & RLS circularity; `PUBLIC` denied | `20261214_0003`–`0006`, `request_context.py` | `test_fa05_database_compatibility_gate_covers_0006`, `test_auth_audit_allowlist_privileges_and_append_only_e01`, PG16 preflight | **PASS** |
| **AR-05 / FC-03** | 7-day absolute lifetime; refresh never extends `expires_at` | `20261214_0003`, `sessions.py` | `test_auth_sessions_rls.py` (refresh idempotency & expiry) | **PASS** |
| **AR-06** | `LocalTestAuthProvider` blocked in prod/staging/unset | `config.py`, `dependencies.py` | `test_auth_environment.py` | **PASS** |
| **AR-07** | Provider logout coordination & bounded HTTP/JWKS | `supabase_provider.py`, `jwks_client.py` | `test_auth_provider.py`, `test_auth_jwt.py`, `test_fa02_auth_denial_during_audit_storage_outage` | **PASS** (live provider logout open) |
| **AR-08 / FC-05** | `PyJWT[crypto]==2.15.1`, `httpx2==2.18.1`, hash locks | `requirements.lock`, `requirements-dev.lock` | `pip check` clean, fresh 3× `pip-audit` **0 vulnerabilities** | **PASS** |
| **IS-03 / IS-04** | Local session revocation & provider/subject identity | `sync.py`, `sessions.py`, `request_context.py` | `test_auth_sync.py`, `test_auth_sessions_rls.py`, `test_auth_e2e_audit_rls.py`, `test_auth_security_acceptance_3b2f.py` | **Local PASS** (live IdP open) |
| **SR-07** | Disabled/suspended/deleted accounts cannot authenticate | `sync.py`, `20261214_0004`, `sessions.py` | `test_postgres_rls.py::test_sr07_identity_sync_cannot_reactivate_suspended_or_deleted_user`, `test_fa07_logout_all_account_eligibility_and_ownership` | **PASS** |
| **EI-R01–R09** | Phase 3B.2E review findings | `audit.py`, `auth.py`, `request_context.py`, `20261214_0004`–`0006` | `test_auth_e2e_audit_rls.py` (all 9 closed) | **PASS** |
| **FE-01–FE-07** | Final security corrections (migration `0005`, atomic tx) | `20261214_0005`, `sessions.py`, `auth.py` | `test_auth_e2e_audit_rls.py` | **PASS** |
| **FC-E01–FC-E04** | Conditional closure checks (`emit_audit` removed, `0006`, deterministic cutoff) | `sessions.py`, `20261214_0006`, `audit.py` | `test_fc_e01_and_e04_mandatory_audit_reuse_logout_and_override`, `test_strict_sql_audit_validation_parity_fe01` | **PASS** |
