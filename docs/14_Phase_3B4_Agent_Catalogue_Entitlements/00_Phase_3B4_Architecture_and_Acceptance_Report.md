# Phase 3B.4 — Agent Catalogue and Workspace Entitlements Architecture & Reuse Assessment

**Status:** Draft PR — Pending Independent Review & Founder Merge Authorization  
**Branch:** `phase3b4/agent-catalogue-entitlements`  
**Merged Phase 3B.3 Baseline (`main`):** `09d1557139b8602ca388bde750d170e20b8fb17f` (PR #24)  
**Database Revision:** `20261214_0008` (`agentcloud_dev` & `agentcloud_test`)  
**Date:** 14 December 2026  
**Additional Expenditure:** **₹0 / $0** (zero new dependencies, zero new tables)

---

## 1. Reuse-First Inventory (Verified Live PG16 at `20261214_0007`)

| Existing Asset | State | Reused As-Is? |
|---|---|---|
| `public.agent_catalogue` | `id`, `agent_key` (unique), `display_name`, `description`, `status IN ('active','coming_soon','deprecated')`, `is_default_enabled`. Seeded row: **`cfo_agent`** (`status='active'`, `is_default_enabled=false`). `agentcloud_app`: **`SELECT` only**. | **Yes** |
| `public.agent_entitlements` | `workspace_id` (`ON DELETE CASCADE`), `agent_id` (`ON DELETE RESTRICT`), `status IN ('trial','active','expired','suspended','revoked')`, `grant_source IN ('pilot_manual','dev_seed','future_billing')`, `valid_from`, `valid_until` (`> valid_from`), `limits_json`, `granted_by_actor`, `uq_agent_entitlements_active`. **`FORCE RLS`**, `entitlements_tenant_select` (`is_active_workspace_member(workspace_id)`). `agentcloud_app`: **`SELECT` only**. | **Yes** |
| `set_transaction_tenant_context()`, `get_authenticated_db_session()` | Verified JWT + active session + transaction-local `app.current_user_id` & `app.current_workspace_id`. | **Yes** |

---

## 2. Architecture & API Contracts

### 2.1 Implemented Read-Only Discovery Endpoints
| Method & Path | AuthZ | Purpose |
|---|---|---|
| `GET /api/v1/agents` | Verified active user | Safe catalogue listing (`cfo_agent` explicitly reports `execution_engine_available: false`; does **not** claim CFO engine is live). |
| `GET /api/v1/workspaces/{workspace_id}/agents` | Active `viewer`+ member | Lists agents with workspace-specific `entitled`, `entitlement_status`, `valid_from`, `valid_until`, `can_execute`, `can_view_reports`, and `execution_engine_available: false` (`404` for inaccessible/archived workspace). |

### 2.2 Reusable Server-Side Guard (`require_entitled_agent()`)
Located in `backend/app/entitlements/service.py`. Enforces all **7 fail-closed checks** in sequence before any future agent route executes:
1. Verified authenticated identity (JWT + active session).
2. Active, email-verified `public.users` account.
3. Active `public.workspaces` row (`status='active'`).
4. Active `public.workspace_memberships` row (`status='active'`).
5. Authorized workspace role (`EXECUTION_ALLOWED_ROLES = owner/admin/analyst`; `REPORT_VIEW_ALLOWED_ROLES = owner/admin/analyst/viewer`).
6. Eligible `public.agent_catalogue` status (`status='active'`).
7. Valid `public.agent_entitlements` row under `FORCE RLS` (`status IN ('trial','active') AND valid_from <= now() AND (valid_until IS NULL OR valid_until > now())`).

### 2.3 Permission Matrix & Trusted Operator Provisioning Boundary (`ED-01` Approved)

| Action | `owner` | `admin` | `analyst` | `viewer` | `agentcloud_entitlement_ops` |
|---|---|---|---|---|---|
| Discover catalogue (`GET /api/v1/agents`) | ✓ | ✓ | ✓ | ✓ | — |
| View workspace entitlements (`GET .../agents`) | ✓ | ✓ | ✓ | ✓ | `ops_list_workspace_entitlements()` |
| Execute entitled agent *(via `require_entitled_agent`)* | ✓ | ✓ | ✓ | — | — |
| View entitled agent reports *(via `require_entitled_agent`)* | ✓ | ✓ | ✓ | ✓ | — |
| Grant / revoke commercial entitlements | **Denied** | **Denied** | **Denied** | **Denied** | `ops_grant` / `ops_revoke` (CLI only) |

### 2.4 Operator CLI Usage & Security Runbook (`ED-01`)
```bash
# Outside FastAPI runtime, using dedicated least-privilege agentcloud_entitlement_ops URL:
export ENTITLEMENTS_OPS_DATABASE_URL="postgresql+psycopg://agentcloud_entitlement_ops:***@host:5432/db"
python -m app.entitlements.operator_cli list --workspace-id <UUID>
python -m app.entitlements.operator_cli grant --workspace-id <UUID> --agent-key cfo_agent --status trial --operator op:founder --valid-until 2027-01-14T00:00:00Z --commercial-ref PILOT-001
python -m app.entitlements.operator_cli revoke --workspace-id <UUID> --agent-key cfo_agent --operator op:founder --reason trial_ended
```
- **Authentic audit (`ED-F01`):** Every grant/revoke writes a mandatory same-transaction `public.audit_events` row with `actor_type = 'platform_admin'`, `actor_user_id = NULL`, **`db_session_user` (`pg_catalog.session_user`)**, declared `operator_actor` (note: self-declared label — single founder-controlled operator credential for pilot; individual credentials required before multi-operator deployment), `agent_key`, `previous_status`, `new_status`, `valid_from`, `valid_until`, `indefinite`, and optional `commercial_ref`/`reason`. Failure (`SQLSTATE 53300`) rolls back atomically.
- **Indefinite commercial safeguard (`ED-F02`):** `ops_grant_agent_entitlement()` enforces `p_indefinite boolean DEFAULT false` at the DB boundary — omitting `valid_until` raises `EXPIRY_OR_INDEFINITE_REQUIRED`; supplying both raises `CONFLICTING_EXPIRY_AND_INDEFINITE`; trials always require `valid_until` (`TRIAL_EXPIRY_REQUIRED`).
- **Residual acceptance (`ED-F03`):** Grant audit-failure rollback, concurrent grant/grant & grant/revoke races, concurrent entitlement/membership checks, and exact `0008` catalogue restoration are carried into the Phase 3B.5 acceptance suite. Commercial customer provisioning remains gated until they pass.
- **Least privilege:** `PUBLIC`, `agentcloud_app`, `agentcloud_auth_sync`, and un-elevated `agentcloud_migrator` hold **zero `EXECUTE`** on all 3 `ops_*` functions.

---

## 3. Decision Register & Review Dispositions (`ED-01`, `ED-R01`–`ED-R03`)

| ID | Decision / Finding | Disposition | Status |
|---|---|---|---|
| **ED-01** | Trusted entitlement-provisioning boundary | Operator-controlled CLI via dedicated `agentcloud_entitlement_ops` role + 3 `SECURITY DEFINER` functions in `20261214_0008` (no customer-facing grant/revoke API, no billing platform) | **Approved & Implemented** |
| **ED-02** | No execution-engine misrepresentation | `cfo_agent` returns `execution_engine_available: false` until Phase 3D/3E | **Implemented** |
| **ED-R01** | Authorization vs operational availability | Added `execution_permitted`; `can_execute = execution_permitted and execution_engine_available` (strictly `False` while engine unavailable) | **Resolved** |
| **ED-R02** | Concurrent authorization consistency | `check_workspace_agent_access()` consolidated into **one single SQL statement snapshot** under `READ COMMITTED`; fresh check required at every future CFO execution / sensitive data boundary | **Resolved** |
| **ED-R03** | Audited entitlement provisioning | Implemented `ops_grant_agent_entitlement()` & `ops_revoke_agent_entitlement()` with mandatory same-tx `platform_admin` audit and rollback | **Resolved** |

---

## 4. Test Traceability & Verification

File: `backend/tests/test_agent_catalogue_entitlements_3b4.py`
- `test_catalogue_discovery_and_workspace_entitlement_matrix`: `401` unauth, catalogue metadata (`execution_engine_available=False`), unentitled `403`, active entitlement role split (`analyst` execute+view vs `viewer` view-only), cross-tenant isolation (`404` outsider / `403` unentitled B), revoked entitlement immediate `403`.
- `test_entitlement_lifecycle_windows_inactive_agent_and_direct_sql_denial`: `coming_soon` agent denied `403`, expired window denied `403`, direct SQL `INSERT`/`UPDATE`/`DELETE` denied (`ProgrammingError`), duplicate active/trial blocked (`IntegrityError` via `uq_agent_entitlements_active`), archived workspace denied `404`.

---

## 5. Remaining Limitations & Preserved Gates
- Provisioning API & entitlement audit mutation functions remain deferred pending **`ED-01`** Founder approval.
- Billing, payment gateway, usage invoicing, marketplace, and CFO execution engine remain out of scope.
- Phase 3B.3 residual notes preserved: `WR-D01` reverse-order revocation/archival/suspension + exhaustive race audit assertions (supplementary regression), `WR-D02` full ASGI client-disconnect cancellation (Phase 3F), `WD-07`, `WD-08`, `WR-B03`.
- `IS-03`–`IS-05`, live Supabase Auth/SMTP/prod gates, and `C-01`–`C-06` remain open.
