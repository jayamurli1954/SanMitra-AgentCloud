# Phase 3B.2D Test and Acceptance Plan

**Status:** **Stage 1 Proposal — NOT Executed**  
**Target Suite:** `backend/tests/test_auth_sessions_rls.py` *(new, Stage 2)* + all existing 71 backend & 21 Phase 2 regression tests  
**Database:** Local & Linux CI PostgreSQL 16 disposable `agentcloud_test` (zero external network / ₹0 spend)

---

## 1. Security & Functional Test Matrix (24 Required Scenarios)

| # | Scenario | Expected Outcome | Category |
|---|---|---|---|
| 1 | Valid session registration | `outcome='created'`, `status='active'`, `expires_at = authenticated_at + 7d` | Functional |
| 2 | Repeated idempotent registration | Same `session_id`, `outcome='existing_active'`, `last_seen_at` updated | Idempotency |
| 3 | Invalid / blank / missing `session_id` | Fail closed (`InvalidTokenError` / SQL exception); no row inserted | Negative |
| 4 | Wrong provider or user ownership on existing `(provider, sid)` | `SESSION_OWNERSHIP_CONFLICT`; original row untouched | Isolation |
| 5 | Missing `session_created_at` claim | Fail closed (`InvalidTokenError`); never falls back to `iat` or `last_sign_in_at` | `FC-02`/`FC-03` |
| 6 | Future (`> +30s`) or inconsistent `session_created_at` | Fail closed before insert | Validation |
| 7 | Expired absolute lifetime (`authenticated_at + 7d <= now()`) | `outcome='expired_at_registration'`; rejected (`401`) | Expiry |
| 8 | Token refresh with same `session_id` & newer `iat` | Original `authenticated_at` & `expires_at` remain **unchanged** (no extension) | `FC-03` |
| 9 | Revoked session replay | `outcome='revoked'`; never reactivated; rejected (`401`) | `AR-01` |
| 10 | Expired session replay | Transitions/remains `'expired'`; never reactivated; rejected (`401`) | `AR-01` |
| 11 | Disabled (`suspended`/`deleted`) & unverified user | `register` and `resolve` both fail closed (`403`) | `SR-07` |
| 12 | Single-session `logout` | Immediate `status='revoked'`, `revoked_at` set, idempotent on repeat | `IS-03` |
| 13 | `logout-all` | All active user sessions revoked + `users.session_revoked_after` set atomically | `FC-02` |
| 14 | Registration concurrent with `logout-all` | Serialized via `users FOR UPDATE`; pre-cutoff session **cannot** survive as active | Concurrency |
| 15 | Concurrent repeated registration (same `provider_session_id`) | Exactly 1 row created; both callers return identical `session_id` | Concurrency |
| 16 | Revocation cutoff boundary (`authenticated_at <= session_revoked_after`) | Exact equality `==` **fails closed** (`<=`); strictly `>` succeeds | Boundary |
| 17 | Provider logout failure / timeout | Local DB revocation **remains committed**; returns `local_revoked=True, provider_revoked=False` | Resilience |
| 18 | Tombstone retention | Revoked/expired rows persist after `expires_at`; no automatic purge deletes them | `FC-01` |
| 19 | Cross-user & cross-tenant `SELECT` on `auth_sessions` | Blocked by `FORCE RLS` (`auth_sessions_self_select`) | RLS |
| 20 | Unauthorized function execution (`agentcloud_auth_sync`, `PUBLIC`) | `ProgrammingError` (`permission denied`) on all 4 functions | Privilege |
| 21 | Incorrect DB role on `sessions.py` (`agentcloud_migrator`, `agentcloud_auth_sync`) | Fails closed with `AuthConfigurationError` on **same session** (`FC-C01`) | Privilege |
| 22 | Pool reuse & `SET LOCAL` isolation | Sequential User A → User B on `pool_size=1` shows zero session/user leakage | Pool Safety |
| 23 | Migration roundtrip | `upgrade head` → `downgrade 20261211_0002` → `upgrade head` clean in `agentcloud_test` | Migration |
| 24 | Full regression baseline | Existing **71 backend** + **21 Phase 2** tests pass, 0 failed, 0 skipped, 0 warnings | Regression |
| 25 | Client identity override attempts (`SD-R01`) | Payload/header overrides for `provider`/`subject`/`session_id` ignored or rejected | `SD-R01` |
| 26 | NULL & malformed SQL function params (`SD-R04`) | `NULL` lifetime, `0`, `604801`, `NULL`/blank strings raise `SQLSTATE 22023` | `SD-R04` |
| 27 | Non-finite timestamps (`SD-R04`) | `'infinity'` / `'-infinity'` `authenticated_at` rejected by SQL & CHECK constraint | `SD-R04` |
| 28 | 7-day DB-level lifetime constraint (`SD-02`/`SD-R04`) | Direct insert with `expires_at > authenticated_at + 604800s` fails CHECK constraint | `SD-02` |
| 29 | Registration after lock wait (`SD-R02`) | `clock_timestamp()` captured post-lock prevents stale transaction start skew | `SD-R02` |
| 30 | `logout-all` cutoff timing (`SD-R02`/`SD-03`) | Cutoff reflects post-lock wall clock and never moves backwards (`GREATEST`) | `SD-03` |
| 31 | Concurrent cross-user session ownership collision (`SD-R05`) | Two distinct users racing on same `(provider, sid)`: 1 succeeds, 1 raises `SESSION_OWNERSHIP_CONFLICT`; zero transfer | `SD-R05` |
| 32 | Changed original `authenticated_at` (`SD-R03`) | Re-registering existing `(provider, sid)` with different `authenticated_at` raises `SESSION_AUTH_TIME_MISMATCH` | `SD-R03` |
| 33 | Physical user deletion blocked (`SD-R06`) | `DELETE FROM public.users` fails with FK restrict while tombstone rows exist | `SD-R06` |
| 34 | Expired-session logout semantics (`SD-R07`) | `revoke_auth_session` returns `'already_expired'`, preserves `'expired'`, never sets `revoked_at` | `SD-R07` |
| 35 | `logout-all` count excludes already-expired (`SD-04`/`SD-R07`) | Elapsed active rows become `'expired'` and are excluded from returned integer count | `SD-R07` |
| 36 | Direct `auth_sessions` `SELECT` denied (`SD-R08`) | `agentcloud_app` receives `ProgrammingError` (`permission denied`) on direct `SELECT/INSERT/UPDATE/DELETE` | `SD-R08` |
| 37 | Exact migration/model parity (`SD-R09`) | Alembic metadata check confirms partial index `ix_auth_sessions_expires_at`, `RESTRICT` FK, and all CHECK constraints match | `SD-R09` |

---

## 2. Explicit Acceptance Criteria for Phase 3B.2D Stage 2 Closure

- All 24 scenarios above pass locally (`backend/.venv` + PostgreSQL 16 `agentcloud_test`) **and** in Linux CI (`postgres:16`).
- Standalone PostgreSQL security preflight verifies:
  - `alembic_version == '20261214_0003'` on `agentcloud_test` and `agentcloud_dev`.
  - `force_rls_tables == 6` (`users`, `workspaces`, `workspace_memberships`, `agent_entitlements`, `audit_events`, `auth_sessions`).
  - All 4 session functions owned by `agentcloud_security_definer`, `PUBLIC` & `agentcloud_auth_sync` denied, `agentcloud_app` granted `EXECUTE` only (**zero** direct `SELECT`/`INSERT`/`UPDATE`/`DELETE` on `auth_sessions`, `SD-R08`).
- `pip check` clean; `pip-audit` (runtime, dev, installed `.venv`) **0 vulnerabilities**.
- Zero `/api/v1/auth/*` routes mounted (held until Phase 3B.2E per `FC-06`).
- `backend/.env` remains gitignored, untracked, and NTFS ACL-protected.
- Zero new dependencies; **₹0 / $0** additional expenditure.

---

## 3. Preserved Deferred Gates (Not Claimed Closed by 3B.2D)

- Persistent `audit_events` for auth/session actions (**Phase 3B.2E**).
- Request-scoped DB session middleware & mounted `/api/v1/auth/{session,me,logout,logout-all}` routes (**Phase 3B.2E**).
- Live Supabase Auth & Custom Access Token Hook (`auth.sessions.created_at` → `session_created_at`) verification.
- Email-verification freshness on email change against live Supabase.
- `IS-05` regional data residency & production secret management.
- `C-01`–`C-06` financial/ingestion gates.
