# Authentication Architecture (Provider-Independent)

**Status:** Proposed (Phase 3B.2A — Implementation Deferred to 3B.2B–3B.2E)
**Date:** 11 December 2026

---

## 1. Architectural Separation of Concerns

- **External Identity Provider (Supabase Auth, `ap-south-1`):** Owns credential storage, password hashing, email verification tokens, password recovery emails, brute-force/CAPTCHA/rate-limit controls at `/auth/v1/*`, and asymmetric JWT issuance.
- **SanMitra-AgentCloud Backend (FastAPI + PostgreSQL 16):** Owns cryptographic JWT verification (`JWKS`), immediate session revocation (`auth_sessions`, `IS-03`), canonical user records (`users`), workspace memberships, RBAC, agent entitlements, and audit logging.
- **Key Principle:** FastAPI **never** implements a custom password database and **never** trusts client-supplied `X-User-Id`, `user_id`, `email`, or `role` claims as authentication evidence (`IS-04`).

---

## 2. Direct Client SDK vs. Backend-Mediated Authentication

| Criterion | Option A: Direct Client SDK (`supabase-js`) → Supabase Auth (Recommended) | Option B: Backend-Mediated (`/api/v1/auth/login` proxies password to Supabase) |
|---|---|---|
| **Password Exposure** | User passwords never touch FastAPI memory, middleware, or logs. | Passwords pass through FastAPI on every login/register/reset. |
| **Abuse & Rate Limiting** | Handled natively at Supabase `/auth/v1/*` edge + CAPTCHA hooks. | Requires duplicating full proxy rate-limiting & IP forwarding. |
| **Provider Independence** | Frontend uses a thin client adapter; backend still depends only on `AuthProvider` JWKS verification + session endpoints. | Tighter backend coupling to provider REST login/refresh payloads. |
| **3B.0 Consistency** | Matches `05_API_and_Frontend_Contracts.md` (`DR-01`). | Diverges from `05_API_and_Frontend_Contracts.md`. |

**Recommendation (`ADR-013`):** Use **Option A (Direct Client SDK Authentication)** for signup, login, email verification, token refresh, and password recovery. FastAPI exposes `/api/v1/auth/session`, `/api/v1/auth/logout`, `/api/v1/auth/logout-all`, and `/api/v1/auth/me` **only after both Phase 3B.2D and 3B.2E are complete** (`FC-06`).

**Browser SDK Persistence & XSS Controls (`FC-04`):**
- Configure Supabase JS SDK with `auth: { persistSession: false, autoRefreshToken: true, detectSessionInUrl: true }` so **neither access tokens nor refresh tokens** are written to `localStorage` or `sessionStorage`.
- **Page Reload Trade-off:** Because tokens are held in memory only, a full browser reload clears the in-memory session (requiring re-login unless a future `HttpOnly; Secure; SameSite=Lax` BFF cookie pattern is adopted in Phase 3B.5).
- **CSP & XSS:** In-memory storage does not stop active XSS; Phase 3B.5 frontend must enforce a strict `Content-Security-Policy` (`script-src 'self'`, no `unsafe-inline`).
- **Password Recovery Redirects:** Strictly allowlist `redirectTo` URLs in Supabase Auth configuration to exact SanMitra origins.

---

## 3. Provider-Independent `AuthProvider` Interface

Define a Python `Protocol` / ABC in `backend/app/auth/provider.py` (to be implemented in Phase 3B.2B):

```python
class VerifiedClaims(BaseModel):
    provider: str               # e.g. "supabase"
    subject: str                # JWT `sub` (UUID/string)
    session_id: str             # JWT `session_id` (required; never `jti` fallback without stability guarantee)
    email: str
    email_verified: bool | None # Populated only from authoritative claim/hook, never `user_metadata` or `aal`/`amr`
    full_name: str | None
    issued_at: datetime
    expires_at: datetime
    session_created_at: datetime | None  # Authoritative session/auth timestamp if available

class AuthProvider(Protocol):
    async def verify_access_token(self, token: str) -> VerifiedClaims: ...
    async def fetch_verified_user_state(self, access_token: str) -> VerifiedUserState: ...
    async def revoke_provider_session(
        self, access_token: str, *, scope: Literal["local", "global"] = "local"
    ) -> bool: ...
```

- **Concrete Implementations:**
  1. `SupabaseAuthProvider` (Production/Staging): Verifies asymmetric JWTs via `PyJWT` + `PyJWKClient` against `AUTH_JWKS_URL` (`https://<ref>.supabase.co/auth/v1/.well-known/jwks.json`), fetches authoritative `email_confirmed_at` / `last_sign_in_at` via `GET /auth/v1/user` when needed (`AR-03`), and calls `POST /auth/v1/logout?scope=local|global` using the user's Bearer token (`AR-07`).
  2. `LocalTestAuthProvider` (Unit/CI Tests ONLY — `AR-06`): Uses ephemeral in-memory ES256/RS256 keypairs generated during test execution (`₹0`, offline). **Not** a production or self-hosted fallback; startup in `production`/`staging` (or any env outside `development`/`test`) **fails closed** if `AUTH_PROVIDER=local_test`.
  3. Future `SelfHostedGoTrueProvider` / `GenericOIDCProvider`: Drop-in production fallback implementing `AuthProvider` with zero changes to FastAPI routes, PostgreSQL schema, or RLS.

---

## 4. FastAPI Authentication Dependencies

1. `get_bearer_token(authorization: str | None)`: Extracts `Bearer <token>` strictly from the `Authorization` header; rejects missing/malformed headers with `401`.
2. `get_verified_claims(token)`: Calls `AuthProvider.verify_access_token(token)`; catches expired, invalid signature, bad `iss`/`aud`, unsupported `alg`, or missing `sub`/`session_id` and raises `401` (never logging the raw token).
3. `get_current_user(claims)`:
   - Verifies session is **not revoked** and **not expired** in `auth_sessions` (`IS-03`).
   - Loads `users` row by `(auth_provider, provider_subject)` and enforces `users.status == 'active'` and `users.email_verified == True` (rejects `pending_verification`, `suspended`, `deleted` with `403`).
   - Binds transaction-local `app.current_user_id` via `set_transaction_tenant_context()` (`IS-04`).

---

## 5. Configuration & Secrets Hygiene

- **Non-Secret Auth Config (Safe in env/config):** `AUTH_PROVIDER=supabase`, `AUTH_ISSUER`, `AUTH_AUDIENCE=authenticated`, `AUTH_JWKS_URL`, `AUTH_JWKS_CACHE_TTL_SECONDS=300`, `AUTH_CLOCK_SKEW_SECONDS=30`.
- **Sensitive Auth Config (Secret Manager in prod; ACL-protected `.env` in dev):** `AUTH_SYNC_DATABASE_URL`, and only if server-side admin revocation is enabled later, `SUPABASE_SERVICE_ROLE_KEY` (never exposed to browser or logged).
- **Disabled-User & Audit Events:** Authentication failures, session creations, logouts, and revocations emit sanitized `audit_events` rows (`metadata_sanitized` excludes tokens, passwords, and raw headers).
