# Phase 3B.3 Development Blueprint — Workspace Management and RBAC

**Status:** Phase 3B.3A Design & Reuse Validation — **Revised Post Independent Review** (Docs-Only Draft PR #23 — Do Not Implement 3B.3B Before Design Acceptance & Founder Approval)  
**Branch:** `phase3b3/workspace-rbac-design`  
**Approved Baseline `main`:** `91d74b5941cd27f5886bffbe4a497bc989f56e10`  
**Reviewed Prior Head SHA:** `04193dcd0976a073e15ed60a0d8dd08f6de248c6`  
**Installed Database Revision:** `20261214_0006` (zero migrations created or executed in 3B.3A)  
**Date:** 14 December 2026  
**Additional Expenditure:** **₹0 / $0**

---

## 1. Objective & Reuse-First Scope

Establish the minimum reusable multi-tenant workspace, membership, and RBAC foundation required for the first end-to-end **CFO Agent** vertical slice — reusing the accepted Phase 3B.1 PostgreSQL schema/RLS foundation and Phase 3B.2 authentication foundation.

- **No** new IAM framework, authorization microservice, policy engine, enterprise org hierarchy, subsidiary consolidation, accounting-firm multi-client portal, SMTP email invitation system, billing, frontend, enterprise account-recovery infrastructure, or Legal AI implementation.
- **One workspace = one customer/business entity** for MVP (multi-user per workspace; multi-workspace per user). No separate `company` table is required in MVP.
- **Phase 3B.3B authorization status:** **NOT authorized.** All six Founder decisions (`WD-01`–`WD-06`) and any newly surfaced consent/recovery decisions (`WD-07`, `WD-08`) remain **pending explicit Founder approval** (see [02_Workspace_RBAC_Security_Test_Plan_and_Decision_Register.md](02_Workspace_RBAC_Security_Test_Plan_and_Decision_Register.md)).

---

## 2. Existing Implementation Inventory (Verified Read-Only Against Live PG16 `agentcloud_dev` at `20261214_0006`)

All facts below were directly queried from `pg_roles`, `information_schema.role_table_grants`, `information_schema.column_privileges`, `pg_class`, `pg_policies`, and `pg_proc` on `agentcloud_dev` at revision `20261214_0006`, and cross-checked with `backend/migrations/versions/20261211_0001_core_platform_schema.py` and `20261211_0002_rls_roles_and_bootstrap.py`.

### 2.1 Database Roles & `FORCE RLS` Posture

| Role | `rolsuper` | `rolcanlogin` | `rolbypassrls` | Key Note |
|---|---:|---:|---:|---|
| `agentcloud_app` | `False` | `True` | `False` | FastAPI runtime role; subject to all `FORCE RLS` policies |
| `agentcloud_auth_sync` | `False` | `True` | `False` | Identity sync role; `EXECUTE` on `upsert_identity_user()` only |
| `agentcloud_migrator` | `False` | `True` | `False` | Schema migration role (`_migrator_all` policies) |
| `agentcloud_security_definer` | `False` | `False` | **`False`** | Owns zero tables and **does NOT bypass `FORCE RLS`**; every definer operation requires both a SQL privilege grant **and** a matching RLS policy |

**`FORCE RLS` tables (6):** `agent_entitlements`, `audit_events`, `auth_sessions`, `users`, `workspace_memberships`, `workspaces`. (`agent_catalogue` and `alembic_version` have RLS disabled.)

### 2.2 Table, Column Grant, Policy & Function Inventory

| Asset | Verified Existing State at `20261214_0006` | Reusable As-Is? |
|---|---|---|
| `public.users` | `status IN ('pending_verification','active','suspended','deleted')`, `email_verified boolean`, `uq_users_email_lower` (`lower(email)`), `FORCE RLS`. `agentcloud_app`: `SELECT` + `UPDATE (full_name, updated_at)`. `agentcloud_security_definer`: `SELECT, INSERT, UPDATE` (`users_definer_sync` `FOR ALL`). | **Yes** |
| `public.workspaces` | `slug` unique (`uq_workspaces_slug`), `fy_start_month 1..12`, `status IN ('active','suspended','pending_deletion','deleted')`, `created_by_user_id ON DELETE RESTRICT`, `deleted_at`, `FORCE RLS`. **`agentcloud_app`:** `SELECT` **plus column-level `UPDATE (name, fy_start_month, timezone, locale, updated_at)`** (`20261211_0002` line 38; `workspaces_owner_update` policy allows only `is_active_workspace_owner(id)`). **`agentcloud_security_definer`:** `SELECT, INSERT` **only** (no `UPDATE` grant, no `UPDATE` RLS policy). | **Needs `0007` narrowing:** revoke direct `UPDATE (...)` from `agentcloud_app` & drop `workspaces_owner_update` so all mutations are locked & audited inside `SECURITY DEFINER` functions; grant `UPDATE` + scoped policy to `agentcloud_security_definer`; expand `ck_workspaces_status` with `'archived'` (if `WD-02` approved). |
| `public.workspace_memberships` | `role IN ('owner','admin','analyst','viewer')`, `status IN ('active','suspended','revoked')`, `uq_workspace_memberships_workspace_user (workspace_id, user_id)`, `invited_by_user_id ON DELETE SET NULL`, `FORCE RLS`. **`agentcloud_app`:** `SELECT` only. **`agentcloud_security_definer`:** `SELECT, INSERT` **only** (no `UPDATE` grant, no `UPDATE` RLS policy). | **Needs `0007`:** grant `UPDATE` + scoped policy to `agentcloud_security_definer` and add narrow lifecycle functions. |
| `public.agent_catalogue` & `public.agent_entitlements` | Schema + `FORCE RLS` on `agent_entitlements` + `entitlements_tenant_select` (`agentcloud_app` `SELECT` only) ready. | **Deferred to 3B.4** |
| `public.audit_events` | Append-only (`SELECT, INSERT` for `agentcloud_app`; `INSERT` for `agentcloud_security_definer`), `FORCE RLS`. `audit_events_select` allows **any** `is_active_workspace_member(workspace_id)` (not yet restricted to `owner`/`admin`). `audit_events_user_insert` requires `actor_type='user'`, `actor_user_id=app.current_user_id`, `workspace_id IS NOT NULL`, `is_active_workspace_member(workspace_id)`. `audit_events_definer_insert` allows `INSERT` to `agentcloud_security_definer` with `WITH CHECK (true)`. | **Yes — with contract hardening** (see `01` §4 for `WR-A04`: mutation audits inside `SECURITY DEFINER`, denied events separated). |
| `public.auth_sessions` | `FORCE RLS`, zero direct `agentcloud_app` privileges. | **Yes** |
| `create_workspace_with_owner(...)` | `SECURITY DEFINER`, owned by `agentcloud_security_definer`, `search_path=pg_catalog, public, pg_temp`, `PUBLIC=False`, `app=True`, `sync=False`. Checks `app.current_user_id` + `users.status='active' AND email_verified=true`; inserts workspace, `owner` membership, and same-tx `workspace.created` audit event. | **Yes** (note: lacks explicit `22023` blank/length checks; proposed hardening noted in `01` §5.2). |
| `is_active_user_and_workspace`, `is_active_workspace_member`, `is_active_workspace_owner` | `SECURITY DEFINER`, owned by `agentcloud_security_definer`, `search_path=pg_catalog, public, pg_temp`, `PUBLIC=False`, `app=True`, `sync=False`. All require `users.status='active'`, `email_verified=true`, `workspaces.status='active'`, and (for member/owner) `workspace_memberships.status='active'`. | **Yes** |
| `record_auth_audit_event(...)` | Strict 9-event `20261214_0006` contract; `PUBLIC=False`, `app=True`, `sync=False`; writes `workspace_id = NULL`. | **Yes — auth events only** (workspace events must NOT weaken this contract; separate workspace audit validation inside lifecycle functions / dedicated helper). |
| `AuthenticatedContext`, `get_authenticated_db_session()`, `set_transaction_tenant_context()` | Verified JWT + active session + same-connection `agentcloud_app` role check + transaction-local `app.current_user_id` & `app.current_workspace_id`. | **Yes** |

> **Correction from prior PR #23 draft:** The prior blueprint stated `agentcloud_app` held "`SELECT` only" on `public.workspaces`. Live PG16 inspection and `20261211_0002` line 38 confirm `agentcloud_app` currently holds column-level `UPDATE (name, fy_start_month, timezone, locale, updated_at)`. Revoking that direct grant in proposed `0007` closes an unaudited mutation bypass (see `WR-A04`, `WR-A06`).

---

## 3. Work Packages & Estimated Effort

| Work Package | Scope | Estimated Effort | Status |
|---|---|---|---|
| **3B.3A** *(current)* | Architecture validation, live PG16 schema/policy audit, RBAC matrix, complete API & DB contracts, `0007` proposal, test plan, independent review response (`WR-A01`–`WR-A08`) | Half day | Draft PR #23 open (awaiting re-review) |
| **3B.3B** *(pending approval)* | Narrow migration `20261214_0007`, `backend/app/workspaces/`, `backend/app/api/v1/workspaces.py`, workspace audit, RBAC dependency | 1–2 days | **Not authorized** |
| **3B.3C** *(pending approval)* | Real-PG16 cross-tenant isolation, direct definer invocation, concurrency (last-owner/role/archive/suspend), audit-failure rollback, full regression, Linux CI & formal closure | 1 day | **Not authorized** |

---

## 4. Document Set (`docs/13_Phase_3B3_Workspace_RBAC/`)

1. `00_Phase_3B3_Development_Blueprint.md` *(this file)* — scope, verified inventory, work packages.
2. `01_Workspace_RBAC_Architecture_and_API_Contracts.md` — permission matrix, lifecycle state machine, locking/concurrency model, audit compatibility, verified-user lookup, `SECURITY DEFINER` hardening, complete API contracts, and proposal-only `20261214_0007`.
3. `02_Workspace_RBAC_Security_Test_Plan_and_Decision_Register.md` — Founder decision register (`WD-01`–`WD-08`, clearly distinguishing recommendations from approvals) and expanded Phase 3B.3C acceptance test matrix.
4. `03_Phase_3B3A_Independent_Architecture_Review_Response.md` — point-by-point response to `WR-A01`–`WR-A08` with exact schema/source evidence.
