# Phase 3B.3A — Independent Architecture Review Response (`WR-A01`–`WR-A08`)

**Date:** 14 December 2026  
**Draft PR:** `#23` (`phase3b3/workspace-rbac-design`, unmerged)  
**Reviewed Prior Head SHA:** `04193dcd0976a073e15ed60a0d8dd08f6de248c6`  
**Database Revision Verified Read-Only:** `20261214_0006` (`agentcloud_dev`, zero schema/policy/privilege changes)  
**Scope:** Documentation-only corrections. Migration `20261214_0007` is **not** created or executed; Phase 3B.3B is **not** started.

---

## Summary Disposition Table

| Finding | Priority | Disposition | Remaining Founder Decision |
|---|---|---|---|
| **WR-A01** | High | **Resolved in Design Docs** | `WD-02` (pending approval) |
| **WR-A02** | High | **Resolved in Design Docs** | `WD-06` (pending approval) |
| **WR-A03** | Critical | **Resolved in Design Docs** | None (covered by `WD-03`) |
| **WR-A04** | Critical | **Resolved in Design Docs** | None (covered by `WD-03`) |
| **WR-A05** | High | **Resolved in Design Docs** | `WD-04` + new **`WD-07`** (consent) |
| **WR-A06** | Critical | **Resolved in Design Docs** | `WD-03` (pending approval) |
| **WR-A07** | High | **Resolved in Design Docs** | New **`WD-08`** (orphaned-workspace recovery) |
| **WR-A08** | High | **Resolved in Design Docs** | None (audit viewing API explicitly deferred) |

---

## Detailed Responses (`WR-A01`–`WR-A08`)

### WR-A01 — Workspace Archival Contract Inconsistency (High)
- **Original finding:** `WD-02` recommended adding `'archived'`, while the API contract still listed `PATCH /api/v1/workspaces/{workspace_id}` with optional `status='suspended'`; restoration and safe downgrade were undefined.
- **Actual existing source / schema evidence:** `20261211_0001_core_platform_schema.py` lines 108–111 defines `ck_workspaces_status` as `status IN ('active', 'suspended', 'pending_deletion', 'deleted')`. `is_active_workspace_member()` and `is_active_workspace_owner()` (`20261211_0002` lines 90, 152) require `w.status = 'active'`.
- **Design correction:** Removed `status` from `PATCH` (`extra="forbid"` → `422`). Defined dedicated `POST /api/v1/workspaces/{workspace_id}/archive` (active eligible `owner` only) with full state-transition table separating customer archival (`'archived'`) from platform suspension (`'suspended'`), post-archive `404` visibility, deferred restoration, and a fail-closed `downgrade()` check that raises an exception if any `'archived'` row exists (never silently converts status).
- **Documentation location:** `01_Workspace_RBAC_Architecture_and_API_Contracts.md` §2.1, §6.5, §6.6, §7.2.
- **Proposed acceptance test:** `02` Matrix **#3** & **#6** (`Unit`, `PG16`, `API`).
- **Remaining decision:** `WD-02` (recommended Option B, pending Founder approval).

### WR-A02 — Ownership Transfer Contract Incomplete (High)
- **Original finding:** Dedicated ownership transfer endpoint was missing from the API table, and generic `PATCH`/`DELETE` membership routes were ambiguous regarding `owner` rows.
- **Actual existing source / schema evidence:** `create_workspace_with_owner()` (`20261211_0002` lines 467–472) inserts one initial `owner` membership; `ck_memberships_role` (`20261211_0001` line 156) allows `owner`, `admin`, `analyst`, `viewer`.
- **Design correction:** Added `POST /api/v1/workspaces/{workspace_id}/transfer-ownership` to the API summary table and full schema contract (§6.1, §6.10). Explicitly documented single active `owner` MVP semantics, eligible target requirements, outgoing owner demoted atomically to `'admin'`, self-transfer rejection (`422`/`22023`), concurrent transfer serialization via `FOR UPDATE` workspace lock, mandatory `workspace.ownership.transferred` audit in the same tx, and hard blocks preventing generic `POST`/`PATCH`/`DELETE` membership routes from creating, modifying, or revoking `owner` rows.
- **Documentation location:** `01` §2.2, §6.1, §6.8, §6.9, §6.10.
- **Proposed acceptance test:** `02` Matrix **#5** & **#7** (including 2-thread concurrent barrier test).
- **Remaining decision:** `WD-06` (recommended Option A, pending Founder approval).

### WR-A03 — Authorization Race Conditions (Critical)
- **Original finding:** Prior design allowed in-flight requests past authorization to finish without defining locking and revalidation inside privileged mutations.
- **Actual existing source / schema evidence:** Existing `agentcloud_app` role uses `READ COMMITTED` and `FORCE RLS`; `workspaces` and `workspace_memberships` currently have no lock-enforced lifecycle mutation functions except `create_workspace_with_owner()`.
- **Design correction:** Distinguished read-request semantics from privileged mutation semantics. Required every privileged lifecycle function to acquire locks in a fixed, deadlock-free global order: (1) `public.workspaces FOR UPDATE` → (2) `public.users FOR SHARE` (sorted by `id ASC`) → (3) `public.workspace_memberships FOR UPDATE` (sorted by `id ASC`), then **revalidate** authoritative `w.status`, actor `u.status`/`email_verified`, and actor `m.status`/`role` before mutating. Addressed demotion, revocation, archival, user suspension, and concurrent ownership transfer under `READ COMMITTED`.
- **Documentation location:** `01` §3.1, §7.1.
- **Proposed acceptance test:** `02` Matrix **#7** & **#9** (deterministic real-PG16 2-thread barrier tests).
- **Remaining decision:** None beyond `WD-03`.

### WR-A04 — Audit Policy Compatibility (Critical)
- **Original finding:** `audit_events_user_insert` requires active membership, conflicting with archival, revocation, ownership transfer, and non-member denial logging; mandatory mutation audits must not rely on voluntary API-side inserts.
- **Actual existing source / schema evidence:** Live PG16 inspection and `20261211_0002` lines 302–335 confirm:
  - `audit_events_user_insert` (`agentcloud_app`): requires `actor_type='user'`, `actor_user_id=app.current_user_id`, `workspace_id IS NOT NULL`, `is_active_workspace_member(workspace_id)`.
  - `audit_events_definer_insert` (`agentcloud_security_definer`): `FOR INSERT WITH CHECK (true)`.
  - `audit_events_select` (`agentcloud_app`): currently allows **any** `is_active_workspace_member(workspace_id)` (noted as needing tightening to `owner`/`admin` when audit viewing endpoint is built).
  - `record_auth_audit_event()` (`20261214_0006`): enforces 9 auth events with `workspace_id = NULL` — **not** modified or weakened.
- **Design correction:** All 7 workspace mutations (`create`, `update`, `archive`, `add`, `role_change`, `revoke`, `transfer_ownership`) write their mandatory audit event **unconditionally inside the `SECURITY DEFINER` function** via `audit_events_definer_insert` (no `emit_audit` bypass; fails closed on DB/trigger error). Separated `denied` events: member `403` denials never turn denial into success; non-member `404` denials must **not** write target `workspace_id` rows into another tenant's audit log. Defined strict per-event `metadata_sanitized` schemas (1024-byte cap, exact keys, zero PII/secrets).
- **Documentation location:** `00` §2.2; `01` §4.1–§4.3.
- **Proposed acceptance test:** `02` Matrix **#2** & **#12** (including `SQLSTATE 53300` trigger rollback on all mutations & direct SQL invocation).
- **Remaining decision:** None beyond `WD-03`.

### WR-A05 — Verified User Lookup & Privacy (High)
- **Original finding:** API mentioned "email or ID" while proposed DB function accepted email only; lacked anti-enumeration, minimal response, suspended vs revoked handling, and consent-risk disclosure.
- **Actual existing source / schema evidence:** `20261211_0001` line 63 provides unique functional index `uq_users_email_lower` on `lower(email)`. `ck_memberships_status` allows `'active'`, `'suspended'`, `'revoked'`.
- **Design correction:** Reconciled to **exact-match normalized email only** (`lower(btrim(email))`, no `LIKE`, no directory search). Uniform `404` (`TARGET_USER_NOT_ELIGIBLE`) for missing/unverified/suspended/deleted emails. Active duplicate → `409`; `suspended` membership → `409` (not silently reactivated); `revoked` membership → reactivated with `reactivated=true` audit. Minimized returned fields (omitting raw provider identifiers; `email` restricted to `owner`/`admin`). Flagged immediate activation without target-user consent as new decision **`WD-07`**.
- **Documentation location:** `01` §5, §6.8; `02` §1 (`WD-07`).
- **Proposed acceptance test:** `02` Matrix **#10**.
- **Remaining decision:** `WD-04` (recommended) and **`WD-07`** (open — needs Founder decision).

### WR-A06 — `SECURITY DEFINER` Hardening (Critical)
- **Original finding:** Must verify actual `agentcloud_security_definer` privileges and `FORCE RLS` compatibility, document full hardening per function, and test direct SQL invocation.
- **Actual existing source / schema evidence (corrected from prior Blueprint!):** Live PG16 inspection on `agentcloud_dev` at `20261214_0006` confirmed:
  - `agentcloud_security_definer`: `rolsuper=False, rolcanlogin=False, rolbypassrls=False` (does **NOT** bypass `FORCE RLS`).
  - `agentcloud_app` currently holds column-level **`UPDATE (fy_start_month, locale, name, timezone, updated_at)`** on `public.workspaces` (`20261211_0002` line 38; policy `workspaces_owner_update`). Prior PR #23 Blueprint inaccurately said "`SELECT` only".
  - `agentcloud_security_definer` currently holds **`SELECT, INSERT` only** on `workspaces` and `workspace_memberships` (no `UPDATE` grant and no `UPDATE` RLS policy).
- **Design correction:** Updated `00` §2.2 to reflect actual grants accurately. In proposed `20261214_0007` (`01` §7.1–§7.2): revoke direct `agentcloud_app` `UPDATE (...)` on `workspaces` & drop `workspaces_owner_update` to close unaudited bypass; grant minimal column-level `UPDATE` + `app.current_workspace_id`-scoped `FOR UPDATE` RLS policies to `agentcloud_security_definer`; pin `search_path = pg_catalog, public, pg_temp`, fully qualified references, `PUBLIC=False`/`agentcloud_auth_sync=False`/`agentcloud_app=True`, actor from `app.current_user_id` only, and internal AuthZ checks.
- **Documentation location:** `00` §2.1–§2.2; `01` §7.1–§7.2.
- **Proposed acceptance test:** `02` Matrix **#11** & **#16** (direct SQL calls as `agentcloud_app` and wrong roles).
- **Remaining decision:** `WD-03` (recommended Option A, pending Founder approval).

### WR-A07 — Eligible Owner Protection & Account Lifecycle (High)
- **Original finding:** Counting active owner memberships alone ignores suspended/deleted/unverified `public.users` rows; orphaned-workspace risk must be documented.
- **Actual existing source / schema evidence:** `is_active_workspace_owner()` (`20261211_0002` lines 138–153) already requires `u.status='active' AND u.email_verified=true AND m.status='active' AND m.role='owner' AND w.status='active'`. `workspaces.created_by_user_id` uses `ON DELETE RESTRICT`; `workspace_memberships.user_id` uses `ON DELETE CASCADE`. `upsert_identity_user()` never reactivates `suspended`/`deleted` accounts (`SR-07`).
- **Design correction:** Defined **Eligible Owner** using `(w, m, u)` predicate matching `is_active_workspace_owner()`. Documented that tenant APIs expose no hard user deletion and documented the residual `ORPHANED-WORKSPACE` risk if an operator suspends/deletes the sole owner externally (fail closed `404`/`403`, never auto-promote). Deferred enterprise recovery pending **`WD-08`**.
- **Documentation location:** `01` §2.3; `02` §1 (`WD-08`).
- **Proposed acceptance test:** `02` Matrix **#7** & **#8**.
- **Remaining decision:** **`WD-08`** (open — needs Founder decision).

### WR-A08 — API Contracts & Security Test Completeness (High)
- **Original finding:** Endpoint table lacked request/response schemas, validation, pagination, ordering, unknown-field rejection, idempotency, error contracts, and audit-viewing status. Test matrix missed several scenarios and did not distinguish unit/PG16/API test types.
- **Actual existing source / schema evidence:** Verified existing routes under `backend/app/api/v1/` contain only `auth.py` (no workspace routes yet).
- **Design correction:** Completed §6.1–§6.10 in `01` with full schemas, length/regex limits, `extra="forbid"`, deterministic ordering (`created_at ASC, id ASC`), pagination bounds (`1..100`), error envelopes, idempotency/duplicate semantics, DB function mapping, and audit requirements. Explicitly deferred `GET /api/v1/workspaces/{workspace_id}/audit-events` (noting `audit_events_select` RLS must be tightened to `owner`/`admin` when built). Expanded `02` §2 to **17 acceptance scenarios** labeled by test type (`Unit`, `PG16`, `API`) and separated recommended vs approved decisions in `02` §1.
- **Documentation location:** `01` §6.1–§6.10; `02` §1–§2.
- **Proposed acceptance test:** `02` Matrix **#1–#17**.
- **Remaining decision:** None.

---

## Verification Boundary Statement

This revision updates **documentation only**. No migrations were created or executed, no application code or database objects/privileges/policies were modified, no dependencies were installed, PR #23 remains draft and unmerged, and Phase 3B.3B has **not** commenced.
