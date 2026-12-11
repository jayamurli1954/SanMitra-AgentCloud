# Supabase Feasibility and Cost Assessment

**Status:** Verified Research (Phase 3B.2A — No Supabase project provisioned)
**Access Date:** 11 December 2026
**Authoritative Source:** Official Supabase Documentation (`https://supabase.com/docs`, `https://supabase.com/pricing`)

---

## 1. Verified Facts vs. Assumptions & Unresolved Questions

| Category | Verified Fact (Official Docs, 11 Dec 2026) | Status / Caveat |
|---|---|---|
| **Free Tier MAU** | **50,000 MAU** included; 2 active projects/org; 500 MB DB; 1 GB storage; 5 GB egress. | **Verified.** Commercial use is **permitted** under Supabase Terms of Service, but projects pause after **1 week of inactivity** with **no automated backups** — making Free unsuitable operationally for live commercial production. |
| **Pro Tier Base & MAU** | **$25/month** base (includes $10 compute credit); **100,000 MAU** included; **$0.00325/MAU** above 100,000; no inactivity pause; 7-day daily backups. | **Verified.** Recommended operationally (not contractually required) for commercial production to eliminate inactivity pause and enable daily backups. |
| **Mumbai Region (`ap-south-1`)** | AWS South Asia (Mumbai) `ap-south-1` is selectable per project. Primary DB, Auth service data, and automated backups reside in-region. | **Verified.** However, **platform-level account/billing metadata, CDN cache, and central platform telemetry/logs** may operate globally or outside `ap-south-1` unless log drains are configured (`IS-05` open gate for DPA/subprocessor sign-off before production). |
| **Default SMTP** | Strictly capped at **2 emails/hour** per project and **only delivers to organization Team members** (external emails fail with `Email address not authorized`). | **Verified.** Usable for internal developer testing only; **Custom SMTP** (e.g., AWS SES `ap-south-1`, Resend, Postmark) is mandatory for pilot/external users. |
| **Custom SMTP & Cooldowns** | Starts at a protective **30 emails/hour** default (customizable in Dashboard/Management API) with a **60-second per-user cooldown** on OTP/reset/confirmation emails. | **Verified.** |
| **JWT Asymmetric Signing & JWKS** | Supports asymmetric signing keys (**ES256 / RS256**) with public JWKS at `https://<project-ref>.supabase.co/auth/v1/.well-known/jwks.json` and zero-downtime key rotation (`Active` → `Standby` → `Revoked`). | **Verified.** Enables local cryptographic verification without per-request calls to Supabase Auth. |
| **Session Revocation (`IS-03`)** | `supabase.auth.signOut()` revokes the **refresh token**, but **already-issued access-token JWTs remain valid until `exp`** under stateless verification. | **Verified.** Requires SanMitra's own PostgreSQL `auth_sessions` registry to enforce immediate revocation (`IS-03`). |
| **MFA & Enterprise SSO** | TOTP & Phone/SMS MFA supported (SMS default 30/hr, customizable); Enterprise SAML 2.0 / OIDC SSO supported (higher tiers / add-on pricing). | **Verified.** Deferred in 3B.2; architecture-ready via `AuthProvider` and `provider_subject`. |
| **Self-Hosted Fallback** | Open-source GoTrue + PostgreSQL + Studio via Docker; removes cloud 2-email/hr limit (uses env-configured SMTP). | **Verified.** Requires self-managed ops, backups, patching, and WAF/rate-limiting. |

**Unresolved Questions (Before Production / Phase 4):**
1. Formal legal review of Supabase DPA and subprocessor list for Indian DPDP Act / enterprise customer contracts (`IS-05`).
2. Selection of Custom SMTP provider in `ap-south-1` (e.g., AWS SES Mumbai) and SPF/DKIM/DMARC domain setup before Phase 3F/4.

---

## 2. User Identity Portability & Self-Hosted Fallback

- **Identity Portability:** Every user's canonical SanMitra UUID (`users.id`) is generated and owned by SanMitra PostgreSQL, mapped via `(auth_provider, provider_subject)` (`uq_users_provider_subject`). Switching from Supabase Cloud to self-hosted GoTrue or another OIDC provider requires only updating `AuthProvider` config/mapping without changing workspace, RBAC, entitlement, or financial foreign keys.
- **Password Hash Export:** Managed Supabase Auth hashes cannot be exported via standard client APIs; migration to another provider would either use self-hosted GoTrue on an exported `auth.users` dump (if self-hosting) or lazy password-reset / seamless OIDC migration.

---

## 3. Cost Projections (100 to 50,000 MAU)

*Target for Phase 3B.2 development: **₹0 / $0** (local unit/integration tests with ephemeral test RSA/EC keys & mock JWKS; optional free-tier dev project only when separately authorized).*

| Monthly Active Users | Development / Sandbox (Free Tier) | Commercial Pilot / Production (Pro Tier) | Notes |
|---|---|---|---|
| **100 MAU** | **$0/mo** (within 50k MAU; 1-wk pause applies) | **$25/mo** base (within 100k MAU) + Custom SMTP (~$0–$1/mo) | Pro required for no-pause & 7-day backups |
| **1,000 MAU** | **$0/mo** (within 50k MAU; 1-wk pause applies) | **$25/mo** base + Custom SMTP (~$0–$5/mo) | $0 MAU overage |
| **10,000 MAU** | **$0/mo** (within 50k MAU; 1-wk pause applies) | **$25/mo** base + Custom SMTP (~$1–$10/mo) | $0 MAU overage |
| **50,000 MAU** | **$0/mo** (at 50k MAU cap; 1-wk pause applies) | **$25/mo** base + Custom SMTP (~$5–$20/mo) | $0 MAU overage; compute add-ons if high concurrency |

*Above 100,000 MAU on Pro: `$0.00325` per additional MAU. Figures are based on official Supabase pricing as of 11 December 2026 and are estimates, not binding quotes.*
