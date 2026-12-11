# JWT and Session Security Design (`IS-03`)

**Status:** Proposed (Phase 3B.2A — Resolves `IS-03`)
**Date:** 11 December 2026

---

## 1. Cryptographic JWT Verification Rules

| Control | Enforcement Rule |
|---|---|
| **Algorithm Allowlist** | Explicit allowlist `["ES256", "RS256", "EdDSA"]`. Reject `none`, `HS256`, and any symmetric algorithm. |
| **Signature & JWKS** | Verified against `AUTH_JWKS_URL` using `PyJWT` (`PyJWKClient`) with `cache_jwk_set=True` (`TTL=300s`). |
| **Key Rotation** | On unknown `kid`, trigger at most **one** rate-limited JWKS refresh (cooldown ≥ 10s) to prevent JWKS-flood DoS. |
| **Issuer (`iss`)** | Exact match against `AUTH_ISSUER` (e.g., `https://<ref>.supabase.co/auth/v1`). |
| **Audience (`aud`)** | Exact match against `AUTH_AUDIENCE` (`authenticated`). |
| **Expiry (`exp`) & `nbf`** | Required `exp`; enforce `exp` and `nbf` (if present) with `leeway=30` seconds max clock skew. |
| **Subject (`sub`) & `session_id`** | Must be non-empty valid UUID/string; reject tokens lacking `sub` or `session_id`. |
| **Email Verified** | Require verified email (`email_verified == true` or Supabase `aal`/`amr`/confirmed claim + DB `users.email_verified`) for protected routes. |
| **Logging** | **Prohibited:** Never log raw JWTs, refresh tokens, `Authorization` headers, or JWKS private material. |

---

## 2. Explicit Resolution of `IS-03` (Immediate Session Revocation)

**Why Stateless JWT Validation Alone Fails `IS-03`:**
Supabase Auth's `signOut()` revokes the **refresh token**, but any already-issued access-token JWT remains cryptographically valid until `exp` (default 5–60 minutes depending on project config). Therefore, stateless JWT validation alone **cannot** enforce immediate logout or compromised-session termination.

**SanMitra-AgentCloud `IS-03` Enforcement Mechanism (PostgreSQL `auth_sessions` Registry):**
1. **Session Registration (`POST /api/v1/auth/session`):** After client SDK login, the frontend calls `POST /api/v1/auth/session` with its verified Bearer JWT. FastAPI validates the JWT, synchronizes the user via `agentcloud_auth_sync`, and records `(user_id, auth_provider, provider_session_id, expires_at)` in `public.auth_sessions` (`revoked_at IS NULL`).
2. **Per-Request Enforcement:** On every protected request, `get_current_user()` checks `auth_sessions` for `(provider_session_id, user_id)` where `revoked_at IS NULL AND expires_at > now()`.
   - *Design Choice (`ADR-014`):* **Fail-closed** — a valid JWT whose `session_id` has no active (unrevoked, unexpired) row in `auth_sessions` is rejected with `401 Session revoked or not registered`.
3. **Single-Session Logout (`POST /api/v1/auth/logout`):** Sets `revoked_at = now()`, `revocation_reason = 'user_logout'` on the current `provider_session_id` row in `auth_sessions` and emits an `audit_events` row. Subsequent requests using that same access JWT are **immediately rejected** (`401`), even before `exp`.
4. **All-Session / Compromised-Session Logout (`POST /api/v1/auth/logout-all`):** Sets `revoked_at = now()`, `revocation_reason = 'user_logout_all'` on **all** active `auth_sessions` rows for `user_id`.
5. **Disabled/Suspended Users:** `get_current_user()` also checks `users.status == 'active'`; suspending or deleting a user immediately blocks all requests across all sessions.

---

## 3. Token Lifetimes, Refresh & Provider Outage Behaviour

- **Access Token Lifetime:** Recommend **5–15 minutes** (configured in Supabase Auth).
- **Refresh Token Lifecycle:** Rotating refresh tokens managed by Supabase Auth SDK (`autoRefreshToken: true`); on refresh, the client receives a new access JWT with the same `session_id` (or if rotated to a new `session_id`, calls `POST /api/v1/auth/session` idempotently).
- **Absolute Session Expiry:** `auth_sessions.expires_at` capped at max 7 days (configurable), requiring re-authentication after expiry.
- **Provider Outage Behaviour:**
  - If JWKS is already cached in memory and still valid, ongoing verification continues without hitting Supabase.
  - If JWKS cache is cold/expired and Supabase is unreachable, protected endpoints **fail closed (`503` / `401`)** — never bypass signature verification.
