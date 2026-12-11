# Identity Synchronisation and PostgreSQL RLS Design

**Status:** Proposed (Phase 3B.2A — No migrations executed)
**Date:** 11 December 2026

---

## 1. Role Separation & Least-Privilege Boundaries

Preserves all four Phase 3B.1 roles without modification to their privileges:

| Role | Phase 3B.2 Responsibility |
|---|---|
| `agentcloud_migrator` | Runs approved Phase 3B.2D migration (e.g., `auth_sessions` table + RLS/functions) only. |
| `agentcloud_auth_sync` | Executes `public.upsert_identity_user(...)` **only after** cryptographic JWT verification (`SR-07`). Zero direct table access. |
| `agentcloud_security_definer` | Owns `upsert_identity_user()` and proposed session-lifecycle `SECURITY DEFINER` functions (`search_path = pg_catalog, public, pg_temp`). |
| `agentcloud_app` | Normal runtime role; reads `users`/`auth_sessions` under RLS after `set_transaction_tenant_context(user_id=...)`. |

---

## 2. Verified Identity Synchronisation (`SR-07` & `IS-04`)

- **Trigger Point:** `upsert_identity_user()` is invoked via a dedicated `agentcloud_auth_sync` SQLAlchemy engine **only** inside `POST /api/v1/auth/session` (or first-login sync) **after** `AuthProvider.verify_access_token()` succeeds.
- **Stable Identity Key:** `(auth_provider, provider_subject)` (`uq_users_provider_subject`). Email alone is **never** used to link or authenticate accounts.
- **Identified Edge Case in Existing `upsert_identity_user()` (`20261211_0002`):**
  - `users` has both `uq_users_provider_subject` and `uq_users_email_lower`. If a different `(auth_provider, provider_subject)` presents an email already claimed by another row, `INSERT ... ON CONFLICT (auth_provider, provider_subject)` raises a `UniqueViolation` on `uq_users_email_lower`.
  - **Required Handling (Phase 3B.2C):** Catch `IntegrityError` on `uq_users_email_lower` and return a safe `409 Conflict` ("Account identity conflict") without auto-merging accounts (preventing pre-hijacking/account takeover).
- **Disabled Account Protection (`SR-07`):** `upsert_identity_user()` already preserves `suspended` and `deleted` statuses. FastAPI additionally checks `users.status == 'active'` and returns `403 Forbidden` if `suspended` or `deleted`.

---

## 3. Proposed Schema Addition (Deferred to Phase 3B.2D Migration)

Add `public.auth_sessions` (owned by `agentcloud_migrator`, `FORCE ROW LEVEL SECURITY` enabled):

- `id` (`uuid PK`)
- `user_id` (`uuid FK -> users.id ON DELETE CASCADE`)
- `auth_provider` (`text NOT NULL`)
- `provider_session_id` (`text NOT NULL`)
- `status` (`text CHECK (status IN ('active', 'revoked', 'expired'))`)
- `revoked_at` (`timestamptz NULL`), `revocation_reason` (`text NULL`)
- `expires_at` (`timestamptz NOT NULL`), `created_at` (`timestamptz NOT NULL`), `last_seen_at` (`timestamptz NOT NULL`)
- Unique index: `(auth_provider, provider_session_id)`.
- **RLS & Functions:** `agentcloud_app` gets `SELECT` scoped to `user_id = current_setting('app.current_user_id', true)::uuid`. Session registration and revocation use `SECURITY DEFINER` functions owned by `agentcloud_security_definer` (`register_auth_session`, `revoke_auth_session`, `revoke_all_user_sessions`) so `agentcloud_app` cannot forge another user's session.

---

## 4. Connection-Pool & Transaction-Local Context Safety

- **Transaction-Local Only:** `set_transaction_tenant_context(session, user_id=..., workspace_id=...)` uses `pg_catalog.set_config(..., true)` (`is_local = true`), which PostgreSQL automatically clears on `COMMIT` or `ROLLBACK`.
- **FastAPI Request Lifecycle:**
  1. Each request opens a SQLAlchemy `Session` inside a `try / commit / except rollback / finally close` block.
  2. `set_transaction_tenant_context()` is called **only after** `get_current_user()` succeeds.
  3. On exception or request completion, `session.rollback()` / `session.close()` returns a clean connection to the pool with zero residual `app.current_user_id` or `app.current_workspace_id`.
  4. `test_postgres_rls.py` already verifies pool/transaction isolation; Phase 3B.2E will add explicit connection-pool reuse tests across sequential requests with different users.
