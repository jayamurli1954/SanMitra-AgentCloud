# Phase 3B.2 Implementation and Test Plan

**Status:** Proposed (Phase 3B.2A — Pending Independent Review & Founder Approval)
**Date:** 11 December 2026

---

## 1. Work Package Roadmap (`3B.2B` – `3B.2F`)

*Security Gate:* No intermediate work package exposes protected user endpoints before `auth_sessions` (`IS-03`) and `resolve_active_session()` (`AR-04`) are in place in **3B.2D**.

| Package | Scope & Dependencies | Proposed Files | Schema / Pkg Changes | Acceptance Criteria & Effort |
|---|---|---|---|---|
| **3B.2B: Auth Foundation** | `AuthProvider` interface, `SupabaseAuthProvider`, `LocalTestAuthProvider` (env-isolated per `AR-06`), JWKS/`PyJWT` verification, FastAPI auth deps (no protected user routes exposed yet). *Dep:* Package approval. | `backend/app/auth/{__init__,provider,jwt_verifier,dependencies}.py`, `backend/app/core/config.py` | **No schema change.** Requires `PyJWT[crypto]` + runtime `httpx` approval. | All JWT & `AR-06` isolation unit tests pass; 0 secrets logged. *(~1–2 days, ₹0)* |
| **3B.2C: Identity Lifecycle** | `agentcloud_auth_sync` engine, `upsert_identity_user()` wrapper, `409` email-collision handling, authoritative `email_confirmed_at` sync (`AR-03`). *(Protected routes gated behind 3B.2D.)* *Dep:* 3B.2B. | `backend/app/auth/sync.py` | **No schema change.** | Verified JWT syncs `users`; `suspended`/`deleted` blocked (`403`); `409` on collision. *(~1 day, ₹0)* |
| **3B.2D: Session Management (`IS-03`)** | `auth_sessions` + `users.session_revoked_after` migration, `resolve_active_session` / `register_auth_session` / `revoke_auth_session` / `revoke_all_user_sessions` `SECURITY DEFINER` fns, `/api/v1/auth/{session,me,logout,logout-all}` exposed together. *Dep:* 3B.2C. | `backend/migrations/versions/202612xx_0003_auth_sessions.py`, `backend/app/db/models.py`, `backend/app/auth/sessions.py`, `backend/app/api/v1/auth.py`, `backend/app/main.py` | **New `auth_sessions` + `users.session_revoked_after`** + `FORCE RLS` + 4 `SECURITY DEFINER` fns. | Revoked JWT immediately returns `401` before `exp`; `AR-01`/`AR-02`/`AR-05` tests pass. *(~1–2 days, ₹0)* |
| **3B.2E: PG Security Integration** | Request-scoped DB session dependency with `set_transaction_tenant_context()`, pool-reset verification, `audit_events` for auth actions. *Dep:* 3B.2D. | `backend/app/db/session.py`, `backend/app/auth/audit.py` | **No schema change.** | Pooled sequential User A → User B tests show zero context leakage. *(~1 day, ₹0)* |
| **3B.2F: Security Testing & Acceptance** | Full security test matrix (`AR-01`–`AR-08`), 47+ existing regression tests, Linux CI `postgres:16`, implementation report, Founder acceptance. *Dep:* 3B.2E. | `backend/tests/test_auth_jwt.py`, `backend/tests/test_auth_sessions_rls.py`, `docs/11_Phase_3B2_Authentication/...` | **No schema change.** | 100% pass, 0 skipped, Linux CI green, ₹0 expenditure. *(~1 day, ₹0)* |

---

## 2. Candidate Dependency Assessment (`AR-08` — Not Installed Yet)

| Package | Candidate Pin | License | Justification & Locking |
|---|---|---|---|
| `PyJWT[crypto]` | `PyJWT==2.10.1` + `cryptography` | MIT (`PyJWT`) / Apache-2.0 OR BSD-3-Clause (`cryptography`) | Asymmetric `ES256`/`RS256`/`EdDSA` JWT & JWKS verification (`PyJWKClient`). Compiled into `requirements.lock` via `uv pip compile --generate-hashes` and scanned with `pip-audit` before 3B.2B install. |
| `httpx` | `httpx==0.29.0` | BSD-3-Clause | Already audited in `backend/requirements-dev.lock`; promoted to `requirements.txt` for `GET /auth/v1/user` (`AR-03`) and `POST /auth/v1/logout` (`AR-07`) with explicit timeouts. |

---

## 3. Rollback Strategy

- **3B.2B/3B.2C:** Pure application-layer modules; revertible via `git revert` with zero database impact.
- **3B.2D (`0003_auth_sessions`):** Reversible via `alembic downgrade 20261211_0002` (tested in Linux CI roundtrip before merge).
- **Zero-Cost Guarantee:** All 3B.2B–3B.2F tests run locally and in Linux CI using `LocalTestAuthProvider` (ephemeral in-memory ES256/RS256 keys + mock JWKS) and local/CI PostgreSQL 16 — **₹0 / $0**.
