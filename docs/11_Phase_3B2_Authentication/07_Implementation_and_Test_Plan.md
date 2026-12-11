# Phase 3B.2 Implementation and Test Plan

**Status:** Proposed (Phase 3B.2A — Pending Independent Review & Founder Approval)
**Date:** 11 December 2026

---

## 1. Work Package Roadmap (`3B.2B` – `3B.2F`)

*Security Gate (`FC-06`):* `/api/v1/auth/*` endpoints remain **unmounted/inaccessible** until **both** Phase 3B.2D (`auth_sessions` + `SECURITY DEFINER` lifecycle functions) and Phase 3B.2E (request-scoped DB session + `set_transaction_tenant_context()` + pool-reset safety) are complete.

| Package | Scope & Dependencies | Proposed Files | Schema / Pkg Changes | Acceptance Criteria & Effort |
|---|---|---|---|---|
| **3B.2B: Auth Foundation** | `AuthProvider` interface, `SupabaseAuthProvider`, `LocalTestAuthProvider` (env-isolated per `AR-06`), JWKS/`PyJWT` verification, FastAPI auth deps (no protected user routes mounted). *Dep:* Package approval. | `backend/app/auth/{__init__,provider,jwt_verifier,dependencies}.py`, `backend/app/core/config.py` | **No schema change.** Requires `PyJWT[crypto]>=2.15.1` + runtime `httpx` approval. | All JWT & `AR-06` isolation unit tests pass; 0 secrets logged. *(~1–2 days, ₹0)* |
| **3B.2C: Identity Lifecycle** | `agentcloud_auth_sync` engine, `upsert_identity_user()` wrapper, `409` email-collision handling, authoritative `email_confirmed_at` sync (`AR-03`, `FC-04`). *(Routes still unmounted.)* *Dep:* 3B.2B. | `backend/app/auth/sync.py` | **No schema change.** | Verified JWT syncs `users`; `suspended`/`deleted` blocked (`403`); `409` on collision. *(~1 day, ₹0)* |
| **3B.2D: Session Management (`IS-03`)** | `auth_sessions` + `users.session_revoked_after` migration, `resolve_active_session` / `register_auth_session` / `revoke_auth_session` / `revoke_all_user_sessions` `SECURITY DEFINER` fns (with `SELECT ... FOR UPDATE` serialization per `FC-02`, tombstones per `FC-01`). *(Routes still unmounted until 3B.2E.)* *Dep:* 3B.2C. | `backend/migrations/versions/202612xx_0003_auth_sessions.py`, `backend/app/db/models.py`, `backend/app/auth/sessions.py` | **New `auth_sessions` + `users.session_revoked_after`** + `FORCE RLS` + 4 `SECURITY DEFINER` fns. | `FC-01`/`FC-02`/`FC-03` DB-level tests pass; `alembic` roundtrip clean in dev/CI. *(~1–2 days, ₹0)* |
| **3B.2E: PG Security Integration** | Request-scoped DB session dependency with `set_transaction_tenant_context()`, pool-reset verification, `audit_events` for auth actions, **mount `/api/v1/auth/{session,me,logout,logout-all}` router** (`FC-06`). *Dep:* 3B.2D. | `backend/app/db/session.py`, `backend/app/auth/audit.py`, `backend/app/api/v1/auth.py`, `backend/app/main.py` | **No schema change.** | Pooled sequential User A → User B tests show zero context leakage; endpoints live. *(~1 day, ₹0)* |
| **3B.2F: Security Testing & Acceptance** | Full security test matrix (`AR-01`–`AR-08`, `FC-01`–`FC-06`), 47+ existing regression tests, Linux CI `postgres:16`, implementation report, Founder acceptance. *Dep:* 3B.2E. | `backend/tests/test_auth_jwt.py`, `backend/tests/test_auth_sessions_rls.py`, `docs/11_Phase_3B2_Authentication/...` | **No schema change.** | 100% pass, 0 skipped, Linux CI green, ₹0 expenditure. *(~1 day, ₹0)* |

---

## 2. Validated Candidate Dependencies (`FC-05` — Not Installed Yet)

*Note:* Planned `pip-audit` and hash-locking below are **pre-installation gates for Phase 3B.2B**, not completed audits on newly proposed packages.

| Package | Validated Candidate | License | Security Advisory Assessment (`11 Dec 2026`) & Compatibility |
|---|---|---|---|
| `PyJWT[crypto]` | **`PyJWT>=2.15.1`** + `cryptography` | MIT (`PyJWT`) / Apache-2.0 OR BSD-3-Clause (`cryptography`) | **Important (`FC-05`):** Earlier candidate `2.10.1` is affected by `CVE-2026-32597`/`CVE-2026-48524` (`crit` header), `CVE-2026-48525` (detached JWS DoS), and `CVE-2026-48523`/`48526` (JWK misuse). Upgrading candidate to **`>=2.15.1`** resolves these advisories; compatible with Python 3.11. |
| `httpx` | **`httpx==0.29.0`** (with `anyio==4.16.0`, `certifi==2026.11.20`, `h11==0.16.0`, `httpcore==1.0.9`, `idna==3.21`) | BSD-3-Clause | Already hash-locked in `backend/requirements-dev.lock` and compatible with `FastAPI 0.165.2`. **Advisory note (`CVE-2026-142228`):** `httpx <= 0.29.0` has an unbounded response decompression risk; mitigate by calling **only** trusted Supabase Auth URLs with strict timeouts and explicit response byte limits (or upgrade if a patched release is available at 3B.2B lock time). |

**Locking & Audit Procedure (Before 3B.2B Install):** Compile `requirements.lock` via `uv pip compile --generate-hashes --python-version 3.11`, run `pip-audit -r backend/requirements.lock --require-hashes` (0 findings required), and obtain Founder package approval.

---

## 3. Rollback Strategy (`FC-06`)

- **3B.2B/3B.2C:** Pure application-layer modules; revertible via `git revert` with zero database impact.
- **3B.2D (`0003_auth_sessions`):** Reversible via `alembic downgrade 20261211_0002` in **ephemeral/CI/dev** databases only. **Production Rollback Warning:** Production rollback must **never** silently drop `auth_sessions` / `session_revoked_after` and restore previously revoked access; keep `/api/v1/auth/*` disabled or retain revocation tombstones.
- **Zero-Cost Guarantee:** All 3B.2B–3B.2F tests run locally and in Linux CI using `LocalTestAuthProvider` (ephemeral in-memory ES256/RS256 keys + mock JWKS) and local/CI PostgreSQL 16 — **₹0 / $0**.
