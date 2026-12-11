# Independent Architecture Review and Correction Register (Phase 3B.0)

**Status:** **Final Review Accepted — Phase 3B.0 Closed (11 December 2026)**
**Branch:** `phase3b/architecture-design` (PR #6)
**Reviewed Commit:** `aaf6fef169b6d3525c90f6c9c459de7878340e17`
**Date:** 11 December 2026

---

## 1. Review Disposition Summary

| Observation | Initial Assessment | Severity | Affected Documents | Current Disposition |
|---|---|---|---|---|
| **AC-01** — Auth provider independence | Partially addressed (had `external_auth_id` only; needed explicit interface & `(auth_provider, provider_subject)` mapping) | High | `01`, `02`, `10` | **Accepted** |
| **AC-02** — PostgreSQL RLS & tenant isolation | Partially addressed (needed `FORCE RLS`, non-owner role, default-deny `NULLIF`, circular RLS bootstrap explanation, & restricted-role test rule) | Critical | `02`, `03`, `07`, `10` | **Accepted with implementation safeguards (`IS-01`, `IS-02`, `IS-04`)** |
| **AC-03** — Auth & session security | Partially addressed (needed explicit JWKS rotation, `alg` allowlist, token storage, refresh, disabled-user DB check, CORS/CSRF, & no claim-only authZ) | Critical | `01`, `03`, `05`, `07` | **Accepted with implementation safeguards (`IS-03`, `IS-04`)** |
| **AC-04** — Agent entitlement architecture | Partially addressed (needed `trial` state & `limits_json` future extensibility) | Medium | `02`, `04`, `10` | **Accepted** |
| **AC-05** — International market readiness | Partially addressed (had `country_code`/`base_currency` only; needed `timezone`, `locale`, & explicit non-hardcoded `INR` default) | Medium | `02`, `03`, `05`, `10` | **Accepted** |
| **AC-06** — Audit trail & data lifecycle | Partially addressed (needed explicit non-cryptographic tamper caveat & suspension vs recovery vs purge vs backup/statutory distinction) | High | `02`, `07`, `10` | **Accepted with pre-production conditions** |
| **AC-07** — Infrastructure cost & vendor risk | Partially addressed (needed official Supabase log/control-plane residency nuances, free-tier backup/pause limits, & total commercial cost breakdown) | Medium | `01`, `09`, `10` | **Accepted for development (`IS-05`)** |
| **AC-08** — Security acceptance testing | Partially addressed (needed explicit 12-scenario negative matrix & restricted `agentcloud_app` role in Linux CI `postgres:16`) | Critical | `07` | **Accepted as a test plan** |

---

## 2. Detailed Observation Register

### AC-01 — Authentication Provider Independence
- **Finding & Severity:** High. Initial draft used a single `external_auth_id` column and lacked an explicit provider boundary interface.
- **Resolution:** Defined `AuthProvider` interface (`verify_token(token) -> VerifiedIdentity`) and replaced `external_auth_id` with unique `(auth_provider, provider_subject)` mapping to internal `users.id` (UUID). Explicitly prohibited building a parallel production auth system.
- **Supporting Evidence:** `01_Authentication_Options_Assessment.md` (§2–3), `02_PostgreSQL_Data_Architecture.md` (§2–3).
- **Acceptance Criteria:** Phase 3B.2 implements `AuthProvider` behind a FastAPI dependency; zero business/workspace/entitlement tables reference Supabase `auth.users`.
- **Remaining Risks:** Live Supabase token verification remains untested until Phase 3B.2/3B.6.

### AC-02 — PostgreSQL RLS and Tenant Isolation
- **Finding & Severity:** Critical. Initial draft lacked `FORCE ROW LEVEL SECURITY`, non-owner assurance on `agentcloud_app`, default-deny `NULLIF` handling, and circular RLS explanation for bootstrap/membership lookup.
- **Resolution:** Specified `agentcloud_migrator` (table owner) vs `agentcloud_app` (`NOSUPERUSER`, `NOBYPASSRLS`, non-owner), `ENABLE` + `FORCE ROW LEVEL SECURITY`, `NULLIF(current_setting('app.current_workspace_id', true), '')::uuid` default-deny, `SET LOCAL` pool safety, composite `(workspace_id, id)` child FKs, and narrow `SECURITY DEFINER` / `app.current_user_id` bootstrap for `GET /workspaces` and `POST /workspaces`.
- **Supporting Evidence:** `02_PostgreSQL_Data_Architecture.md` (§3–4), `03_Tenant_Isolation_and_RBAC.md` (§1).
- **Acceptance Criteria:** All RLS tests in 3B.1/3B.3/3B.6 execute as `agentcloud_app` against real PostgreSQL 16 (never superuser).
- **Remaining Risks:** RLS policies are design-only until Phase 3B.1 migrations are written and tested.

### AC-03 — Authentication and Session Security
- **Finding & Severity:** Critical. Initial draft needed explicit JWKS rotation, algorithm allowlisting, token storage, refresh/revocation, disabled-user handling, CORS/CSRF, and an explicit ban on claim-only authorization.
- **Resolution:** Added mandatory JWT validation rules (`PyJWT`, asymmetric `["RS256", "ES256", "EdDSA"]` allowlist, `iss`/`aud`/`exp`/`nbf` + `kid` JWKS refresh), memory/cookie storage guidance, logout revocation, per-request `users.status == 'active'` DB check, strict CORS allowlist, and explicit rule against claim-only workspace/entitlement checks.
- **Supporting Evidence:** `05_API_and_Frontend_Contracts.md` (§1.1), `03_Tenant_Isolation_and_RBAC.md` (§1), `07_Testing_and_Acceptance_Plan.md` (§2).
- **Acceptance Criteria:** Negative JWT and disabled-user tests pass in 3B.2/3B.6.
- **Remaining Risks:** Refresh-token / BFF cookie vs. in-memory SPA token ergonomics to be finalized in 3B.2 implementation.

### AC-04 — Agent Entitlement Architecture
- **Finding & Severity:** Medium. Needed explicit `trial` state and future usage-limit extensibility without schema redesign.
- **Resolution:** Added `trial` to `agent_entitlements.status` (`trial|active|expired|suspended|revoked`) and `limits_json` (`JSONB`) for future quotas; reaffirmed independence from auth and payment gateways.
- **Supporting Evidence:** `02_PostgreSQL_Data_Architecture.md` (§2), `04_Agent_Catalogue_and_Entitlements.md` (§3).
- **Acceptance Criteria:** Entitlement tests cover `trial`, `active`, `expired`, `suspended`, and `revoked` states in 3B.4.
- **Remaining Risks:** None in 3B; billing webhooks remain deferred to Phase 4.

### AC-05 — International Market Readiness
- **Finding & Severity:** Medium. `workspaces` lacked `timezone` and `locale` fields and needed explicit statement that `INR` is default, not hardcoded.
- **Resolution:** Added `timezone` (`Asia/Kolkata` default) and `locale` (`en-IN` default) alongside ISO `country_code` (`IN`), ISO 4217 `base_currency` (`INR`), and `fy_start_month` (`4`).
- **Supporting Evidence:** `02_PostgreSQL_Data_Architecture.md` (§2–3), `03_Tenant_Isolation_and_RBAC.md` (§3), `05_API_and_Frontend_Contracts.md` (§1.2).
- **Acceptance Criteria:** `workspaces` migration includes all 5 regional/FY columns without hardcoded `INR` constraints.
- **Remaining Risks:** Initial UI remains India-focused for MVP.

### AC-06 — Audit Trail and Data Lifecycle
- **Finding & Severity:** High. Needed to avoid implying ordinary append-only DB storage is cryptographically tamper-proof, and to separate suspension, recovery, permanent deletion, backup retention, and statutory obligations.
- **Resolution:** Clarified `audit_events` is append-only via `REVOKE UPDATE, DELETE` for `agentcloud_app` (not tamper-proof against DBA/superuser), and separated `suspended`, `pending_deletion` (30-day recovery), permanent purge, rolling backup retention, and statutory retention gates for 3C+.
- **Supporting Evidence:** `02_PostgreSQL_Data_Architecture.md` (§4–5), `07_Testing_and_Acceptance_Plan.md` (§2).
- **Acceptance Criteria:** Negative DB test confirms `agentcloud_app` cannot `UPDATE` or `DELETE` `audit_events`; soft-deleted user/workspace is immediately denied access.
- **Remaining Risks:** Hard-delete job & statutory retention rules are deferred to Phase 3F before real customer data.

### AC-07 — Infrastructure Cost and Vendor Risk
- **Finding & Severity:** Medium. Needed official verification of Supabase free-tier limits, Mumbai residency boundaries (logs/control plane/CDN), and distinction between $25/mo base infra and total commercial operating cost.
- **Resolution:** Verified against official `supabase.com` docs (11 Dec 2026): free tier has 2 active projects, 500 MB DB, no backups, 7-day inactivity pause; Mumbai `ap-south-1` covers Auth/Postgres/origin storage/backups while control plane & operational logs are centralized; added full commercial cost table distinguishing $0/mo Phase 3B dev cost from launch costs.
- **Supporting Evidence:** `01_Authentication_Options_Assessment.md` (§2–3), `09_Founder_Decision_Register.md` (`DR-01`–`DR-08`), `10_Phase_3B_Architecture_Summary.md` (§2).
- **Acceptance Criteria:** Zero cloud resources provisioned or paid in Phase 3B.
- **Remaining Risks:** Supabase operational log centralization must be reviewed in Phase 3F privacy assessment.

### AC-08 — Security Acceptance Testing
- **Finding & Severity:** Critical. Acceptance plan needed all 12 explicit negative and PostgreSQL scenarios plus mandatory `agentcloud_app` execution in Linux CI.
- **Resolution:** Updated `07_Testing_and_Acceptance_Plan.md` with all 12 scenarios (cross-tenant denial, missing context, forged/expired/wrong-iss/wrong-aud JWTs, removed membership, disabled entitlement, direct API bypass, audit `UPDATE`/`DELETE` denial, connection-pool leak test, suspended workspace, Alembic `upgrade`/`downgrade`, concurrent workspace creation) executed as `agentcloud_app` on real PostgreSQL 16 in Linux CI.
- **Supporting Evidence:** `07_Testing_and_Acceptance_Plan.md` (§1–2).
- **Acceptance Criteria:** All 12 scenarios implemented and passing in Linux CI before Phase 3B.6 closure.
- **Remaining Risks:** CI `postgres:16` workflow job is designed only and awaits 3B.1 authorization.

---

## 3. Mandatory Implementation Safeguards (`IS-01`–`IS-05`)

| Reference | Safeguard | Target Phase |
|---|---|---|
| **IS-01** | Harden `SECURITY DEFINER` functions using a fixed safe `search_path` (`pg_catalog, public`), schema-qualified references, revoked `PUBLIC` execute, restricted execution grants, and a dedicated least-privilege function owner. | **3B.1** |
| **IS-02** | Prevent the runtime database role (`agentcloud_app`) from performing `TRUNCATE`, DDL, role escalation, or unauthorized audit modifications (`UPDATE`/`DELETE`/`TRUNCATE` on `audit_events`). | **3B.1** |
| **IS-03** | Recognize that locally verified JWTs may remain valid after logout until expiry. Define token lifetime and revocation behavior explicitly in Phase 3B.2. | **3B.2** |
| **IS-04** | Ensure workspace bootstrap and tenant context cannot be established using unverified client-supplied identities or workspace IDs. | **3B.1 / 3B.2 / 3B.3** |
| **IS-05** | Treat regional data residency, backup locations, operational logs, and vendor contractual commitments as mandatory pre-production verification requirements. | **3F / Pre-Prod** |

## 4. Preserved Baselines

- Phase 3A closure documentation (`docs/08_Implementation/04_Phase_3A_Implementation_Report.md`, `PLANS.md`, `README.md`) is unchanged.
- Phase 2 mandatory correction gates `C-01`–`C-06` (`docs/08_Implementation/06_Phase_2_Correction_Register.md`) are unchanged.
- Engineering governance (`docs/00_Project_Foundation/01_Engineering_Governance.md`) and read-only reference repository boundaries (`D:\sanmitra_unified-Next`, `D:\SSDV`) are preserved.
