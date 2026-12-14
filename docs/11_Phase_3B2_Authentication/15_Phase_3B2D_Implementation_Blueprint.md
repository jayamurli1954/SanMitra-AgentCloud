# Phase 3B.2D Implementation Blueprint — Session Management (`IS-03`)

**Status:** **Stage 1 Proposal — Design & Migration Review ONLY (No Implementation / No Migration Executed)**  
**Branch:** `phase3b2/session-management`  
**Baseline `main`:** `2eb55d118ea86c5e46b3b7eda27d8735b1dd30cb` (Phase 3B.2C formally closed via PR #14 & PR #15)  
**Date:** 14 December 2026  
**Additional Expenditure:** **₹0 / $0**

> **Two-Stage Gate:** No database migrations, SQLAlchemy model edits, or session lifecycle code may be executed until this Stage 1 design (`15`–`18`) receives independent review and separate Founder approval for Stage 2 implementation.

---

## 1. Objective

Phase 3B.2D bridges the critical gap between a **verified identity** (Phase 3B.2C) and an **authorized application session** (`IS-03`). While Supabase Auth manages password login and refresh-token rotation, AgentCloud retains immediate authority over session validity, absolute 7-day expiry, single-session logout, atomic `logout-all` revocation, and permanent revocation tombstones in PostgreSQL 16.

---

## 2. Work Package Decomposition (`D.1`–`D.8`)

| WP | Scope | Proposed Files (Stage 2 Only) | DB / Pkg Change |
|---|---|---|---|
| **D.1** | `users.session_revoked_after` + `auth_sessions` Alembic migration | `backend/migrations/versions/20261214_0003_auth_sessions.py`, `backend/app/db/models.py` | **New table + 1 column** (no new pkgs) |
| **D.2** | 4 `SECURITY DEFINER` lifecycle functions (`agentcloud_security_definer` owner) | Included in `20261214_0003_auth_sessions.py` | Restricted `GRANT EXECUTE` |
| **D.3** | Authoritative `session_created_at` validation & carry-through | `backend/app/auth/jwt_verifier.py` (strict validation only; already extracts `session_created_at`), `backend/app/auth/local_test_provider.py` | None |
| **D.4** | `register_auth_session` & `resolve_active_session` Python orchestration | `backend/app/auth/sessions.py` *(new)*, `backend/app/auth/__init__.py` | None |
| **D.5** | Refresh stability & immutable 7-day absolute expiry enforcement | `backend/app/auth/sessions.py`, `backend/app/core/config.py` (`AUTH_SESSION_MAX_LIFETIME_SECONDS=604800`) | None |
| **D.6** | Immediate local `logout` & atomic `logout-all` + bounded best-effort provider logout | `backend/app/auth/sessions.py` | None |
| **D.7** | Tombstone retention contract (no auto-purge on local expiry alone) | Documented invariant in SQL + `sessions.py` | None |
| **D.8** | Comprehensive security, concurrency, migration & regression test suite | `backend/tests/test_auth_sessions_rls.py` *(new)*, `.github/workflows/ci.yml` | None |

**Explicitly Out of Scope for Phase 3B.2D:**
- Mounting `/api/v1/auth/*` HTTP routes (deferred to **Phase 3B.2E** per `ADR-013` / `FC-06`).
- Persistent `audit_events` rows for auth/session actions (deferred to **Phase 3B.2E** per `IC-06`).
- Request-scoped DB session middleware & pool-reset verification (Phase 3B.2E).
- Live Supabase project provisioning, Custom Access Token Hook deployment, or SMTP setup.

---

## 3. Approved Security Parameters (Preserved Unchanged)

| Parameter | Value | Enforcement Location |
|---|---|---|
| Access token max TTL | `600s` (10 min) | `Settings.auth_access_token_max_ttl_seconds` (already enforced in `JWTVerifier`) |
| Clock skew allowance | `≤ 30s` | `Settings.auth_clock_skew_seconds` (already enforced) |
| Absolute session lifetime | `7 days` (`604_800s`) | `Settings.auth_session_max_lifetime_seconds` + SQL check constraint |
| Refresh token rotation | Provider-managed | Supabase Auth SDK (`persistSession: false`) |
| Session identity | Provider `session_id` | UUID/non-empty string; **no `jti` fallback** |
| Original auth time | `session_created_at` | Authoritative session-bound claim (Custom Access Token Hook); **never** `iat` or `last_sign_in_at` |
| Local logout enforcement | Immediate on commit | `auth_sessions.status = 'revoked'` + `revoked_at = clock_timestamp()` (`SD-R02`); explicit outcomes `'revoked'`, `'already_revoked'`, `'already_expired'`, `'not_found'` (`SD-R07`) |
| Revoked/expired reactivation | **Prohibited** | Terminal state check in `register_auth_session()`, `resolve_active_session()`, & `revoke_auth_session()` |
| Missing `session_created_at` | **Fail closed** | Rejected before DB write (`InvalidTokenError` / SQLSTATE `22023`) |
| Direct `auth_sessions` table access | **Denied (`SD-R08`)** | Zero direct `SELECT`/`INSERT`/`UPDATE`/`DELETE` grants on `agentcloud_app` |
| Physical user deletion with tombstones | **Blocked (`SD-R06`)** | `ON DELETE RESTRICT` on `auth_sessions.user_id`; soft delete remains standard |
| Raw token storage in DB | **Prohibited** | Zero access/refresh tokens or hashes persisted in `auth_sessions` |

---

## 4. Provider Timestamp Integration (`D.3`)

Inspection of `backend/app/auth/provider.py` and `backend/app/auth/local_test_provider.py` confirms:
- `VerifiedClaims.session_created_at: datetime | None` already exists (`provider.py:34`).
- `LocalTestAuthProvider.mint_test_token()` already emits `"session_created_at": int(now.timestamp())` (`local_test_provider.py:118`).
- **Stage 2 Tightening Required:**
  1. `register_auth_session` / `resolve_active_session` Python orchestration will **require** `claims.session_created_at is not None` (fail closed with `InvalidTokenError` if absent).
  2. Reject `claims.session_created_at` in the future beyond `clock_skew_seconds` (30s) or after `claims.issued_at + clock_skew_seconds`.
  3. **Production Integration Gate (Deferred):** Live Supabase requires enabling a Custom Access Token Hook reading `auth.sessions.created_at` into `session_created_at`. Until verified on a live Supabase project, live production auth remains gated.

---

## 5. Logout & Provider Coordination Sequence (`D.6`)

1. **Cryptographically verify bearer JWT** (`provider.verify_access_token(token)`).
2. **Commit local PostgreSQL revocation FIRST** (`revoke_auth_session()` or `revoke_all_user_sessions()`). Once committed, the session is immediately dead in AgentCloud regardless of Supabase availability.
3. **Best-effort bounded provider logout** (`await provider.revoke_provider_session(token, scope="local"|"global")`), bounded by existing `AUTH_HTTP_TIMEOUT_SECONDS` (5s). Provider failure **never** rolls back or restores local access, and **no raw tokens** are stored in any retry queue or log.
4. Return structured outcome `SessionRevocationResult(session_id, status, local_revoked: bool, outcome: str, provider_revoked: bool)`. *(See `17_Phase_3B2D_Session_Security_and_Privilege_Design.md` for approved decisions `SD-01`–`SD-05` and complete executable SQL per `SD-R10`.)*

---

## 6. Stage 2 Implementation Sequence (Upon Approval)

1. Add `20261214_0003_auth_sessions.py` migration + `AuthSession` / `User.session_revoked_after` models + `AUTH_SESSION_MAX_LIFETIME_SECONDS` setting.
2. Implement `backend/app/auth/sessions.py` (using `anyio.to_thread.run_sync`, mandatory `VerifiedClaims`, same-session role verification matching `FC-C01`, restricted public exports matching `FC-C02`).
3. Add `backend/tests/test_auth_sessions_rls.py` + explicit Linux CI execution in `.github/workflows/ci.yml`.
4. Run full local + Linux CI suite, migration roundtrip (`downgrade 20261211_0002` → `upgrade head`), standalone PG preflight, `pip check`, `pip-audit`, and Phase 2 regression.
5. Open draft PR for independent review.
