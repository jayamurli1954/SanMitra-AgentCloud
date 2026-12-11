# Phase 3B Testing and Acceptance Plan

**Status:** Proposed — Awaiting Founder Approval
**Date:** 11 December 2026

---

## 1. Test Environments

1. **Local Development (Windows):** Existing native PostgreSQL 16 service (`postgresql-x64-16`) with an isolated `agentcloud_test` database and `agentcloud_app` / `agentcloud_migrator` roles.
2. **Linux CI (GitHub Actions `ubuntu-latest`):** Dedicated `postgres:16` service container running Alembic migrations (`upgrade head` → `downgrade base` → `upgrade head`) and the full backend pytest integration + security suite.

---

## 2. Mandatory Phase 3B Acceptance Criteria

All items below must pass against **real PostgreSQL 16** (not SQLite), with all RLS tests executed using the restricted **`agentcloud_app`** role (`NOBYPASSRLS`, non-owner) in Linux CI (`postgres:16`) before Phase 3B is accepted (`AC-08`):

| Category | Acceptance Requirement & Negative Test Scenario |
|---|---|
| **PostgreSQL & Migrations** | Actual PostgreSQL 16 connection; Alembic `upgrade head` → `downgrade base` → `upgrade head` clean; `validate_database_url()` rejects SQLite in `production`. |
| **Authentication & Sessions** | Successful registration, verification, login, logout, password recovery; **forged, expired, invalid `iss`, invalid `aud`, and `alg=none` JWTs rejected (`401`)**; disabled/suspended user rejected even with valid-signature JWT; uniform anti-enumeration responses. |
| **Workspaces & Ownership** | Duplicate email/slug handling; **concurrent/transactional** `workspaces` + `Owner` `workspace_memberships` creation atomic; **suspended workspace access denied (`403`)**; sole-owner demotion/removal blocked (`409`). |
| **Tenant Isolation & RLS** | **User A requesting Company B's data denied (`403`)**; **missing tenant context (`app.current_workspace_id` unset) denied by RLS**; **reused DB connection pool has zero tenant-context leakage** across sequential/concurrent requests; all RLS tests run as `agentcloud_app`. |
| **RBAC & Anti-Escalation** | **Removed or suspended membership denied (`403`)**; `Viewer`/`Analyst` blocked from profile/member mutations; `Admin` blocked from `Owner` changes; **direct API calls bypassing frontend denied (`403`)**. |
| **Entitlements** | Customer self-granting of entitlements rejected; `active`/`trial` entitlement grants CFO Agent landing; **`expired`, `suspended`, and `revoked` (disabled) entitlements denied (`403`)**. |
| **Audit & Logging** | Security events recorded in `audit_events` without PII/secrets/financials; **`agentcloud_app` attempting `UPDATE` or `DELETE` on `audit_events` denied by PostgreSQL**; Uvicorn access-log policy verified free of tokens/emails/query secrets. |
| **Frontend & Build** | `tsc -b && vite build` passes; browser integration verifies register/login → workspace creation → agent catalogue → entitled CFO Agent landing & access-denied states. |
| **Supply Chain & Regressions** | Hash-pinned `requirements.lock` / `requirements-dev.lock` / `package-lock.json` pass `pip-audit` & `npm audit` (0 high/critical); Phase 3A (11/11) and Phase 2 (21/21 synthetic PoC) regressions remain intact. |
