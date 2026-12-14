# Phase 3B.2D Stage 1 — Independent Design Review Response

**Status:** Design Corrections Applied on Draft PR #16 (NO Migration Executed / NO Code Modified)  
**Branch:** `phase3b2/session-management`  
**Reviewed Prior Head:** `ca7e3e300b7539bcae34ce00652feb948d9e59f3`  
**Baseline `main`:** `2eb55d118ea86c5e46b3b7eda27d8735b1dd30cb` (Phase 3B.2C formally closed)  
**Date:** 14 December 2026  
**Additional Expenditure:** **₹0 / $0**

---

## 1. Founder Decisions Recorded (`SD-01`–`SD-05`)

| ID | Decision | Status | Document Reference |
|---|---|---|---|
| **SD-01** | `agentcloud_app` as sole runtime `EXECUTE` grantee for the 4 session lifecycle functions (subject to trusted-caller & least-privilege conditions) | **Approved (conditional)** | `17_... §1–§3` |
| **SD-02** | Hard SQL maximum absolute session lifetime of `604800` seconds (7 days) | **Approved** | `16_... §2`, `17_... §4` |
| **SD-03** | Monotonic `GREATEST()` `logout-all` cutoff using post-lock `clock_timestamp()` | **Approved** | `17_... §4D` |
| **SD-04** | `revoke_all_user_sessions()` returns `integer` count of newly revoked active sessions | **Approved** | `17_... §4D` |
| **SD-05** | No automatic tombstone purge in Phase 3B.2D | **Approved** | `16_... §2`, `17_... §1` |

---

## 2. Independent Design Review Findings (`SD-R01`–`SD-R10`)

| ID | Priority | Finding | Disposition | Exact Update & Rationale |
|---|---|---|---|---|
| **SD-R01** | High | Caller authorization boundary (`agentcloud_app` passes provider/subject/sid) | **Resolved (documented)** | `17_... §2`: Explicitly states PostgreSQL does not verify JWTs; `agentcloud_app` is a trusted backend role; requires verified claims, zero client overrides, no generic RPC endpoints, and Phase 3B.2E request-scoped enforcement. Residual credential-compromise risk documented. |
| **SD-R02** | High | `now()` transaction-start timestamp vs. post-lock wall clock | **Resolved** | `17_... §4A–§4D`: Replaced `now()` with `pg_catalog.clock_timestamp()` **after** acquiring `users FOR UPDATE` lock in `register_auth_session` and `revoke_all_user_sessions`, and for expiry checks in `resolve_active_session` & `revoke_auth_session`. |
| **SD-R03** | High | Reject inconsistent original `authenticated_at` on existing session | **Resolved** | `17_... §4A`: Added `IF v_existing.authenticated_at <> p_authenticated_at THEN RAISE EXCEPTION ... 'SESSION_AUTH_TIME_MISMATCH'`. Canonical integer-second UTC representation documented. |
| **SD-R04** | High | SQL `NULL`, blank, non-finite, and lifetime-bound validation | **Resolved** | `16_... §2`, `17_... §4`: Explicit `IS NULL`, blank, `isfinite()`, and `<= 0 OR > 604800` checks raising `SQLSTATE 22023`; added DB-level `ck_auth_sessions_finite_timestamps` & `ck_auth_sessions_max_lifetime` constraints. |
| **SD-R05** | High | Concurrent cross-user session ownership collision | **Resolved** | `17_... §4A`: Uses `INSERT ... ON CONFLICT ON CONSTRAINT uq_auth_sessions_provider_sid DO NOTHING`, followed by `SELECT ... FOR UPDATE` and strict `v_existing.user_id <> v_user_id` check raising `SESSION_OWNERSHIP_CONFLICT`. Never transfers ownership. |
| **SD-R06** | High | `ON DELETE CASCADE` could erase tombstones on physical user deletion | **Resolved** | `16_... §2, §4`: Changed FK to **`ON DELETE RESTRICT`**; soft delete remains standard account lifecycle; physical deletion/anonymisation deferred to pre-production privacy design. |
| **SD-R07** | Medium | Terminal state consistency on single & all-session logout | **Resolved** | `17_... §4C–§4D`: `revoke_auth_session()` returns `'revoked'`, `'already_revoked'`, `'already_expired'`, or `'not_found'` (never overwrites `'expired'` to `'revoked'`, preserves original `revoked_at`); `revoke_all_user_sessions()` transitions elapsed active rows to `'expired'` before counting newly revoked rows. |
| **SD-R08** | Medium | Unnecessary direct `SELECT` grant on `public.auth_sessions` | **Resolved** | `16_... §3`: **Removed** `GRANT SELECT` and `auth_sessions_self_select` policy for `agentcloud_app`. All runtime metadata flows strictly via the 4 `SECURITY DEFINER` functions. |
| **SD-R09** | Medium | Missing partial index `ix_auth_sessions_expires_at` in SQLAlchemy model | **Resolved** | `16_... §4`: Added partial index, `ondelete="RESTRICT"`, finite timestamp checks, and 7-day max lifetime check to `AuthSession` model for 1:1 parity with migration SQL. |
| **SD-R10** | Design Gate | Pseudocode comments instead of complete executable SQL | **Resolved** | `17_... §4`: Provided complete executable PostgreSQL 16 SQL for all 4 functions including declarations, validation, lock order, conflict handling, `SQLSTATE` codes, `REVOKE PUBLIC`, `GRANT EXECUTE`, ownership transfers, safe `search_path`, and schema-qualified calls. |

---

## 3. Updated Test Matrix & Deferred Gates

- Expanded [18_Phase_3B2D_Test_and_Acceptance_Plan.md](18_Phase_3B2D_Test_and_Acceptance_Plan.md) from **24 → 37 scenarios** covering `SD-R01`–`SD-R09` alongside the **71 backend + 21 Phase 2** regression baseline.
- **Deferred (not claimed closed in 3B.2D):** Persistent `audit_events` & mounted `/api/v1/auth/*` routes (**Phase 3B.2E**), live Supabase Custom Access Token Hook (`auth.sessions.created_at`), email-verification freshness, physical user deletion/anonymisation policy, `IS-05` data residency, and `C-01`–`C-06`.
- **Restrictions honored:** Draft PR #16 kept unmerged; zero migrations executed; zero code modified; zero new dependencies; `D:\sanmitra_unified-Next` untouched; **₹0 / $0** spend.
