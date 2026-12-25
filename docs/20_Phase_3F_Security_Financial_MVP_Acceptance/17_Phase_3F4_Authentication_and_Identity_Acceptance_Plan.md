# Phase 3F.4.1 — Production Authentication & Identity Acceptance Plan

- **Status:** `proposed` (planning only — **no live Supabase project, SMTP account, or API keys created**)
- **Cross-References:** `IS-03`, `IS-04`, `SR-07`, `DI-P01`, `FE-P01`, `BA-P02`

---

## 1. Required Production Identity Contract

| Control | Current Implementation | Live Staging / Production Requirement | Gate |
|---|---|---|---|
| **Authentication Provider** | `LocalTestAuthProvider` (test/dev only); Supabase JWKS verifier implemented in `backend/app/auth/` | Live Supabase Auth project in **`ap-south-1` (Mumbai)**; `AUTH_PROVIDER=supabase`, `AGENTCLOUD_ENV=production` | `IS-03`, `IS-04` |
| **Verified Email** | `email_verified` enforced in backend & `DI-P01` query | Enable Supabase "Confirm email" mandatory; reject unverified email tokens with `401`/`403` | `IS-03`, `SR-07` |
| **Server-Derived Identity** | `sub` → `users.id`, `session_id` → `auth_sessions.id` mapped server-side | Never trust client-supplied `user_id`, `email`, or `workspace_id` ownership claims | `IS-04` |
| **Original Auth Timestamp** | `session_created_at` / `authenticated_at` checked against `session_revoked_after` | Verify live Supabase JWT carries authoritative `iat` / `session_id` (or documented fallback claim contract) so global logout invalidates pre-cutoff sessions | `IS-03` |
| **Issuer & Audience** | `AUTH_ISSUER` & `AUTH_AUDIENCE` validated strictly in `JWTVerifier` | Pin exact `https://<project-ref>.supabase.co/auth/v1` and `authenticated` | `IS-04` |
| **JWKS Rotation** | `Httpx2JWKSClient` with bounded caching & timeout | Test simulated `kid` rotation without downtime; confirm unknown `kid` fails closed (`401`) | `IS-03` |
| **Token Refresh Lifecycle** | Frontend holds tokens in memory only (`FE-05`) | Implement/verify Supabase Auth refresh flow (or explicit re-auth on expiry) without writing tokens or financial payloads to `localStorage`/`sessionStorage` | `IS-03`, `FE-P01` |
| **Local & Global Logout** | `POST /api/v1/auth/logout` & `logout-all` write PostgreSQL revocation tombstones | Verify both DB tombstone AND live Supabase session revocation (`global` sign-out invalidates refresh tokens) | `IS-03` |
| **Password Recovery** | Handled by Supabase Auth UI/flows (not yet wired in React shell) | Configure custom SMTP, short-lived recovery links, rate limits, and post-reset session revocation | `OPS-01` |
| **SMTP Delivery** | Not provisioned | Verify `SPF`, `DKIM`, `DMARC`, TLS, bounce handling, and sender domain reputation before pilot | `OPS-02` |
| **Prod Dev-Auth Lockout** | `DEV_TOKEN_AUTH_ENABLED = import.meta.env.DEV \|\| import.meta.env.VITE_ENABLE_DEV_TOKEN_AUTH === "true"` | Confirm prod bundle never exposes `#jwt-input` and backend rejects `local_test` tokens | `FE-F04`, `IS-04` |

---

## 2. Live Staging Acceptance Test Matrix (Execute Only After Founder Provisions Staging)

1. **Unverified signup rejection:** Register synthetic address, attempt `/api/v1/auth/session` before email confirmation → expect fail-closed rejection.
2. **Email confirmation + session bootstrap:** Confirm email via live SMTP, sign in, verify `POST /api/v1/auth/session 200` and `audit_events` row persisted.
3. **Wrong issuer / audience / expired JWT:** Confirm `401` across `/auth/session`, `/onboarding/status`, `/financial-ingestion/uploads`, `/cfo/uploads/{id}/intelligence`, and `/brief` (`SR-07`).
4. **JWKS rotation drill:** Rotate/invalidate cached `kid` and confirm seamless re-fetch + unknown `kid` rejection.
5. **Local logout vs global logout:** Confirm revoked session fails closed immediately on every business route (`401`), and `logout-all` revokes concurrent second-device sessions.
6. **Live provider revocation (`IS-03`):** Revoke user/session in Supabase Auth dashboard and confirm refresh fails + app conceals financial data (`BA-P02`).
7. **Cross-route business authorization (`SR-07`):** Re-verify `owner`, `admin`, `analyst`, `viewer`, non-member (`404`), insufficient role (`403`), pending entitlement (`403`), and archived workspace across all workspace-scoped endpoints under live Supabase JWTs.
8. **Password recovery:** Confirm reset email delivers via custom SMTP, resets password, and revokes prior sessions.

---

## 3. Explicit Dependency Gate

Live execution of this plan requires **Founder approval** for:
- Staging Supabase project (`ap-south-1`, Free org for synthetic staging only; Pro org before pilot).
- Transactional SMTP provider (`Resend` recommended) + DNS records on a SanMitra-owned domain.
