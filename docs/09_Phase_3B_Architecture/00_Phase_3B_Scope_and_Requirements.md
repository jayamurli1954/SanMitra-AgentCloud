# Phase 3B Scope, Existing Asset Findings, and Requirements

**Status:** Proposed — Phase 3B.0 Architecture & Design Assessment (awaiting independent review and founder approval)
**Baseline:** `main` @ `863202e2a271d26422d5b4095d10b82a80846f18` (Phase 3A closed)
**Date:** 11 December 2026

---

## 1. Objective

Design a reusable, multi-agent commercial SaaS platform foundation for **SanMitra AgentCloud** supporting user identity, authentication, single-company workspaces, role-based access control (RBAC), an extensible agent catalogue, and database-backed subscription entitlements. Only the **CFO Agent** is enabled in initial scope, with **INR** as the initial base currency and **one company per workspace**.

This document authorizes **architecture and design documentation only**. No application code, database migrations, dependency installations, or external service provisioning are authorized in Phase 3B.0.

---

## 2. Review of Existing Project Assets

### 2.1 Preserved Invariants and Baselines

| Source | Preserved Requirement / Finding | Impact on Phase 3B |
|---|---|---|
| `AGENTS.md` & `GOALS.md` | AgentCloud is independent from `D:\sanmitra_unified-Next` and `D:\SSDV` (strictly read-only). Deterministic finance, no AI-invented figures, no ledger posting/money movement. | Phase 3B builds standalone identity, tenancy, and entitlement tables without coupling to reference product stores or billing. |
| `docs/08_Implementation/03_Architecture_Decisions.md` | `ADR-001` (modular monolith), `ADR-002` (FastAPI `create_app()`), `ADR-003` (React 19.3.1 + TS 7.0.2 + Vite 8.4.2), `ADR-004` (SQLAlchemy 2.1.10 + Alembic 1.20.1 + Psycopg 3.3.10), `ADR-005` (Vite `/api` proxy), `ADR-007` (`SafeErrorMiddleware` sanitizing exceptions/logs). | Retained as the Phase 3B implementation stack. No framework changes are needed or proposed. |
| `backend/app/db/session.py` & `backend/migrations/env.py` | Shared `validate_database_url()` normalizes whitespace, rejects blank URLs, and blocks SQLite outside `development`/`test` (treating unset `AGENTCLOUD_ENV` as `production`). | Preserved for all Phase 3B PostgreSQL connections and Alembic migrations. |
| `docs/07_Reuse_Validation/07_Tenant_and_Security_Dependency_Map.md` & `08_Reuse_Adapt_Reject_Decisions.md` | Phase 2 rejected reusing OfficeMitra's Mongo runtime/router/store (`agents_router.py`, `store.py`) and existing product billing (`app/core/billing/pricing.py`). Noted that unified snapshots were keyed by `tenant_id` without a separate `company_id`/`workspace_id`. | Phase 3B explicitly separates `users`, `workspaces` (one company per workspace), `workspace_memberships`, `agent_catalogue`, and `agent_entitlements`. |
| `docs/08_Implementation/06_Phase_2_Correction_Register.md` | Mandatory gates `C-01` (unknown due dates), `C-02` (control-total reconciliation), `C-03` (credit notes/advances/overpayments), `C-04` (hardened `.xlsx` ingestion), `C-05` (mojibake amendment), `C-06` (PoC is not production readiness). | **Preserved without modification.** Not implemented in Phase 3B; `C-01`–`C-04` remain gated to Phases 3C/3D. |
| `docs/00_Project_Foundation/01_Engineering_Governance.md` | Temporary development-only GitHub Free governance exception (no platform-enforced `required_reviewers` or `main` branch protection on private GitHub Free). | Preserved for Phase 3B development; mandatory reassessment before production deployment or customer data onboarding. |

### 2.2 Existing ADRs Requiring Revision in Phase 3B

Do **not** silently supersede approved Phase 3A ADRs. The following existing ADRs must be formally updated upon founder approval of Phase 3B.0:

1. **`ADR-008` (Identity and tenant model):** Currently *"No implementation in 3A; Open for 3B."* Must be updated with the approved authentication provider, session model, workspace/membership schema, RBAC, and PostgreSQL RLS strategy.
2. **`ADR-009` (Database/hosting):** Currently *"No production database or hosting selected."* Must be updated for Phase 3B development/CI PostgreSQL (local native PostgreSQL 16 + GitHub Actions `postgres:16` service container), while production hosting remains open until pre-production approval.
3. **`ADR-007` (Error/log policy — production access-log carry-forward):** Phase 3A verified `SafeErrorMiddleware` with `access_log=False`. Phase 3B must define a production-safe access-log policy (sanitized structured request logging with no query strings, tokens, emails, or financial IDs in URLs/logs).
4. **`ADR-012` (CI boundary):** Currently `ci.yml` is syntax-only and `foundation-dependency-checks.yml` is manual `workflow_dispatch`. Phase 3B will require a PostgreSQL-backed integration test job in CI once new dependencies/migrations are approved.

### 2.3 Identified Conflicts / Gaps Resolved by This Design

- **Local Docker/WSL2 absence:** Docker Desktop and WSL2 are not installed and not authorized. Local verification confirmed **native PostgreSQL 16 (`postgresql-x64-16`) is already installed and running** on the development machine (`C:\Program Files\PostgreSQL\16\bin\psql.exe` present), and GitHub Actions `ubuntu-latest` natively supports `postgres:16` service containers.
- **No-install dependency policy:** Phase 3B authentication (e.g., `PyJWT` or `pwdlib[argon2]`) will require adding reviewed packages to `backend/requirements.txt` and regenerating hashed locks (`requirements.lock` / `requirements-dev.lock`) only after explicit founder package approval.

---

## 3. Phase 3B In-Scope vs. Out-of-Scope

| In Scope (Proposed for 3B.1–3B.6) | Out of Scope (Deferred to 3C–3F / Phase 4) |
|---|---|
| User registration, email verification, login, logout, password recovery | `.xlsx` workbook upload, parsing, or quarantine (3C) |
| Secure session management & CSRF/CORS/rate-limit controls | Deterministic financial calculations & Business Brief (3D) |
| Single-company workspace creation (`INR` default, FY config) | Customer financial dashboards & report downloads (3E) |
| Workspace memberships & backend-enforced RBAC (`Owner`, `Admin`, `Analyst`, `Viewer`) | Payment gateway / Razorpay / Stripe checkout & invoicing (Phase 4 / separate billing gate) |
| PostgreSQL schema, Alembic migrations, tenant isolation & RLS evaluation | External accounting connectors (Tally, MitraBooks) & external AI/LLM calls |
| Reusable `agent_catalogue` & `agent_entitlements` enforcement (CFO Agent only enabled) | Member invitation email UI (can be deferred within 3B if owner-only MVP is chosen) |
| Protected CFO Agent landing page & security audit trail (`audit_events`) | Production deployment & real customer data onboarding |
