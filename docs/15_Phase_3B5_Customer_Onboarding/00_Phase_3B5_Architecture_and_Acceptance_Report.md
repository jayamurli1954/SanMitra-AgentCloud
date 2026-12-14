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

## 3. `ED-F03` Residual Provisioning Acceptance Closure

All residual provisioning tests from Phase 3B.4 review are included in `backend/tests/test_customer_onboarding_3b5.py`:
- **Grant audit-failure rollback (`SQLSTATE 53300`):** Verified zero entitlement row persisted when `public.audit_events` trigger raises during `ops_grant_agent_entitlement()`.
- **Concurrent `grant`/`grant` race:** Serialized under `workspaces FOR UPDATE`; exactly 1 succeeds and 1 receives `23505` (`ENTITLEMENT_ALREADY_ACTIVE`).
- **Explicit `indefinite=True` & `db_session_user`:** Verified `valid_until IS NULL`, `indefinite=True`, and `db_session_user='agentcloud_entitlement_ops'` recorded authentically (`actor_type='platform_admin'`, `actor_user_id=NULL`).
- **Exact `0008` ↔ `0007` catalogue restoration:** Verified `reupgraded_0008 == upgraded_0008` across functions, policies, and table grants.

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
