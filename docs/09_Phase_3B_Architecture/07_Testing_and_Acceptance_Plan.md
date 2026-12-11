# Phase 3B Testing and Acceptance Plan

**Status:** Proposed — Awaiting Founder Approval
**Date:** 11 December 2026

---

## 1. Test Environments

1. **Local Development (Windows):** Existing native PostgreSQL 16 service (`postgresql-x64-16`) with an isolated `agentcloud_test` database and `agentcloud_app` / `agentcloud_migrator` roles.
2. **Linux CI (GitHub Actions `ubuntu-latest`):** Dedicated `postgres:16` service container running Alembic migrations (`upgrade head` → `downgrade base` → `upgrade head`) and the full backend pytest integration + security suite.

---

## 2. Mandatory Phase 3B Acceptance Criteria

All items below must pass against **real PostgreSQL 16** (not SQLite) before Phase 3B is accepted:

| Category | Acceptance Requirement |
|---|---|
| **PostgreSQL & Migrations** | Actual PostgreSQL 16 connection; Alembic `upgrade head` and `downgrade base` clean; `validate_database_url()` rejects SQLite in `production`. |
| **Authentication & Sessions** | Successful registration, verification, login, logout, password recovery; rejected unverified/suspended users; rejected expired, invalid, and revoked tokens/sessions; uniform anti-enumeration responses. |
| **Workspaces & Ownership** | Duplicate email/slug handling; transactional creation of `workspaces` + `Owner` `workspace_memberships`; sole-owner demotion/removal blocked (`409`). |
| **Tenant Isolation & RLS** | Cross-tenant access denied (`403`) across all protected routes; PostgreSQL RLS verified with `agentcloud_app` (`NOBYPASSRLS`) and `SET LOCAL` transaction isolation under concurrent/pooled connections. |
| **RBAC & Anti-Escalation** | `Viewer`/`Analyst` blocked from profile/member mutations; `Admin` blocked from `Owner` changes; self-role-escalation rejected. |
| **Entitlements** | Customer self-granting of entitlements rejected; `active` entitlement grants CFO Agent landing; `expired`, `suspended`, and `revoked` entitlements denied (`403`). |
| **Audit & Logging** | Security events recorded in `audit_events` without PII/secrets/financials; `agentcloud_app` cannot `UPDATE`/`DELETE` `audit_events`; Uvicorn access-log policy verified free of tokens/emails/query secrets. |
| **Frontend & Build** | `tsc -b && vite build` passes; browser integration verifies register/login → workspace creation → agent catalogue → entitled CFO Agent landing & access-denied states. |
| **Supply Chain & Regressions** | Hash-pinned `requirements.lock` / `requirements-dev.lock` / `package-lock.json` pass `pip-audit` & `npm audit` (0 high/critical); Phase 3A (11/11) and Phase 2 (21/21 synthetic PoC) regressions remain intact. |
