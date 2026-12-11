# Phase 3B Implementation Roadmap (Subdivisions)

**Status:** Proposed — Awaiting Founder Approval
**Date:** 11 December 2026

---

## 1. Sequence Evaluation

The proposed sequence (`3B.0 → 3B.1 → 3B.2 → 3B.3 → 3B.4 → 3B.5 → 3B.6`) is technically sound and matches dependency order:
- **3B.1 (PostgreSQL schema & CI)** must precede **3B.2 (Authentication)** so `users` (and optional `user_sessions`) exist in PostgreSQL before auth integration tests run.
- **3B.3 (Workspaces & RLS)** depends on `users` from 3B.2 and database/RLS setup from 3B.1.
- **3B.4 (Catalogue & Entitlements)** depends on `workspaces` and RBAC from 3B.3.
- **3B.5 (Frontend)** consumes the stabilized `/api/v1/*` contracts from 3B.2–3B.4.
- **3B.6 (Acceptance)** executes full-stack PostgreSQL, security, browser, and Linux CI verification.

*(Optional optimization: `3B.3` and `3B.4` can be reviewed together if small, but keeping separate checkpoints reduces PR review size.)*

---

## 2. Subdivision Scope, Prerequisites, and Exit Gates

| Subphase | Prerequisites | Deliverables & Scope | Exit Gate |
|---|---|---|---|
| **3B.0** | Phase 3A closed (`863202e2`) | Architecture & design docs (`docs/09_Phase_3B_Architecture/`), threat model, provider/DB assessment | Draft PR reviewed by ChatGPT; Founder approves `DR-01`–`DR-08` & package list |
| **3B.1** | `DR-01`–`DR-03` approved; local DB created; `postgres:16` CI job approved | SQLAlchemy models, Alembic migrations (`0001`–`0004`), `agentcloud_app`/`agentcloud_migrator` roles, RLS policies, CI `postgres:16` service | Migrations `upgrade`/`downgrade` pass on local PG 16 and Linux CI `postgres:16` |
| **3B.2** | 3B.1 merged; auth package pins approved | Auth dependency (`PyJWT` or `pwdlib[argon2]`), `/api/v1/me` & auth flows, uniform error/enumeration protection, sanitized access logging | Auth & session negative tests pass against PG 16 |
| **3B.3** | 3B.2 merged | Workspace CRUD, transactional Owner creation, RBAC guards, `SET LOCAL` RLS middleware, `audit_events` writes | Cross-tenant & role-escalation negative tests pass against PG 16 |
| **3B.4** | 3B.3 merged | `agent_catalogue` (`cfo_agent` seeded), `agent_entitlements` enforcement, admin/CLI provisioning helper, protected `/agents/cfo` API | Entitlement bypass, expiry, suspension, revocation tests pass |
| **3B.5** | 3B.4 merged; frontend package pins approved | React routes: login/register, workspace onboarding, agent catalogue, protected CFO Agent landing, access-denied/expired UX | `tsc -b && vite build` + live browser E2E flow pass |
| **3B.6** | 3B.5 merged | Full integration/security suite, `pip-audit`/`npm audit`, Phase 2 (21/21) & Phase 3A (11/11) regressions, Phase 3B Acceptance Report | Linux CI green, independent ChatGPT review, Founder Phase 3B acceptance |
