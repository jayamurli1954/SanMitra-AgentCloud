# Phase 3B Architecture Summary

**Status:** Proposed — Phase 3B.0 Complete; Awaiting Independent Review & Founder Approval
**Baseline:** `main` @ `863202e2a271d26422d5b4095d10b82a80846f18`
**Date:** 11 December 2026

---

## 1. Executive Summary

Phase 3B transforms SanMitra AgentCloud from a liveness foundation (Phase 3A) into a **multi-agent, tenant-isolated commercial SaaS platform** with user identity, single-company workspaces (`INR` default), backend-enforced RBAC, an extensible `agent_catalogue`, and database-backed `agent_entitlements` (enabling **CFO Agent** only).

All Phase 3A architectural foundations (`ADR-001`–`ADR-012`), Phase 2 mandatory correction gates (`C-01`–`C-06`), and the GitHub Free development-only governance exception remain preserved.

---

## 2. Key Architectural Recommendations

1. **Authentication (`DR-01`):**
   - **Primary:** **Supabase Auth** in **Mumbai (`ap-south-1`)** — 50,000 MAU free tier ($25/mo Pro at launch), built-in verification/recovery/TOTP MFA, local FastAPI JWKS verification via `PyJWT`, decoupled via `users.external_auth_id`.
   - **Fallback:** **Self-Hosted (`pwdlib[argon2]` + PostgreSQL HttpOnly sessions)** — $0/mo, zero vendor lock-in, full offline/CI parity.
   - **Rejected:** Clerk (US-only residency, +$100/mo B2B add-on), Auth0 ($150/mo B2B Essentials, no India Public Cloud), and reference product auth.
2. **PostgreSQL Development & CI (`DR-02`):**
   - Use the **already-installed native local PostgreSQL 16** (`postgresql-x64-16`) for local dev/tests and a **GitHub Actions `postgres:16` service container** for Linux CI — **$0/month**, zero Docker/WSL2 required locally.
3. **Database & Tenant Isolation (`DR-05`):**
   - Six core tables (`users`, `workspaces`, `workspace_memberships`, `agent_catalogue`, `agent_entitlements`, `audit_events`) with `UUID` PKs, UTC `TIMESTAMPTZ`, transactional workspace+Owner creation, `agentcloud_app` (`NOBYPASSRLS`) + `SET LOCAL app.current_workspace_id` RLS, and append-only `audit_events`.
4. **Entitlements & RBAC (`DR-04`):**
   - Default-deny 6-step backend pipeline; 4 workspace roles (`Owner`, `Admin`, `Analyst`, `Viewer`) plus strictly separate Platform Admin entitlement provisioning. Customers can never self-grant paid entitlements.
5. **Estimated Phase 3B Operating Cost:**
   - **Phase 3B Development & CI:** **$0/month** (native local PG 16 + GitHub Actions `postgres:16` + Supabase/auth free tier).
   - **Pilot / Launch Estimate (Future, requires approval):** **$25/month** (Supabase Pro in Mumbai `ap-south-1`, covering Auth + 8 GB Postgres) or **$0–$20/month** (Neon Launch + self-hosted auth).

---

## 3. Risks, Limitations, and Unresolved Items

- **Supabase Free Tier Auto-Pause:** Free projects pause after 7 days of inactivity; upgrade to Pro ($25/mo) before pilot.
- **CI Auth Testing with Managed IdP:** Local/CI pytest will validate `PyJWT` against test-signed JWKS keys; live Supabase signup/login requires a dedicated dev project check in 3B.6.
- **ADR Revisions Required:** `ADR-007` (production access-log policy), `ADR-008` (identity/tenancy), `ADR-009` (PG dev/CI), and `ADR-012` (CI PG job) must be formally updated once `DR-01`–`DR-08` are approved.
- **GitHub Free Governance:** Platform-enforced `required_reviewers` and `main` branch protection remain unavailable on private GitHub Free until upgraded before production.
