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

**Session State Machine & Retention (`FC-01`, `AR-05`):**
- States: `active` → `revoked` (terminal) or `expired` (terminal).
- **No Reactivation (`AR-01`):** `register_auth_session()` uses `ON CONFLICT (auth_provider, provider_session_id)` and **rejects** (`401`) any row with `status != 'active'`, `revoked_at IS NOT NULL`, or `expires_at <= now()`.
- **Tombstone Retention (`FC-01`):** Never delete revoked/expired `auth_sessions` records solely because `expires_at + 24h` elapsed while a provider refresh token may remain alive. Retain minimal session tombstones (`id`, `user_id`, `auth_provider`, `provider_session_id`, `status`, `revoked_at`, `expires_at`) until the provider session is conclusively invalidated or an independently enforced maximum provider session lifetime has elapsed.
- **Immutable Lifetimes (`FC-03`):** Anchor `authenticated_at` to authoritative session-bound `session_created_at` (via Supabase Custom Access Token Hook reading `auth.sessions.created_at`). `expires_at = authenticated_at + 7 days` (provisional absolute lifetime) is **never** extended by token refresh or idempotent `POST /api/v1/auth/session`. If `session_created_at` is unavailable, fail closed rather than silently extending lifetime from local registration time.

**Complete `logout-all` Enforcement (`FC-02`):**
- `public.users.session_revoked_after` (`timestamptz`) is updated atomically by `revoke_all_user_sessions()` while holding a row lock (`SELECT ... FOR UPDATE` on `public.users WHERE id = v_user_id`), serializing concurrent `register_auth_session()` and `logout-all` calls.
- **Session-Bound Evidence Only:** Account-level `last_sign_in_at` is **never** used as proof of a specific session's authentication time. `register_auth_session()` requires session-bound `session_created_at` (from `auth.sessions.created_at` via Custom Access Token Hook); if `session_revoked_after IS NOT NULL` and `session_created_at` is absent or `<= session_revoked_after`, registration **fails closed (`401`)**.
- **Provider Logout Coordination (`FC-04`, `AR-07`):** Local PostgreSQL revocation commits first; `POST /auth/v1/logout?scope=local|global` runs best-effort with bounded retries (never persisting raw access or refresh tokens in retry queues or logs) and logs sanitized `audit_events` on partial failure.

**Email Change & Verification Integrity (`FC-04`):**
- On email change in Supabase, `users.email_verified` is refreshed from authoritative `GET /auth/v1/user` (`email_confirmed_at`); a stale JWT claiming an older verified state **never** restores invalidated email verification.

---

## 3. Token Lifetimes, Refresh & Provider Outage Behaviour

- **Access Token Lifetime:** Provisional default **600 seconds** (10 minutes; configured in Supabase Auth).
- **Refresh Token Lifecycle:** Rotating refresh tokens managed by Supabase Auth SDK (`autoRefreshToken: true`); on refresh, the client receives a new access JWT with the same `session_id` (or if rotated to a new `session_id`, calls `POST /api/v1/auth/session` idempotently).
- **Absolute Session Expiry:** `auth_sessions.expires_at` capped at max 7 days (configurable), requiring re-authentication after expiry.
- **Provider Outage Behaviour:**
  - If JWKS is already cached in memory and still valid, ongoing verification continues without hitting Supabase.
  - If JWKS cache is cold/expired and Supabase is unreachable, protected endpoints **fail closed (`503` / `401`)** — never bypass signature verification.
