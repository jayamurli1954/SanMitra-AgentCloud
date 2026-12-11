# Founder Decision Register (Phase 3B)

**Status:** Open — Explicit Founder Approval Required Before Phase 3B.1
**Date:** 11 December 2026

---

| Decision ID | Topic | Options | Recommended Choice | Cost Impact |
|---|---|---|---|---|
| **DR-01** | **Authentication Architecture** | **A1:** Supabase Auth (Mumbai `ap-south-1`)<br>**B:** Self-Hosted (`pwdlib[argon2]` + PostgreSQL HttpOnly sessions) | **Primary: A1 (Supabase Auth)** for low solo-founder ops burden & Mumbai residency.<br>**Fallback: B (Self-Hosted)** for $0/mo & zero vendor lock-in. | **A1:** $0/mo dev (50k MAU), $25/mo Pro at launch.<br>**B:** $0/mo. |
| **DR-02** | **Local & CI PostgreSQL** | Use existing native local PostgreSQL 16 + GitHub Actions `postgres:16` service container (no Docker/WSL2 locally) | **Approve** native local PostgreSQL 16 + GitHub Actions `postgres:16` | **$0/mo** |
| **DR-03** | **Future Staging/Prod PostgreSQL** | **A:** Supabase Pro Postgres (bundles Auth + 8 GB DB in Mumbai)<br>**B:** Neon Launch (serverless usage-based) | **Defer provisioning** until pre-staging; select **A** if `DR-01 = A1`, else **B**. | **$0/mo** in 3B; ~$5–$25/mo at launch |
| **DR-04** | **Phase 3B Member Invite UI** | **A:** Owner-only MVP in 3B (full RBAC schema/backend, defer invite emails/UI)<br>**B:** Full member invitation UI in 3B | **A (Owner-only UI MVP)** to ship CFO Agent faster while keeping full backend RBAC | $0 |
| **DR-05** | **PostgreSQL RLS Strategy** | **A:** App-layer `WHERE workspace_id` + PostgreSQL RLS (`NOBYPASSRLS` + `SET LOCAL`)<br>**B:** App-layer filtering only | **A (Defence-in-depth with RLS)** | $0 |
| **DR-06** | **Phase 3B Package Additions** | Exact new packages depend on `DR-01` (`PyJWT[cryptography]` + optional `@supabase/supabase-js` vs. `pwdlib[argon2]`, plus `pytest-asyncio`/test helpers if needed) | **Approve exact package list** in a dedicated 3B.1/3B.2 Dependency Approval Request before `pip`/`npm` install | $0 |
| **DR-07** | **Data Retention & Deletion Policy** | Define grace period between soft-delete (`pending_deletion`) and hard-delete/anonymization (e.g., 30 days) | **Approve 30-day soft-delete grace period** (enforced in Phase 3F before real customer data) | $0 |
| **DR-08** | **GitHub Governance Exception** | Continue private GitHub Free compensating controls for Phase 3B dev; reassess GitHub Pro ($4/user/mo) before production | **Continue dev-only exception** for Phase 3B; mandatory reassessment before Phase 4 | $0 in 3B |
