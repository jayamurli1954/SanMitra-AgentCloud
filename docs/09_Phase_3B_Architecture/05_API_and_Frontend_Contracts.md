# API and Frontend Contracts (Proposed)

**Status:** Proposed — No endpoints or UI screens implemented in Phase 3B.0
**Date:** 11 December 2026

---

## 1. Backend API Contracts (`/api/v1`)

All endpoints return JSON, enforce `SafeErrorMiddleware` (generic 500 on unhandled exceptions), and **never** include secrets, tokens, or financial payloads in logs or URLs.

### 1.1 Identity, JWT Validation & Session Security (`AC-03`)

*Exact `/api/v1/auth/*` endpoints depend on `DR-01` (Managed Supabase Auth vs. Self-Hosted):*
- **If Supabase Auth (Primary):** Signup, login, email verification, and password recovery occur via Supabase Auth; FastAPI exposes `GET /api/v1/me` (validates Bearer JWT via JWKS, provisions/syncs `users` row idempotently on first verified login, returns user profile & active workspace memberships) and `POST /api/v1/auth/logout-audit` (optional sanitized audit hook).
- **JWT & Session Security Controls (Mandatory):**
  - **Signature & Algorithm Allowlist:** `PyJWT` validates signature against cached JWKS (`/.well-known/jwks.json`) using an explicit asymmetric allowlist (`["RS256", "ES256", "EdDSA"]`), rejecting `none` and `HS256`.
  - **Claims & Key Rotation:** Strictly validate `iss`, `aud`, `exp`, and `nbf` (max 30s clock skew). On unknown `kid`, refresh JWKS once with rate-limited backoff.
  - **Token Storage & Refresh:** Prefer short-lived access tokens held in memory (or `HttpOnly; Secure; SameSite=Lax` BFF cookies if server-proxied) with rotating refresh tokens; avoid storing long-lived secrets in `localStorage`.
  - **Logout, Revocation & Disabled Users:** On logout, revoke the Supabase session (`auth.signOut()`) and emit a sanitized `audit_events` row. On every request, FastAPI checks internal `users.status == 'active'` in PostgreSQL so disabling/suspending a user immediately blocks access even before an existing JWT expires.
  - **CORS & CSRF:** Strict `CORSMiddleware` origin allowlist (never `*` with credentials). If `Authorization: Bearer` headers are used, CSRF is mitigated; if cookie-based sessions are used, enforce `SameSite=Lax` + CSRF token on state-changing requests.
  - **No Claim-Only AuthZ:** Never derive workspace membership, roles, or agent entitlements solely from JWT claims.
- **If Self-Hosted (Fallback):** FastAPI additionally exposes `POST /api/v1/auth/register`, `POST /api/v1/auth/verify-email`, `POST /api/v1/auth/login` (`HttpOnly; Secure; SameSite=Lax` cookie + CSRF token), `POST /api/v1/auth/logout`, `POST /api/v1/auth/forgot-password`, and `POST /api/v1/auth/reset-password`.

### 1.2 Workspaces & Memberships

| Method & Path | Auth & RBAC | Request / Response Summary | Error & Idempotency Semantics |
|---|---|---|---|
| `POST /api/v1/workspaces` | Authenticated, `email_verified=true` | Body: `{name, country_code="IN", base_currency="INR", timezone="Asia/Kolkata", locale="en-IN", fy_start_month=4}`. Creates workspace + `Owner` membership atomically. Returns `201`. | Supports `Idempotency-Key` header or unique slug handling (`409` on duplicate slug). |
| `GET /api/v1/workspaces` | Authenticated | Lists workspaces where user has `active` membership, including user's `role`. | Scoped strictly to `current_user.id`. |
| `GET /api/v1/workspaces/{workspace_id}` | Active member (`Owner`/`Admin`/`Analyst`/`Viewer`) | Returns workspace profile (`id`, `name`, `country_code`, `base_currency`, `fy_start_month`, `status`, `my_role`). | `403` if non-member or suspended workspace. |
| `PATCH /api/v1/workspaces/{workspace_id}` | `Owner` or `Admin` | Updates `name` / `fy_start_month` (and `base_currency` only before financial data exists). | `403` for `Analyst`/`Viewer`. |
| `GET /api/v1/workspaces/{workspace_id}/members` | `Owner` or `Admin` | Lists workspace memberships (user email/name, role, status). | `403` for `Analyst`/`Viewer`. |

### 1.3 Agent Catalogue, Entitlements & CFO Agent Landing

| Method & Path | Auth & RBAC | Request / Response Summary | Error Semantics |
|---|---|---|---|
| `GET /api/v1/workspaces/{workspace_id}/agents` | Active member | Lists `agent_catalogue` entries merged with the workspace's `agent_entitlements` status (`active`, `not_entitled`, `expired`, `suspended`, `revoked`, `valid_until`). | `403` if non-member. |
| `GET /api/v1/workspaces/{workspace_id}/agents/cfo` | Active member + **Active `cfo_agent` entitlement** | Returns CFO Agent landing metadata: entitlement validity, base currency (`INR`), FY config, and Phase 3C placeholder status (`workbook_ingestion_enabled: false`). | `403` with machine-readable `code`: `entitlement_missing` \| `entitlement_expired` \| `entitlement_suspended` \| `entitlement_revoked`. |

---

## 2. Frontend Route Map & Onboarding Flow

| Route | Auth Guard | Purpose |
|---|---|---|
| `/` | Public | Redirects to `/dashboard` if authenticated, else `/login` |
| `/login`, `/register`, `/verify-email`, `/forgot-password` | Public | Identity registration, verification, login, recovery |
| `/onboarding/workspace` | Authenticated (`email_verified`) | Create first company workspace (`name`, `INR`, `April–March FY`) |
| `/workspaces/:workspaceId/agents` | Authenticated + Member | Agent Catalogue screen showing **CFO Agent** (with entitlement badge) and future locked/coming-soon agents |
| `/workspaces/:workspaceId/agents/cfo` | Authenticated + Member + **Active Entitlement** | Protected **CFO Agent Landing Page** (displays company context, `INR` currency, FY, and "Workbook ingestion coming in Phase 3C" state) |
| `/workspaces/:workspaceId/access-denied` | Authenticated | Clear UX for `entitlement_missing`, `entitlement_expired`, `entitlement_suspended`, or `403` |

**Security Note:** Frontend route guards only improve UX; every data fetch and action is independently gated by the FastAPI backend.
