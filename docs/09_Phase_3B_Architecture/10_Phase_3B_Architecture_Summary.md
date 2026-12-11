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
   - **Primary (Proposed):** **Supabase Auth** in **Mumbai (`ap-south-1`)** behind a provider-independent `AuthProvider` interface (`auth_provider` + `provider_subject` → internal `users.id`), using local FastAPI JWKS verification (`PyJWT`). No parallel production auth system will be built.
   - **Fallback (Documented Only):** **Self-Hosted (`pwdlib[argon2]` + PostgreSQL HttpOnly sessions)**.
   - **Rejected:** Clerk (US-only residency, +$100/mo B2B add-on), Auth0 ($150/mo B2B Essentials, no India Public Cloud), and reference product auth.
2. **PostgreSQL Development & CI (`DR-02`):**
   - Use the **already-installed native local PostgreSQL 16** (`postgresql-x64-16`) for local dev/tests and a **GitHub Actions `postgres:16` service container** for Linux CI — **$0/month**, zero Docker/WSL2 required locally.
3. **Database & Tenant Isolation (`DR-05`):**
   - Six core tables (`users`, `workspaces`, `workspace_memberships`, `agent_catalogue`, `agent_entitlements`, `audit_events`) with `UUID` PKs, UTC `TIMESTAMPTZ`, international-ready workspace config (`INR`/`IN`/`Asia/Kolkata`/`en-IN` defaults, not hardcoded), transactional workspace+Owner creation, `agentcloud_app` (`NOBYPASSRLS`, non-owner) + `FORCE ROW LEVEL SECURITY` + `SET LOCAL app.current_workspace_id`, and privilege-restricted append-only `audit_events`.
4. **Entitlements & RBAC (`DR-04`):**
   - Default-deny 6-step backend pipeline (never trusting JWT claims alone for membership/entitlements); 4 workspace roles (`Owner`, `Admin`, `Analyst`, `Viewer`) plus strictly separate Platform Admin entitlement provisioning (`trial`/`active`/`expired`/`suspended`/`revoked` + `limits_json`).
5. **Estimated Infrastructure & Total Operating Cost (`AC-07`):**
   - **Phase 3B Development & CI:** **$0/month**.
   - **Future Commercial Launch (requires separate approval):** **$25/month** is only the **base Supabase Pro** estimate (Auth + 8 GB DB in Mumbai); total commercial operating cost will also include backend hosting, frontend hosting, transactional email, AI model APIs (3D+), monitoring/backups, and GitHub Pro reassessment.

---

## 3. Risks, Limitations, and Unresolved Items

- **Supabase Free Tier Auto-Pause:** Free projects pause after 7 days of inactivity; upgrade to Pro ($25/mo) before pilot.
- **CI Auth Testing with Managed IdP:** Local/CI pytest will validate `PyJWT` against test-signed JWKS keys; live Supabase signup/login requires a dedicated dev project check in 3B.6.
- **ADR Revisions Required:** `ADR-007` (production access-log policy), `ADR-008` (identity/tenancy), `ADR-009` (PG dev/CI), and `ADR-012` (CI PG job) must be formally updated once `DR-01`–`DR-08` are approved.
- **GitHub Free Governance:** Platform-enforced `required_reviewers` and `main` branch protection remain unavailable on private GitHub Free until upgraded before production.
