# Phase 3B.1 Implementation Report — PostgreSQL Schema, RLS, and Linux CI

**Status:** **Draft PR Submitted — Pending Independent Review, Linux CI Verification, and Founder Acceptance**
**Branch:** `phase3b/postgresql-rls-foundation`
**Baseline `main` Commit:** `10d91857163dbfbe1a609f27fd3f096f3fcd3e7e` (Phase 3B.0 closed)
**Date:** 11 December 2026

---

## 1. Implementation Summary

Phase 3B.1 implements the PostgreSQL 16 database schema, Alembic migrations, least-privilege database roles, Row-Level Security (RLS) policies, hardened `SECURITY DEFINER` bootstrap functions, and Linux CI `postgres:16` integration/security test suite.

**Scope Boundary:** Zero Supabase Auth integration, zero login/registration endpoints or screens, zero payment gateways, zero CFO Agent financial calculations, zero new Python/npm packages, and zero modifications to `D:\sanmitra_unified-Next` or `D:\SSDV`.

---

## 2. Database Schema & Migration Inventory

| Revision | File | Summary |
|---|---|---|
| `20261211_0001` | `backend/migrations/versions/20261211_0001_core_platform_schema.py` | Creates `users`, `workspaces` (defaults: `IN`, `INR`, `Asia/Kolkata`, `en-IN`, `fy_start_month=4` — not hardcoded), `workspace_memberships`, `agent_catalogue`, `agent_entitlements` (`trial\|active\|expired\|suspended\|revoked` + `limits_json`), and `audit_events`; seeds `cfo_agent` only. |
| `20261211_0002` | `backend/migrations/versions/20261211_0002_rls_roles_and_bootstrap.py` | Revokes schema `CREATE`/`TRUNCATE`; grants least-privilege table access to `agentcloud_app`; enables + forces RLS on `users`, `workspaces`, `workspace_memberships`, `agent_entitlements`, `audit_events`; creates default-deny policies; creates hardened `SECURITY DEFINER` `upsert_identity_user()` and `create_workspace_with_owner()`. |

SQLAlchemy models are defined in `backend/app/db/models.py` and transaction-local context helper `set_transaction_tenant_context()` in `backend/app/db/context.py`.

---

## 3. Database Role & Privilege Matrix

| Role | Attributes | Table Privileges | Purpose |
|---|---|---|---|
| `agentcloud_migrator` | `LOGIN`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOBYPASSRLS` | Owner of all 6 tables and 2 `SECURITY DEFINER` functions | Runs Alembic migrations only (`MIGRATION_DATABASE_URL`) |
| `agentcloud_app` | `LOGIN`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOBYPASSRLS`, **non-owner** | `agent_catalogue`: `SELECT`<br>`users`: `SELECT, UPDATE` (RLS)<br>`workspaces`: `SELECT, UPDATE` (RLS)<br>`workspace_memberships`: `SELECT, INSERT, UPDATE, DELETE` (RLS)<br>`agent_entitlements`: `SELECT` (RLS)<br>`audit_events`: `SELECT, INSERT` (RLS; no `UPDATE`/`DELETE`/`TRUNCATE`) | FastAPI runtime & integration test role (`DATABASE_URL`) |

---

## 4. RLS Policy & Safeguard Inventory (`IS-01`, `IS-02`, `IS-04`)

- **Default-Deny:** All policies evaluate `NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid` (or `app.current_user_id`), returning 0 rows when unset.
- **`FORCE ROW LEVEL SECURITY`:** Enabled on all 5 tenant/user/audit tables.
- **`IS-01` (`SECURITY DEFINER` hardening):** `upsert_identity_user()` and `create_workspace_with_owner()` are owned by `agentcloud_migrator`, set `search_path = pg_catalog, public`, schema-qualify all table references, revoke `PUBLIC` execute, and grant `EXECUTE` only to `agentcloud_app`.
- **`IS-02` (Runtime role restriction):** `agentcloud_app` cannot `CREATE`, `ALTER`, `TRUNCATE`, `SET ROLE`, or `UPDATE`/`DELETE` `audit_events`, nor `INSERT` into `agent_entitlements`.
- **`IS-04` (Server-derived bootstrap context):** `create_workspace_with_owner()` reads `app.current_user_id` from transaction-local PostgreSQL context (never a client-supplied user ID) and verifies `status = 'active'` and `email_verified = true`.
- **Audit Note:** `audit_events` is append-only via PostgreSQL privilege restriction (`REVOKE UPDATE, DELETE, TRUNCATE`), **not** cryptographically tamper-proof against a DBA/superuser.

---

## 5. Local PostgreSQL 16 Setup Instructions

Native PostgreSQL 16 (`postgresql-x64-16`) is installed and running on Windows (`C:\Program Files\PostgreSQL\16\bin\psql.exe`). During Phase 3B.1 execution, local `psql -U postgres -w` failed with `fe_sendauth: no password supplied`; per governance, existing passwords were not guessed or reset.

To provision the isolated local `agentcloud_dev` and `agentcloud_test` databases and roles on Windows, run once with your `postgres` administrator password:

```powershell
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -h 127.0.0.1 -U postgres -v ON_ERROR_STOP=1 `
  -v migrator_password="<LOCAL_MIGRATOR_PASSWORD>" `
  -v app_password="<LOCAL_APP_PASSWORD>" `
  -f backend/scripts/init_postgres_roles.sql
```

---

## 6. Verification & Acceptance Checklist

| Check | Status | Notes |
|---|---|---|
| Python syntax (`compileall`) | **Passed** | Local Windows check |
| Phase 3A foundation tests (`test_foundation.py`) | **Passed (11/11)** | Local Windows check (1 test-client `StarletteDeprecationWarning`) |
| Phase 2 synthetic PoC regression (`validation/phase2`) | **Passed (21/21)** | Local Windows check (isolated synthetic PoC evidence only) |
| Local Windows PostgreSQL 16 RLS tests | **Skipped locally** | Awaits founder execution of `init_postgres_roles.sql` with local `postgres` password |
| Linux CI `postgres:16` integration & RLS suite | **Run on PR** | Executes all 10 PostgreSQL + RLS + Alembic roundtrip tests as `agentcloud_app` |
| Phase 3B.2 (Supabase Auth, JWT, sessions, `IS-03`) | **Pending** | Not started; `IS-03` (JWT validity window/revocation after logout) carried to 3B.2 |
