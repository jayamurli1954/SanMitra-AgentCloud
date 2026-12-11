# Authentication Options Assessment

**Status:** Proposed — Awaiting Founder Decision (`DR-01`)
**Assessment Date:** 11 December 2026
**Scope:** Evaluation of managed identity providers vs. established self-hosted authentication libraries for FastAPI + React. No provider accounts created, no credentials obtained, no custom cryptographic primitives proposed.

---

## 1. Evaluation Summary

| Criterion | Option A1: Supabase Auth (Managed) | Option A2: Clerk (Managed) | Option A3: Auth0 (Managed) | Option B: Self-Hosted Library (`pwdlib[argon2]` + PostgreSQL Sessions) | Option C: Reuse Reference Auth (`sanmitra_unified-Next` / `SSDV`) |
|---|---|---|---|---|---|
| **Free Tier** | $0/mo up to **50,000 MAUs**; 2 projects (pauses after 7 days inactivity) | $0/mo up to **50,000 MRUs**, 100 orgs | $0/mo up to **25,000 MAUs**, max 5 orgs, 1 enterprise connection | **$0/mo** (uses existing PostgreSQL) | **Rejected** (coupled to OfficeMitra/Mongo/desktop SQLite) |
| **Paid Entry Tier** | **Pro: $25/mo** (100,000 MAUs, +$0.00325/MAU overage; includes 8 GB Postgres) | **Pro: $25/mo** (50,000 MRUs) + **$100/mo B2B add-on** for custom roles/orgs | **B2C Essentials: $35/mo** (500 MAU); **B2B Essentials: $150/mo** (500 MAU) | **$0/mo** auth cost (only transactional email SMTP/API, e.g. free tier) | N/A |
| **India Data Residency** | **Yes — Mumbai (`ap-south-1`)** on AWS | **No** (US-hosted infrastructure only) | **No** on Public Cloud (requires Private Cloud) | **Yes** (100% inside our chosen PostgreSQL region) | N/A |
| **FastAPI Integration** | Standard asymmetric JWT (RS256/ECC/Ed25519) verified locally via JWKS (`PyJWT`) | Official `clerk-backend-api` SDK + JWT verification | Standard OIDC/JWKS verified locally via `PyJWT` | Native FastAPI dependency + HttpOnly cookie session lookup in PostgreSQL | N/A |
| **React Integration** | `@supabase/supabase-js` or direct REST/PKCE flow | `@clerk/clerk-react` drop-in components | `@auth0/auth0-react` SDK | Standard React forms calling FastAPI `/api/auth/*` endpoints | N/A |
| **Email Verification & Recovery** | Built-in (custom SMTP recommended for production) | Built-in | Built-in | Built by us using `secrets.token_urlsafe` + hashed DB tokens + SMTP adapter | N/A |
| **MFA Support** | Built-in TOTP & Phone MFA (`aal1`/`aal2` JWT claims) | Built-in (Hobby & Pro) | Pro MFA on Essentials; WebAuthn on Professional ($240+/mo) | Future add-on via `pyotp` (TOTP) + recovery codes | N/A |
| **Local Dev & CI Testing** | **Friction:** Local Supabase CLI requires Docker (unavailable locally); CI requires JWKS test-key stubbing or live project | **Friction:** Requires Clerk dev keys / network or test-token stubbing | **Friction:** Requires Auth0 tenant or JWKS stubbing | **Seamless:** Runs identically against local native PostgreSQL 16 & CI `postgres:16` with zero external network calls | N/A |
| **Vendor Lock-in & Portability** | Moderate (`auth.users` UUIDs; standard email/password hashes can be exported on request) | High (proprietary orgs/session model) | Moderate (OIDC standard, but B2B costs escalate steeply) | **None** (100% portable SQL + standard Argon2id PHC hashes) | N/A |
| **Solo-Founder Ops Burden** | **Low** (password hashing, recovery, brute-force, MFA offloaded) | **Low** | **Low–Moderate** | **Moderate** (we own rate-limiting, lockout, email delivery, session cleanup) | N/A |
| **New Dependencies** | Backend: `PyJWT[cryptography]`; Frontend: `@supabase/supabase-js` (optional) | Backend: `clerk-backend-api`; Frontend: `@clerk/clerk-react` | Backend: `PyJWT[cryptography]`; Frontend: `@auth0/auth0-react` | Backend: `pwdlib[argon2]`, `itsdangerous` (or `secrets` + SHA-256); Frontend: none | N/A |

---

## 2. Detailed Option Analysis

### Option A1: Supabase Auth (Managed) — **Recommended Primary**
- **Official Sources (Assessed 11 Dec 2026):**
  - Pricing: `https://supabase.com/pricing`
  - Auth & Asymmetric JWT/JWKS: `https://supabase.com/docs/guides/auth/jwts`
  - MFA (`aal1`/`aal2`): `https://supabase.com/docs/guides/auth/auth-mfa`
  - Regions (Mumbai `ap-south-1`): `https://supabase.com/docs/guides/platform/regions`
- **Strengths:** Generous 50,000 MAU free tier; predictable **$25/mo Pro** plan; native **Mumbai (`ap-south-1`)** data residency for Indian SMB customers; built-in email verification, password reset, and TOTP MFA; asymmetric JWKS verification lets FastAPI validate tokens locally with `PyJWT` without per-request network calls.
- **Limitations & Mitigations:**
  1. Free-tier projects pause after 7 days of inactivity → upgrade to Pro ($25/mo) before pilot/launch.
  2. Local Docker is unavailable for Supabase CLI → use **JWKS-signed test JWTs** in local/CI pytest suites (verifying the exact FastAPI `PyJWT` validation path) and test live signup/login against a dedicated dev Supabase project during Phase 3B.6 acceptance.
  3. Keep `users` table in our PostgreSQL schema linked via `external_auth_id` (`UUID` / `TEXT` unique) rather than foreign-keying directly to Supabase's internal `auth.users` schema, preserving portability.

### Option A2: Clerk (Managed) — **Not Recommended**
- **Official Sources (Assessed 11 Dec 2026):** `https://clerk.com/pricing`, `https://clerk.com/docs/security/data-storage`
- **Why not selected:** No India or non-US data residency (all user data stored in US infrastructure), and B2B organization/custom-role features add **$100/mo** on top of Pro ($25/mo).

### Option A3: Auth0 (Managed) — **Not Recommended**
- **Official Sources (Assessed 11 Dec 2026):** `https://auth0.com/pricing`, `https://auth0.com/docs/get-started/auth0-overview/data-residency`
- **Why not selected:** Public Cloud does not support India residency, and B2B Essentials starts at **$150/mo for 500 MAUs**, which is disproportionate for a solo-founder MVP.

### Option B: Self-Hosted Established Library (`pwdlib[argon2]` + PostgreSQL HttpOnly Sessions) — **Recommended Fallback**
- **Official Sources (Assessed 11 Dec 2026):**
  - FastAPI Security (`pwdlib[argon2]` + `PyJWT`): `https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/`
  - `pwdlib`: `https://frankie567.github.io/pwdlib/`
- **Strengths:** Zero external vendor cost ($0/mo), 100% India residency, zero vendor lock-in, and **100% offline/CI testability** against local native PostgreSQL 16 and GitHub Actions `postgres:16` without Docker or external accounts. Uses Argon2id (`pwdlib[argon2]`) for password hashing and opaque cryptographically random tokens (`secrets.token_urlsafe(32)`, stored SHA-256 hashed in `user_sessions`) in `HttpOnly; Secure; SameSite=Lax` cookies.
- **Why Fallback rather than Primary:** Requires us to implement and maintain email verification tokens, password reset flows, account lockout/rate limiting, and transactional SMTP integration ourselves, increasing Phase 3B.2 engineering and security-review surface.

### Option C: Reuse Reference Product Authentication — **Rejected**
- Per `docs/07_Reuse_Validation/07_Tenant_and_Security_Dependency_Map.md` and `08_Reuse_Adapt_Reject_Decisions.md`, `sanmitra_unified-Next` auth is coupled to OfficeMitra module gates and MongoDB, and `SSDV` is a local desktop SQLite model. Neither is suitable for standalone multi-tenant AgentCloud SaaS.

---

## 3. Recommendation

- **Primary Recommendation:** **Supabase Auth (Mumbai `ap-south-1`)** with FastAPI local JWKS verification (`PyJWT[cryptography]`) and decoupled `users.external_auth_id` mapping.
- **Fallback Recommendation:** **Self-Hosted Established Library (`pwdlib[argon2]` + PostgreSQL HttpOnly Sessions)** if the founder prefers zero external vendor dependency and full offline/CI end-to-end auth testing without a managed IdP.
- **Decision Required:** Founder approval in `09_Founder_Decision_Register.md` (`DR-01`) before Phase 3B.2 begins.
