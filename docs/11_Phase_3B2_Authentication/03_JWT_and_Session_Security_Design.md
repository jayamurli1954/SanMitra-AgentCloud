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
| **Subject (`sub`) & `session_id`** | Must be non-empty valid UUID/string; reject tokens lacking `sub` or `session_id`. Do **not** fall back to `jti` across refresh unless provider stability is guaranteed (`AR-07`). |
| **Email Verified (`AR-03`)** | **Never** infer from `aal`, `amr`, or client-editable `user_metadata`. Establish authoritatively via `GET /auth/v1/user` (`email_confirmed_at IS NOT NULL`) or a Supabase Custom Access Token Hook (`app_metadata.email_verified == true`), paired with DB `users.email_verified`. Fail closed (`403`) if unavailable. |
| **Logging** | **Prohibited:** Never log raw JWTs, refresh tokens, `Authorization` headers, or JWKS private material. |

---

## 2. Explicit Resolution of `IS-03` (`AR-01`, `AR-02`, `AR-05`, `AR-07`)

**Why Stateless JWT Validation Alone Fails `IS-03`:**
Supabase Auth's `signOut()` revokes refresh tokens, leaving already-issued access-token JWTs cryptographically valid until `exp` (`600s` provisional default).

**Session State Machine (`AR-01` & `AR-05`):**
- States: `active` → `revoked` (terminal) or `expired` (terminal).
- **No Reactivation (`AR-01`):** `register_auth_session()` uses `ON CONFLICT (auth_provider, provider_session_id)` and **rejects** (`401`) any session whose `status = 'revoked'`, `revoked_at IS NOT NULL`, or `expires_at <= now()`. Revoked rows are retained at least until `expires_at + 24h` to block replay.
- **Immutable Lifetimes (`AR-05`):** `created_at` and `authenticated_at` are immutable; `expires_at = created_at + 7 days` (provisional absolute lifetime) is **never** extended by token refresh or idempotent `POST /api/v1/auth/session`. Refresh/idempotent calls only update `last_seen_at` on `active` sessions.

**Complete `logout-all` Enforcement (`AR-02`):**
- `public.users.session_revoked_after` (`timestamptz`) is updated atomically by `revoke_all_user_sessions()`, alongside revoking all `auth_sessions` rows for `user_id` and calling Supabase `POST /auth/v1/logout?scope=global` (best-effort; local revocation always succeeds even if provider call fails, with retry/audit logging per `AR-07`).
- When registering a previously unregistered `session_id` via `POST /api/v1/auth/session`, FastAPI **never** relies on JWT `iat` alone. It checks authoritative `session_created_at` / `last_sign_in_at` (from `GET /auth/v1/user` or Custom Access Token Hook) against `users.session_revoked_after`; if earlier or unavailable when `session_revoked_after` is set, registration **fails closed (`401`)**.

**Browser Token Storage & Recovery (`AR-07`):**
- Store access tokens **in memory only** (never `localStorage`, mitigating XSS exfiltration). Password recovery redirect URLs must be strictly allowlisted in Supabase Auth (`redirectTo` validated against known origins).

---

## 3. Token Lifetimes, Refresh & Provider Outage Behaviour

- **Access Token Lifetime:** Recommend **5–15 minutes** (configured in Supabase Auth).
- **Refresh Token Lifecycle:** Rotating refresh tokens managed by Supabase Auth SDK (`autoRefreshToken: true`); on refresh, the client receives a new access JWT with the same `session_id` (or if rotated to a new `session_id`, calls `POST /api/v1/auth/session` idempotently).
- **Absolute Session Expiry:** `auth_sessions.expires_at` capped at max 7 days (configurable), requiring re-authentication after expiry.
- **Provider Outage Behaviour:**
  - If JWKS is already cached in memory and still valid, ongoing verification continues without hitting Supabase.
  - If JWKS cache is cold/expired and Supabase is unreachable, protected endpoints **fail closed (`503` / `401`)** — never bypass signature verification.
