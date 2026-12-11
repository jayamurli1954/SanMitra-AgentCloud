# Phase 3B.1 Implementation Report — PostgreSQL Schema, RLS, and Linux CI

**Status:** **Completed & Merged (PR #7 merged into `main` at `814dcd8a3c4e657a40624f18f140ba5fbb7f99c1`)**
**Branch:** `phase3b/postgresql-rls-foundation` (PR #7, merged; final implementation SHA `e12086abb8b066d883772a4c720912d7280b5917`)
**Linux CI Run:** `48771692017` (`python-syntax` Passed in 6s; `postgres-rls-integration` Passed in 1m12s)
**Baseline `main` Commit:** `10d91857163dbfbe1a609f27fd3f096f3fcd3e7e` (Phase 3B.0 closed)
**Date:** 11 December 2026

---

## 1. Implementation Summary

Phase 3B.1 implements the PostgreSQL 16 database schema, Alembic migrations, least-privilege database roles (`agentcloud_migrator`, `agentcloud_app`, `agentcloud_security_definer`), membership-aware Row-Level Security (RLS) policies, hardened `SECURITY DEFINER` bootstrap functions, and Linux CI `postgres:16` integration/security test suite.

**Migration Integrity Decision:** Because Draft PR #7 is unmerged (`main` contains no Phase 3B migrations), all `SR-01`–`SR-07` security corrections were incorporated directly into the unpublished `20261211_0002_rls_roles_and_bootstrap.py` revision rather than leaving known security weaknesses in migration history. Full `base → head → downgrade base → upgrade head` roundtrip is verified in Linux CI `postgres:16`.

**Scope Boundary:** Zero Supabase Auth integration, zero login/registration endpoints or screens, zero payment gateways, zero CFO Agent financial calculations, zero new Python/npm packages, and zero modifications to `D:\sanmitra_unified-Next` or `D:\SSDV`.

---

## 2. Database Schema & Migration Inventory

| Revision | File | Summary |
|---|---|---|
| `20261211_0001` | `backend/migrations/versions/20261211_0001_core_platform_schema.py` | Creates `users`, `workspaces` (defaults: `IN`, `INR`, `Asia/Kolkata`, `en-IN`, `fy_start_month=4` — not hardcoded), `workspace_memberships`, `agent_catalogue`, `agent_entitlements` (`trial\|active\|expired\|suspended\|revoked` + `limits_json`), and `audit_events`; seeds `cfo_agent` only. |
| `20261211_0002` | `backend/migrations/versions/20261211_0002_rls_roles_and_bootstrap.py` | Revokes schema `CREATE`/`TRUNCATE`; enforces column-level `users` updates (`SR-01`), `SELECT`-only `workspace_memberships` (`SR-03`), `is_active_workspace_member()` membership/lifecycle enforcement (`SR-02`, `SR-05`), actor-bound `audit_events` (`SR-06`), and `agentcloud_security_definer`-owned functions with `search_path = pg_catalog, public, pg_temp` (`SR-04`). |

---

## 3. Database Role & Effective Privilege Matrix

| Role | Attributes | Effective Table / Function Privileges | Purpose |
|---|---|---|---|
| `agentcloud_migrator` | `LOGIN`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOBYPASSRLS` | Owner of all 6 tables; member of `agentcloud_security_definer` (`INHERIT FALSE, SET TRUE`) for ownership transfer only | Runs Alembic migrations only (`MIGRATION_DATABASE_URL`) |
| `agentcloud_security_definer` | `NOLOGIN`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOBYPASSRLS`, **owns 0 tables** | `users`: `SELECT, INSERT, UPDATE`; `workspaces`: `SELECT, INSERT`; `workspace_memberships`: `SELECT, INSERT`; `audit_events`: `INSERT` | Least-privilege owner of all 5 `SECURITY DEFINER` functions |
| `agentcloud_auth_sync` | `LOGIN`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOBYPASSRLS`, **owns 0 tables** | **Zero** direct table privileges; `EXECUTE` on `upsert_identity_user()` only | Reserved for Phase 3B.2 verified JWT auth sync (`FR-01`) |
| `agentcloud_app` | `LOGIN`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOBYPASSRLS`, **owns 0 tables** | `agent_catalogue`: `SELECT`<br>`users`: `SELECT`, `UPDATE (full_name, updated_at)`<br>`workspaces`: `SELECT`, `UPDATE (name, fy_start_month, timezone, locale, updated_at)` (Owner-only via RLS)<br>`workspace_memberships`: `SELECT` only<br>`agent_entitlements`: `SELECT` only<br>`audit_events`: `SELECT, INSERT` (user-scoped only; no `UPDATE`/`DELETE`/`TRUNCATE`) | FastAPI runtime & integration test role (`DATABASE_URL`) |

---

## 4. SECURITY DEFINER Function & RLS Inventory

- `public.is_active_workspace_member(uuid)` — `STABLE`, `SECURITY DEFINER`, owner `agentcloud_security_definer`, `SET search_path = pg_catalog, public, pg_temp`. Verifies active, email-verified user + active membership + active workspace + matching `app.current_user_id` and `app.current_workspace_id`.
- `public.is_active_user_and_workspace(uuid, uuid)` — `STABLE`, `SECURITY DEFINER`, owner `agentcloud_security_definer`, `SET search_path = pg_catalog, public, pg_temp`. Enforces active verified user + active workspace on pre-workspace membership discovery (`FR-02`).
- `public.is_active_workspace_owner(uuid)` — `STABLE`, `SECURITY DEFINER`, owner `agentcloud_security_definer`, `SET search_path = pg_catalog, public, pg_temp`. Restricts workspace configuration `UPDATE`s to active `owner` memberships (`FR-03`).
- `public.upsert_identity_user(...)` — `SECURITY DEFINER`, owner `agentcloud_security_definer`, `SET search_path = pg_catalog, public, pg_temp`. Executable **only** by `agentcloud_auth_sync` (`FR-01`); never reactivates `suspended`/`deleted` users (`SR-07`). **Phase 3B.2 Gate:** Must be called exclusively after cryptographic JWT validation.
- `public.create_workspace_with_owner(...)` — `SECURITY DEFINER`, owner `agentcloud_security_definer`, `SET search_path = pg_catalog, public, pg_temp`. Derives actor strictly from `app.current_user_id` (`IS-04`), creates workspace + `'owner'` membership + sanitized `audit_events` atomically.
- **Trust Boundary Note (`FR-04`):** Transaction-local GUC context (`app.current_user_id`, `app.current_workspace_id`) is trusted server-side context set by FastAPI after authentication; PostgreSQL does not independently cryptographically authenticate GUC values. RLS is not a defense against arbitrary SQL execution under a compromised shared runtime credential.
- **Audit Note:** `audit_events` is append-only via PostgreSQL privilege restriction (`REVOKE UPDATE, DELETE, TRUNCATE`), **not** cryptographically tamper-proof against a DBA/superuser.

---

## 5. Local Windows PostgreSQL 16 Setup Instructions (`FR-05`)

Native PostgreSQL 16 (`postgresql-x64-16`) is installed and running on Windows (`C:\Program Files\PostgreSQL\16\bin\psql.exe`). `backend/scripts/init_postgres_roles.sql` validates role/DB ownership, revokes `PUBLIC` `CONNECT`, and operates **only** on `agentcloud_migrator`, `agentcloud_app`, `agentcloud_auth_sync`, `agentcloud_security_definer`, `agentcloud_dev`, and `agentcloud_test`.

1. **Verify `postgres` admin connectivity** in Windows Command Prompt (`cmd.exe`):
   ```cmd
   cd /d D:\SanMitra-AgentCloud
   "C:\Program Files\PostgreSQL\16\bin\psql.exe" -h localhost -p 5432 -U postgres -d postgres -W
   ```
   *(Enter your existing `postgres` password interactively, then `\q` to exit.)*

2. **Provision AgentCloud roles and databases securely** (masked interactive prompts, zero CLI password args or shell history):
   ```powershell
   powershell -ExecutionPolicy Bypass -File D:\SanMitra-AgentCloud\backend\scripts\setup_local_postgres.ps1
   ```

3. **Configure local environment securely (`backend/.env`):**
   ```powershell
   powershell -ExecutionPolicy Bypass -File D:\SanMitra-AgentCloud\backend\scripts\configure_local_env.ps1
   ```
   - Uses masked `Read-Host -AsSecureString` prompts (zero CLI password args or shell history), rejects blank passwords, and refuses to overwrite an existing `backend/.env` without explicit `y` confirmation.
   - Stages an empty temporary file, strips inherited NTFS ACLs (`/inheritance:r`), grants `(F)` exclusively to the current Windows user, `NT AUTHORITY\SYSTEM`, and `BUILTIN\Administrators`, and verifies `AreAccessRulesProtected` + absence of broad principals (`Authenticated Users`, `BUILTIN\Users`, `Everyone`) **before** writing any credentials to disk.
   - Fails closed (`exit 1`) without modifying any existing valid `backend/.env` if ACL enforcement or verification fails.
   - `backend/.env` is excluded from Git (`.gitignore:2:.env`) and has been secured on the local development workstation with `AreAccessRulesProtected : True` and explicit `(F)` access limited to `BUILTIN\Administrators`, `NT AUTHORITY\SYSTEM`, and `DESKTOP-47ETMK8\Muralidhar` (zero inherited or broad-group ACEs). Local `backend/.env` remains development-only; production requires a dedicated secret manager.

4. **Run migrations and tests using the designated migrator/test connections:**
   - **Development database (`agentcloud_dev`, non-destructive):** Set `AGENTCLOUD_ENV=development` and `DATABASE_URL` to `MIGRATION_DATABASE_URL` (`agentcloud_migrator` on `agentcloud_dev`), then run `python -m alembic upgrade head`.
   - **Disposable test database (`agentcloud_test`, destructive roundtrip & RLS suite):** Set `AGENTCLOUD_ENV=test`, `DATABASE_URL` to `POSTGRES_TEST_MIGRATOR_URL` (`agentcloud_migrator` on `agentcloud_test`), plus `POSTGRES_TEST_MIGRATOR_URL`, `POSTGRES_TEST_APP_URL`, and `POSTGRES_TEST_AUTH_SYNC_URL`, then run `python -m alembic upgrade head` and `python -m pytest tests -rs -q` from `backend/`. (The destructive-test guard rejects any database other than `agentcloud_test`.)

---

## 6. Test Warning Investigation & Acceptance Checklist

- **`StarletteDeprecationWarning` (`fastapi/testclient.py:1`):** Caused by Starlette 1.10.0 warning when `httpx` (`0.29.0`, the Phase 3A approved pin) is used instead of `httpx2`. Affects `TestClient` in `test_foundation.py` only; does **not** affect runtime FastAPI/Uvicorn or PostgreSQL security behavior. Retained to preserve Phase 3A approved package locks.
- **CI Skip Prevention:** `test_postgres_rls.py` raises `RuntimeError` if `CI=true` and `POSTGRES_TEST_MIGRATOR_URL` / `POSTGRES_TEST_APP_URL` are unset, ensuring Linux CI can never silently skip PostgreSQL security tests.

| Check | Status | Notes |
|---|---|---|
| Python syntax (`compileall`) | **Passed** | Windows & Linux CI |
| Phase 3A foundation tests (`test_foundation.py`) | **Passed (11/11)** | Windows & Linux CI (1 `StarletteDeprecationWarning`) |
| Phase 2 synthetic PoC regression (`validation/phase2`) | **Passed (21/21)** | Windows (`2.48s`; isolated synthetic PoC evidence) |
| Linux CI `postgres:16` (`SR-01`–`SR-07`, `FR-01`–`FR-04`, roundtrip) | **Passed (26/26, 0 skipped)** | Latest pushed commit verified in `.github/workflows/ci.yml` (`python-syntax` + `postgres-rls-integration`) |
| Local Windows PostgreSQL `16.11` preflight & roles | **Passed** | All 6 role/DB connections OK; `agentcloud_dev`/`agentcloud_test` owned by `agentcloud_migrator`; `PUBLIC` `CONNECT` revoked; `agentcloud_security_definer` owns 0 tables |
| Local Alembic migrations (`agentcloud_dev` & `agentcloud_test`) | **Passed** | `agentcloud_dev` and `agentcloud_test` both at `20261211_0002 (head)` |
| Local Windows PostgreSQL `16.11` backend suite (`backend/.venv`) | **Passed (26/26, 0 skipped)** | `26 passed, 1 warning in 10.91s` (`StarletteDeprecationWarning` on `TestClient` only) |
| Local `backend/.env` NTFS ACL & config load | **Passed** | `AreAccessRulesProtected : True`; `(F)` for `BUILTIN\Administrators`, `NT AUTHORITY\SYSTEM`, `DESKTOP-47ETMK8\Muralidhar` only; `get_settings()` loads cleanly without printing secrets |
| Legacy DB boundary check (read-only) | **Recorded (Untouched)** | `mitrabooks_db`, `sanmitra`, `sanmitra_restore_drill_20260717t172215z`, `postgres`, `template0`, `template1` untouched; note legacy DBs retain PostgreSQL default `PUBLIC` `CONNECT = True` (no changes made) |
| Phase 3B.2 (Supabase Auth, JWT, `IS-03`, `SR-07` caller enforcement) | **Pending** | Not started |

---

## 7. Mandatory Deferred Security Register

- **`IS-03`:** JWT expiry, session revocation, and logout enforcement in Phase 3B.2.
- **`IS-04`:** Identity context derived exclusively from verified server-side authentication.
- **`SR-07`:** Identity synchronization exclusively through verified JWT claims and `agentcloud_auth_sync`.
- **`IS-05`:** Regional data residency verification before production deployment.
- **Legacy Database Access Boundary:** `mitrabooks_db`, `sanmitra`, `sanmitra_restore_drill_20260717t172215z`, `postgres`, `template0`, and `template1` retain default `PUBLIC` `CONNECT = True`; no legacy permission changes authorized without a separate security review.
- **Production Secrets & Governance:** Local `backend/.env` is development-only; production secrets management and GitHub governance reassessment remain mandatory pre-production gates.
- **`StarletteDeprecationWarning`:** Future dependency maintenance (retained on approved `HTTPX 0.29.0` pin).
- **Phase 2 Correction Gates (`C-01`–`C-06`):** Preserved unchanged for Phases 3C/3D.
