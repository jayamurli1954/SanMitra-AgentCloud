# Phase 3B.2 API Contract (Reconciled)

**Status:** Proposed (Phase 3B.2A — No endpoints implemented)
**Date:** 11 December 2026

---

## 1. Reconciliation with Existing Codebase & Phase 3B.0

- **Existing:** `backend/app/main.py` mounts `health_router` at `/api/health`.
- **Phase 3B.0 (`05_API_and_Frontend_Contracts.md`):** Specified `/api/v1` with direct client SDK auth + `GET /api/v1/me` + `POST /api/v1/auth/logout-audit`.
- **Reconciled Phase 3B.2 Contract (`/api/v1/auth/*`):** Keep signup, login, email verification, token refresh, and password recovery on the **Supabase Auth client SDK** (zero password exposure to FastAPI; `persistSession: false`). FastAPI endpoints below are **kept unmounted/inaccessible until both Phase 3B.2D and Phase 3B.2E are complete** (`FC-06`):

| Method | Path | Auth Required | Purpose |
|---|---|---|---|
| `POST` | `/api/v1/auth/session` | Verified Bearer JWT | Validates JWT, runs `agentcloud_auth_sync` (`upsert_identity_user`), registers active session in `auth_sessions`, emits `audit_events`, returns user + session status. |
| `GET` | `/api/v1/auth/me` | Verified Bearer JWT + Active `auth_sessions` | Returns verified `users` profile (`id`, `email`, `full_name`, `status`, `email_verified`) — never from JWT claims alone. |
| `GET` | `/api/v1/auth/session` | Verified Bearer JWT + Active `auth_sessions` | Returns permitted session metadata (`session_id`, `expires_at`, `status`) without returning raw tokens. |
| `POST` | `/api/v1/auth/logout` | Verified Bearer JWT + Active `auth_sessions` | Immediately revokes current `provider_session_id` in `auth_sessions` (`IS-03`) and emits `audit_events`. |
| `POST` | `/api/v1/auth/logout-all` | Verified Bearer JWT + Active `auth_sessions` | Immediately revokes all active `auth_sessions` for `current_user.id` (`IS-03`) and emits `audit_events`. |

*Note:* `POST /api/v1/auth/register`, `login`, `refresh`, `password/reset`, and `password/update` are **not** proxied through FastAPI in the primary Supabase Auth architecture (`ADR-013`), avoiding unnecessary password handling on the backend. They would only be added if the Self-Hosted fallback (`DR-01` Option B) is activated.
