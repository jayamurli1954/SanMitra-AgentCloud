# Phase 3B.2 Implementation and Test Plan

**Status:** Proposed (Phase 3B.2A — Pending Founder Approval)
**Date:** 11 December 2026

---

## 1. Work Package Roadmap (`3B.2B` – `3B.2F`)

| Package | Scope & Dependencies | Proposed Files | Schema / Pkg Changes | Acceptance Criteria & Effort |
|---|---|---|---|---|
| **3B.2B: Auth Foundation** | `AuthProvider` interface, `SupabaseAuthProvider`, `LocalTestAuthProvider`, JWKS/`PyJWT` verification, FastAPI deps. *Dep:* Package approval for `PyJWT[crypto]`, `httpx`. | `backend/app/auth/{__init__,provider,jwt_verifier,dependencies}.py`, `backend/app/core/config.py` | **No schema change.** Requires `PyJWT[crypto]` + runtime `httpx` approval. | All JWT positive/negative unit tests pass; 0 secrets logged. *(~1–2 days, ₹0)* |
| **3B.2C: Identity Lifecycle** | `agentcloud_auth_sync` engine, `upsert_identity_user()` wrapper, `409` email-collision handling, `GET /api/v1/auth/me`. *Dep:* 3B.2B. | `backend/app/auth/sync.py`, `backend/app/api/v1/auth.py`, `backend/app/main.py` | **No schema change.** | Verified JWT syncs `users`; `suspended`/`deleted` blocked (`403`); `409` on collision. *(~1 day, ₹0)* |
| **3B.2D: Session Management (`IS-03`)** | `auth_sessions` migration, `register_auth_session` / `revoke_auth_session` / `revoke_all_user_sessions` `SECURITY DEFINER` fns, `POST /session`, `GET /session`, `POST /logout`, `POST /logout-all`. *Dep:* 3B.2C. | `backend/migrations/versions/202612xx_0003_auth_sessions.py`, `backend/app/db/models.py`, `backend/app/auth/sessions.py` | **New table `auth_sessions`** + `FORCE RLS` + 3 `SECURITY DEFINER` fns. | Revoked JWT immediately returns `401` before `exp`; `logout-all` revokes all sessions. *(~1–2 days, ₹0)* |
| **3B.2E: PG Security Integration** | Request-scoped DB session dependency with `set_transaction_tenant_context()`, pool-reset verification, `audit_events` for auth actions. *Dep:* 3B.2D. | `backend/app/db/session.py`, `backend/app/auth/audit.py` | **No schema change.** | Pooled sequential User A → User B tests show zero context leakage. *(~1 day, ₹0)* |
| **3B.2F: Security Testing & Acceptance** | Full 23-item security test matrix, 47+ existing regression tests, Linux CI `postgres:16`, implementation report, Founder acceptance. *Dep:* 3B.2E. | `backend/tests/test_auth_jwt.py`, `backend/tests/test_auth_sessions_rls.py`, `docs/11_Phase_3B2_Authentication/...` | **No schema change.** | 100% pass, 0 skipped, Linux CI green, ₹0 expenditure. *(~1 day, ₹0)* |

---

## 2. Rollback Strategy

- **3B.2B/3B.2C:** Pure application-layer modules; revertible via `git revert` with zero database impact.
- **3B.2D (`0003_auth_sessions`):** Reversible via `alembic downgrade 20261211_0002` (tested in Linux CI roundtrip before merge).
- **Zero-Cost Guarantee:** All 3B.2B–3B.2F tests run locally and in Linux CI using `LocalTestAuthProvider` (ephemeral in-memory ES256/RS256 keys + mock JWKS) and local/CI PostgreSQL 16 — **₹0 / $0**.
