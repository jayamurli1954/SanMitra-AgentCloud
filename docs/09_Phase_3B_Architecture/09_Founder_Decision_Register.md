# Founder Decision Register (Phase 3B)

**Status:** **Approved (Founder Ratified — 11 December 2026)**
**Authorization Reference:** Founder Authorization for Phase 3B.0 Closure and Phase 3B.1 Implementation (PR #6)
**Date:** 11 December 2026

---

| Decision ID | Topic | Options | Recommended Choice | Cost Impact |
|---|---|---|---|---|
| **DR-01** | **Authentication Architecture** | **A1:** Supabase Auth (Mumbai `ap-south-1`) behind provider-independent internal identity interface<br>**B:** Self-Hosted (`pwdlib[argon2]` + PostgreSQL sessions) | **Approved: A1 (Supabase Auth, Mumbai)** with decoupled `AuthProvider` interface.<br>*(Do not implement a parallel production auth system.)* | **3B Dev:** $0/mo (free tier / test JWKS).<br>**Launch:** $25/mo base (Supabase Pro) + total hosting/email/AI costs. |
| **DR-02** | **Local & CI PostgreSQL** | Native local PostgreSQL 16 (Windows) + GitHub Actions `postgres:16` service container (Linux CI) | **Approved:** Native PG 16 + Linux CI `postgres:16` | **$0/mo** |
| **DR-03** | **Future Staging/Prod PostgreSQL** | Defer provisioning until pilot readiness | **Approved:** Defer until pilot readiness | **$0/mo** in 3B; ~$5–$25/mo+ at launch |
| **DR-04** | **Workspace Management UI** | **A:** Owner-only MVP interface in 3B (extensible membership & RBAC schema/backend)<br>**B:** Full member invitation UI in 3B | **Approved: A (Owner-only MVP UI)** | $0 |
| **DR-05** | **Tenant Isolation Strategy** | PostgreSQL RLS (`NOBYPASSRLS`, `FORCE RLS`, `SET LOCAL`) + backend authorization | **Approved:** Defence-in-depth | $0 |
| **DR-06** | **Phase 3B.0 Architecture Approval** | Conditional upon closure of independent review observations `AC-01`–`AC-08` (and separate package approval before 3B.1/3B.2 install) | **Approved:** Corrected Phase 3B architecture package accepted | $0 |
| **DR-07** | **Soft-Delete Retention Period** | Proposed 30-day soft-delete recovery window, subject to data lifecycle & statutory retention obligations | **Approved:** 30-day recovery window (enforced before real customer data in 3F) | $0 |
| **DR-08** | **GitHub Free Governance Exception** | Continue private GitHub Free dev-only compensating controls for Phase 3B; mandatory reassessment before production | **Approved:** Continue for dev only | $0 in 3B (GitHub Pro reassessment before Phase 4) |
