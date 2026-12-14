# Phase 3B.5 — Customer Onboarding Architecture & Acceptance Report

**Status:** Draft PR — Pending Independent Review & Founder Merge Authorization  
**Branch:** `phase3b5/customer-onboarding`  
**Merged Phase 3B.4 Baseline (`main`):** `c889bd8b1a96898ed686e169b049bdfa0d9169cc` (PR #25)  
**Database Revision:** `20261214_0008` (**zero new migrations, zero new tables, zero new roles**)  
**Date:** 14 December 2026  
**Additional Expenditure:** **₹0 / $0** (zero new dependencies)

---

## 1. Reuse-First Design & State Machine

Onboarding state is **derived dynamically from existing authoritative PostgreSQL tables** (`public.users`, `public.workspaces`, `public.workspace_memberships`, `public.agent_catalogue`, `public.agent_entitlements`). No separate onboarding state table is required.

| Stage | Condition | Meaning |
|---|---|---|
| `workspace_required` | Zero active memberships in active workspaces | Verified customer must create (or be added to) a business workspace |
| `pending_entitlement` | ≥1 active workspace, zero active/trial entitled agents | Workspace initialized; awaiting operator-approved trial/commercial activation (`ED-01`) |
| `ready_for_agent_setup` | ≥1 active workspace with ≥1 active/trial entitled agent | Commercial access active; `cfo_execution_engine_available: false` until Phase 3D/3E |

---

## 2. API Contracts (`/api/v1/onboarding`)

| Method & Path | AuthZ | Behaviour |
|---|---|---|
| `GET /api/v1/onboarding/status` | Active verified user | Returns derived `stage`, `has_active_workspace`, `has_entitled_agent`, `onboarding_complete`, `cfo_execution_engine_available: false`, and active workspace list with per-agent entitlement & role flags. |
| `POST /api/v1/onboarding/workspace` | Active verified user | **Idempotent:** returns `200` (`created=false`) if caller already belongs to an active workspace with the same `slug`; creates atomically via `create_workspace_with_owner()` with `201` (`created=true`) otherwise; returns `409` if another tenant owns `slug`. **Never** auto-grants entitlements. |

---

## 3. `ED-F03` & `ON-R01`–`ON-R03` Dispositions

- **`ON-R01` (Concurrent Onboarding Idempotency — Resolved):** `create_or_resume_onboarding_workspace()` wraps `create_workspace_with_owner()` in a savepoint (`begin_nested()`). On `SQLSTATE 23505`, it re-checks authorized workspaces for `slug`: same-user concurrent retry returns `200` (`created=false`) without altering settings; cross-tenant slug still fails `409 Conflict`.
- **`ON-R02` (Onboarding Discovery Consistency — Resolved):** `get_onboarding_status()` skips workspaces that return `404` during discovery instead of failing the full status response. Status is explicitly informational (not an execution authorization boundary).
- **`ON-R03` (`ED-F03` Coverage Accuracy):**
  - *Completed in 3B.5:* Grant audit-failure rollback (`SQLSTATE 53300`), revoke audit-failure rollback (3B.4), concurrent `grant`/`grant` race (`23505`), explicit `indefinite=True`, `db_session_user` attribution, `0008` re-upgrade equality.
  - *Carried forward to Phase 3B.6:* Concurrent `grant`/`revoke` serialization, concurrent entitlement/membership revocation vs authZ checks, and exact original `0007` catalogue restoration (incl. `column_privileges`, `ops_*` `EXECUTE`, `schema_privs`, `role_attrs`). Commercial provisioning remains restricted to dev/test until Phase 3B.6 passes.

---

## 4. Test Traceability (`backend/tests/test_customer_onboarding_3b5.py`)

| Test Function | Covers |
|---|---|
| `test_onboarding_end_to_end_idempotency_and_entitlement_states` | `401` unauth, `workspace_required` → `201` `pending_entitlement` → `200` idempotent retry → `409` cross-tenant slug → `ready_for_agent_setup` → archive hides workspace (`can_execute=False` throughout). |
| `test_edf03_exact_migration_0008_catalogue_restoration` | Exact catalogue comparison across `0008` → `0007` → `0008`. |
| `test_edf03_grant_audit_rollback_indefinite_and_concurrency` | Live `agentcloud_entitlement_ops` (`CI`): `53300` grant rollback, concurrent `grant`/`grant` (`23505`), `indefinite=True` + `db_session_user` audit. |

---

## 5. Preserved Gates & Limitations
- `WD-07` in-app membership consent (required before open public signup), `WD-08`, `WR-B03`, `WR-D01` reverse-order races, `WR-D02` ASGI disconnect, `ED-F01` individual operator credentials before multi-operator deployment, `IS-03`–`IS-05`, live Supabase Auth/SMTP/prod gates, and `C-01`–`C-06` remain open.
- Zero billing, payment gateway, CFO execution engine, or Legal AI implemented.
