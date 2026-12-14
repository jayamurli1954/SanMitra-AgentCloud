# Phase 3B.3 Development Blueprint — Workspace Management and RBAC

**Status:** Phase 3B.3A Design & Reuse Validation (Docs-Only Draft PR — Do Not Implement 3B.3B Before Approval)  
**Branch:** `phase3b3/workspace-rbac-design`  
**Approved Baseline `main`:** `91d74b5941cd27f5886bffbe4a497bc989f56e10`  
**Installed Database Revision:** `20261214_0006` (zero migrations executed in 3B.3A)  
**Date:** 14 December 2026  
**Additional Expenditure:** **₹0 / $0**

---

## 1. Objective & Reuse-First Scope

Establish the minimum reusable multi-tenant workspace, membership, and RBAC foundation required for the first end-to-end **CFO Agent** vertical slice — reusing the accepted Phase 3B.1 PostgreSQL schema/RLS foundation and Phase 3B.2 authentication foundation.

- **No** new IAM framework, authorization microservice, policy engine, enterprise org hierarchy, subsidiary consolidation, accounting-firm multi-client portal, SMTP email invitation system, billing, frontend, or Legal AI implementation.
- **One workspace = one customer/business entity** for MVP (multi-user per workspace; multi-workspace per user). No separate `company` table is required in MVP.

---

## 2. Existing Implementation Inventory (Verified Read-Only at `20261214_0006`)

| Asset | Existing State | Reusable As-Is? |
|---|---|---|
| `public.users` | `status IN ('pending_verification','active','suspended','deleted')`, `FORCE RLS`, `agentcloud_app` `SELECT` only | **Yes** |
| `public.workspaces` | `slug` unique, `fy_start_month 1..12`, `status IN ('active','suspended','pending_deletion','deleted')`, `created_by_user_id ON DELETE RESTRICT`, `FORCE RLS`, `agentcloud_app` `SELECT` only (`workspaces_owner_update` policy exists, no `UPDATE` grant) | **Yes** (needs narrow definer fn or column grant in `0007`) |
| `public.workspace_memberships` | `role IN ('owner','admin','analyst','viewer')`, `status IN ('active','suspended','revoked')`, unique `(workspace_id, user_id)`, `FORCE RLS`, `agentcloud_app` `SELECT` only | **Yes** (needs narrow definer fns in `0007`) |
| `public.agent_catalogue` & `public.agent_entitlements` | Schema + `FORCE RLS` + `entitlements_tenant_select` ready | **Deferred to 3B.4** |
| `public.audit_events` | Append-only, `FORCE RLS`, `agentcloud_app` `SELECT` & `INSERT` (`audit_events_user_insert` checks `actor_type='user'`, `actor_user_id`, non-null `workspace_id`, `is_active_workspace_member(workspace_id)`) | **Yes** |
| `public.auth_sessions` | `FORCE RLS`, zero direct `agentcloud_app` privileges | **Yes** |
| `create_workspace_with_owner(...)` | `SECURITY DEFINER`, owned by `agentcloud_security_definer`, `PUBLIC=False`, `app=True`, `sync=False` | **Yes** (pair with same-tx audit write) |
| `is_active_user_and_workspace`, `is_active_workspace_member`, `is_active_workspace_owner` | `SECURITY DEFINER`, owned by `agentcloud_security_definer`, `PUBLIC=False`, `app=True`, `sync=False` | **Yes** |
| `AuthenticatedContext`, `get_authenticated_db_session()`, `set_transaction_tenant_context()` | Verified JWT + active session + same-connection `agentcloud_app` role check + transaction-local `app.current_user_id` & `app.current_workspace_id` | **Yes** |

---

## 3. Work Packages & Estimated Effort

| Work Package | Scope | Estimated Effort |
|---|---|---|
| **3B.3A** *(current)* | Architecture validation, schema/policy audit, RBAC matrix, API contracts, `0007` proposal, test plan | Half day |
| **3B.3B** *(pending approval)* | Narrow migration `20261214_0007`, `backend/app/workspaces/`, `backend/app/api/v1/workspaces.py`, workspace audit, RBAC dependency | 1–2 days |
| **3B.3C** *(pending approval)* | Real-PG16 cross-tenant isolation, concurrency (last-owner/role), full regression, Linux CI & formal closure | 1 day |
