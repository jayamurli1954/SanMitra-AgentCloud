# Phase 3B.3 Workspace RBAC Architecture and API Contracts

**Status:** Phase 3B.3A Design Proposal (Docs-Only — Pending Design Acceptance)  
**Database Revision:** `20261214_0006` (migration `20261214_0007` proposed below, **not** created or executed)  
**Date:** 14 December 2026  

---

## 1. Existing Role Model & Permission Matrix (No Role Rename)

The database constraint `ck_memberships_role` defines **four existing roles**: `owner`, `admin`, `analyst`, `viewer`. These are preserved as-is.

| Permission | `owner` | `admin` | `analyst` | `viewer` |
|---|---|---|---|---|
| View workspace details | ✓ | ✓ | ✓ | ✓ |
| Update workspace details (`name`, `timezone`, `locale`, `fy_start_month`) | ✓ | ✓ | — | — |
| List workspace members | ✓ | ✓ | ✓ | ✓ |
| Add existing verified user as `analyst` / `viewer` | ✓ | ✓ | — | — |
| Add / promote / demote / revoke `admin` | ✓ | — | — | — |
| Revoke `analyst` / `viewer` | ✓ | ✓ | — | — |
| Transfer ownership (`owner` → active member) | ✓ | — | — | — |
| Archive / deactivate workspace | ✓ | — | — | — |
| View workspace audit events (`workspace_id` scoped) | ✓ | ✓ | — | — |
| Access entitled agents *(additionally gated by Phase 3B.4)* | ✓ | ✓ | ✓ | ✓ (read-only) |
| Manage subscriptions / billing | Future | — | — | — |

**Hard Prohibitions (Default-Deny):** No self-promotion, no unauthorized role escalation, no `admin` creating/modifying `owner` or `admin`, no removal/demotion of the last active `owner`, no cross-workspace membership manipulation, no client-supplied `created_by_user_id`/`owner_user_id`/`role` override on creation, no access by `suspended`/`deleted` users or `revoked`/`suspended` memberships.

---

## 2. Verified Workspace Authorization Context & Transaction Boundary

Client-supplied `workspace_id` is strictly a resource selector, **never** proof of authorization.

1. Reuse `get_active_session_context()` (verifies JWT, active local session, active local user).
2. Check active workspace membership + required role via `public.workspace_memberships` / `SECURITY DEFINER` helper **inside the same SQLAlchemy `Session`**.
3. Call `set_transaction_tenant_context(session, user_id=ctx.session.user_id, workspace_id=workspace_id)`.
4. Execute operation (or `SECURITY DEFINER` lifecycle function) and commit/rollback cleanly.
5. Release connection (transaction-local `set_config(..., true)` guarantees zero context leakage on pool reuse).

**Linearization rule:** Any membership revocation committed before a new request begins authorization denies that request (`404` for unauthorized workspace existence hiding, or `403` when caller is a confirmed active member lacking role permission). In-flight requests already past authorization remain bounded by transaction completion.

---

## 3. Minimal MVP API Contracts (`/api/v1/workspaces`)

All endpoints require Bearer JWT + active local session + active verified user. Unauthorized/non-member `workspace_id` lookups return **`404`** (avoid workspace existence oracle).

| Method & Path | Min Role | Purpose & Key Semantics | Audit Event |
|---|---|---|---|
| `POST /api/v1/workspaces` | Verified active user | Create workspace + atomic `owner` membership via `create_workspace_with_owner()` (no client owner/role fields). `409` on duplicate `slug`. Fail-closed same-tx audit. | `workspace.created` |
| `GET /api/v1/workspaces` | Verified active user | List only workspaces where caller holds `status='active'` membership and workspace `status='active'`. | *(none)* |
| `GET /api/v1/workspaces/{workspace_id}` | `viewer` | Retrieve workspace details. | *(none)* |
| `PATCH /api/v1/workspaces/{workspace_id}` | `admin` | Update `name`, `timezone`, `locale`, `fy_start_month` (optional `status='suspended'` restricted to `owner`). | `workspace.updated` / `workspace.archived` |
| `GET /api/v1/workspaces/{workspace_id}/members` | `viewer` | List workspace members (no sensitive auth fields, no raw provider subjects). | *(none)* |
| `POST /api/v1/workspaces/{workspace_id}/members` | `admin` (`owner` for `admin` role) | Add an **existing verified active user** by email/ID (no SMTP invitation email in MVP). `409` on active duplicate; reactivates `revoked` row cleanly if authorized. | `workspace.member.added` |
| `PATCH /api/v1/workspaces/{workspace_id}/members/{member_id}` | `admin` (`owner` for `admin`/`owner`) | Change role (`analyst`/`viewer`/`admin`). Last-owner guard under `FOR UPDATE` workspace lock. | `workspace.member.role_changed` |
| `DELETE /api/v1/workspaces/{workspace_id}/members/{member_id}` | `admin` (`owner` for `admin`) | Soft-revoke (`status='revoked'`); immediate access termination. Last-owner guard under `FOR UPDATE` lock. | `workspace.member.revoked` |

**Deferred (No SMTP):** Email invitation delivery & token acceptance flows remain deferred behind the SMTP gate. MVP adds only already-registered verified users.

---

## 4. Workspace Audit Reuse (`public.audit_events`)

Reuse existing `public.audit_events` (`workspace_id = <wid>`, `actor_type = 'user'`, `actor_user_id = <uid>`, `outcome IN ('success','denied','failure')`, bounded sanitized JSON metadata with zero PII/secrets). Failed mandatory audit inserts on state-changing writes roll back atomically. Denied checks log `workspace.access.denied` without converting denial into authorization.

---

## 5. Narrow Migration Proposal (`20261214_0007` — Proposal Only, NOT Executed)

**Why needed:** Read-only inspection confirmed `agentcloud_app` holds **`SELECT` only** on `workspaces` and `workspace_memberships`, and `create_workspace_with_owner()` does not cover updates, membership management, ownership transfer, or archival.

**Proposed forward migration `20261214_0007_workspace_rbac_functions.py` (revises `20261214_0006`):**
- Zero new tables, zero new roles, zero broad `INSERT`/`UPDATE`/`DELETE` grants to `agentcloud_app`.
- Add narrowly scoped `SECURITY DEFINER` functions owned by `agentcloud_security_definer`, `SET search_path = pg_catalog, public, pg_temp`, `REVOKE ALL FROM PUBLIC, agentcloud_auth_sync`, `GRANT EXECUTE TO agentcloud_app`:
  1. `update_workspace_details(p_workspace_id, p_name, p_timezone, p_locale, p_fy_start_month)` (checks active `owner`/`admin`, `FOR UPDATE`).
  2. `archive_workspace(p_workspace_id)` (checks active `owner`, `FOR UPDATE`).
  3. `add_workspace_member(p_workspace_id, p_target_user_email, p_role)` (checks caller role vs target role, verifies target `users.status='active' AND email_verified=true`, `FOR UPDATE` workspace lock, safe upsert on `revoked`).
  4. `update_workspace_member_role(p_workspace_id, p_member_id, p_new_role)` (checks caller role, prevents self-promotion, prevents demoting last active `owner` under `FOR UPDATE` workspace lock).
  5. `revoke_workspace_member(p_workspace_id, p_member_id)` (checks caller role, prevents revoking last active `owner` under `FOR UPDATE` workspace lock).
  6. `transfer_workspace_ownership(p_workspace_id, p_target_member_id)` (checks active `owner`, atomic swap under `FOR UPDATE` workspace lock).
  7. *(Optional if `WD-02` = add `'archived'`)*: expand `ck_workspaces_status` safely (non-destructive).
- Downgrade drops only the new functions without deleting any workspace, membership, or audit rows.
