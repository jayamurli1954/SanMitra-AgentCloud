# Phase 3B.2E Final Security Acceptance Report (`FE-01`–`FE-07`, `FC-E01`–`FC-E04`)

**Status:** **Draft PR #19 Held Open — `FC-E02` SQL Reconciliation Proposal Pending Separate Founder Approval (Do Not Merge / Do Not Start Phase 3B.2F)**  
**Branch:** `phase3b2/request-security-integration`  
**Prior Reviewed Head:** `41c967f48166d87bec6405b1ccf6e5f06cf99be5`  
**Approved Baseline `main`:** `e7eaed0b5c029b1d45b841dfae74d3528ac74a28`  
**Installed Migration Revision:** `20261214_0005` (revises `20261214_0004` → `20261214_0003`; historical migrations `0002`, `0003`, `0004` and installed `0005` untouched)  
**Date:** 14 December 2026  
**Additional Expenditure:** **₹0 / $0**

---

## 1. Conditional Closure Checks (`FC-E01`–`FC-E04`)

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| **FC-E01** | Mandatory session audit by default; eliminate optional runtime bypass. | **Resolved** | Removed `emit_audit` parameter completely from `register_session_from_access_token()` and `_register_session_sync()` in `backend/app/auth/sessions.py` and caller in `backend/app/api/v1/auth.py`. Asserted via `assert "emit_audit" not in inspect.signature(register_session_from_access_token).parameters` in `test_fc_e01_and_e04_mandatory_audit_reuse_logout_and_override`. Both `auth.session.created` and `auth.session.reused` execute unconditionally inside the same SQLAlchemy transaction. |
| **FC-E02** | SQL validation NULL logic, required metadata fields, ownership & effective privileges. | **Stop Gate Triggered (Proposal Submitted)** | Verified on PG16 `agentcloud_test`: owner=`agentcloud_security_definer`, `SECURITY DEFINER=True`, `search_path=pg_catalog, public, pg_temp`, `EXECUTE`: `PUBLIC=False`, `agentcloud_auth_sync=False`, `agentcloud_app=True`, `CREATE` on `public` for definer=`False`, `audit_events`: `INSERT=True`, `SELECT/UPDATE/DELETE/TRUNCATE=False`. **Two SQL validation gaps confirmed:** (1) `NULL` `actor_type` / `outcome` fall through the `CASE` comparisons (3-valued `NULL` logic) to table `NOT NULL` constraints (`SQLSTATE 23502` instead of function `SQLSTATE 22023` — invalid rows are still rejected); (2) empty metadata `{}` on `auth.session.created` is not rejected by function validation. Per Founder authorization, installed migration `20261214_0005` was **NOT** modified and no `20261214_0006` migration was created/executed. Minimal reconciliation proposal in Section 4. |
| **FC-E03** | Eliminate clock-boundary flake in `test_logout_all_cutoff_same_second_and_count_sd_03_sd_04`. | **Resolved** | Derived `post_cutoff = c1.replace(microsecond=0) + timedelta(seconds=1)` deterministically from the persisted DB cutoff `c1` instead of `now + 1s`. Original assertions unchanged. **10/10** consecutive targeted executions passed (`FC_E03_10X_PASS`). |
| **FC-E04** | Complete 12-scenario acceptance traceability & align `FE-05`/`FE-06` descriptions. | **Resolved** | Traceability table in Section 2 accurately records demonstrated assertions vs deferred/not-separately-tested scenarios. |

---

## 2. `FC-E04` Scenario Traceability Matrix (12 Required Scenarios)

| # | Scenario | File / Test Function & Key Assertion | Status |
|---|---|---|---|
| 1 | Atomic session and audit commit | `test_auth_e2e_audit_rls.py::test_fc_e01_and_e04_mandatory_audit_reuse_logout_and_override` — asserts `auth.session.created` & `auth.session.reused` in `audit_events` for same `session_id` | **PASS** |
| 2 | Rollback after mandatory audit failure | `test_auth_e2e_audit_rls.py::test_compatibility_gate_and_audit_failure_compensation_ei_r03_r06` — `POST /session` returns `503`, `SELECT count(*) FROM public.auth_sessions` = `0`, `GET /me` returns `401` | **PASS** |
| 3 | Concurrent visibility before transaction commit | Relies on PostgreSQL transactional isolation inside single `Session` commit; dedicated concurrent dirty-read probe **not separately written** | **Not separately tested** (covered by PG MVCC) |
| 4 | Failed audit during existing-session reuse | `test_auth_e2e_audit_rls.py::test_fc_e01_and_e04_mandatory_audit_reuse_logout_and_override` — raises `AuthAuditPersistenceError`; `auth.session.reused` count remains `1` | **PASS** |
| 5 | Logout audit failure preserving committed revocation | `test_auth_e2e_audit_rls.py::test_fc_e01_and_e04_mandatory_audit_reuse_logout_and_override` — `POST /logout` returns `200`, `GET /me` returns `401` | **PASS** |
| 6 | Failed authentication during audit storage outage | `emit_auth_audit_event(..., fail_closed=False)` catches `DBAPIError` and logs sanitized JSON; denial HTTP status preserved. Dedicated outage test on `401` path **not separately written** | **Code-inspected / not separately tested** |
| 7 | Request cancellation or interruption cleanup | `test_auth_e2e_audit_rls.py::test_auth_api_e2e_and_pool_isolation` — verifies `app.current_user_id IS NULL` on same `id(dbapi_connection)` after commit, rollback, and simulated exception | **PASS (exception path)** |
| 8 | Concurrent authenticated request isolation | `test_auth_e2e_audit_rls.py::test_auth_api_e2e_and_pool_isolation` — User A → User B sequential reuse on `pool_size=1` + cross-user `SELECT` returns `[]` under `FORCE RLS` | **PASS (sequential pool_size=1)** |
| 9 | Client identity override rejection | `test_auth_e2e_audit_rls.py::test_fc_e01_and_e04_mandatory_audit_reuse_logout_and_override` — spoofed `X-User-Id` header & `user_id` JSON body ignored on `/me` & `/logout`; User A session untouched | **PASS** |
| 10 | Missing or incompatible DB function contracts | `test_auth_e2e_audit_rls.py::test_compatibility_gate_and_audit_failure_compensation_ei_r03_r06` — `verify_auth_database_compatibility` passes on `agentcloud_app`, raises `AuthConfigurationError` on `migrator`/`auth_sync` | **PASS** |
| 11 | Disabled and unverified account logout-all rejection | `test_auth_sessions_rls.py` (`test_disabled_and_unverified_rejected`) & `test_auth_e2e_audit_rls.py::test_concurrent_logout_all_and_lock_wait_revocation_ei_r07` | **PASS** |
| 12 | No sensitive information in operational logs | `test_auth_e2e_audit_rls.py::test_auth_api_e2e_and_pool_isolation` (no raw tokens in responses) + `audit.py` structured error payload contains only `event_type`, `outcome`, `error_category`, `fail_closed` | **PASS (response + schema)** |

---

## 3. Local Verification Evidence (`FE-05` / `FE-06` Aligned)

- **`FE-05` (Migration Roundtrip & Dev Upgrade):** `agentcloud_test`: `20261214_0004 -> 20261214_0005 -> 20261214_0004 -> 20261214_0005` **PASS**; `agentcloud_dev`: `20261214_0004 -> 20261214_0005` **PASS** (`DEV_UPGRADE_OK`). *(No further migration run.)*
- **`FE-06` (Full Regression, Preflight & Hygiene):**
  - `FC-E03` 10× repeat (`test_logout_all_cutoff_same_second_and_count_sd_03_sd_04`): **`FC_E03_10X_PASS` (10/10)**
  - Backend pytest (`backend/.venv` + PG16 `agentcloud_test`): **`96 passed in 13.96s`** (0 failed, 0 skipped, 0 warnings)
  - Phase 2 regression (`python -m pytest validation/phase2 -q`): **`21 passed in 2.59s`**
  - Total local: **`117 passed, 0 failed, 0 skipped`**
  - `pip check`: `No broken requirements found.`
  - `pip-audit` (runtime lock, dev lock, installed `.venv`): **0 vulnerabilities (3/3)** (no lockfiles or dependencies changed since prior clean audit)
  - Standalone PG16 preflight: **`PREFLIGHT_OK`** (`alembic=20261214_0005`, `force_rls_tables=6`, `super=False`, `bypassrls=False`)
  - Environment hygiene: `backend/.env` gitignored (`.gitignore:2:.env`), untracked, NTFS ACL protected (`AreAccessRulesProtected: True`)
  - **Additional expenditure:** **₹0 / $0**

---

## 4. Minimal `FC-E02` Reconciliation Proposal (Awaiting Separate Founder Approval)

No migration was created or executed under this authorization. Two Founder options:

- **Option A (Recommended — Clean Fail-Closed Parity):** Authorize one tiny forward migration `20261214_0006_auth_audit_null_and_required_metadata.py` (revises `20261214_0005`) that only updates `public.record_auth_audit_event()` to:
  1. Explicitly reject `NULL` `v_actor_type` / `v_outcome` at the top of the function (`IF v_actor_type IS NULL THEN RAISE ... '22023'`, `IF v_outcome IS NULL THEN RAISE ... '22023'`) and replace `<>` / `NOT IN` with `IS DISTINCT FROM` where applicable.
  2. Enforce required metadata keys per event (e.g., `provider` required for `auth.identity.synced`, `auth.session.created`, `auth.session.reused`; `revoked_count` + `provider_revoked` required for `auth.logout_all.succeeded`) in both SQL and `backend/app/auth/audit.py`.
  3. Zero table/column/role/privilege changes.
- **Option B (Accept as-is & Defer to Phase 3B.2F):** Accept `audit_events` `NOT NULL` constraints (`SQLSTATE 23502`) as sufficient fail-closed protection for `NULL` `actor_type`/`outcome` and defer strict required-metadata enforcement to a future forward migration.

---

## 5. Remaining Deferred Production Gates

- Live Supabase Auth & Custom Access Token Hook verification
- Authoritative email-verification freshness under live IdP
- `IS-05` data residency & telemetry compliance
- Physical user deletion / anonymisation policy
- Workspace RBAC & entitlements (**Phase 3B.3**)
- Production secret management & deployment controls
- **Phase 3B.2F** — Authentication Security Acceptance
