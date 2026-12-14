# Phase 3B.6 — Platform Integration Assessment & Phase 3C Financial Ingestion Handover

**Status:** Draft PR — Pending Independent Review & Founder Merge Authorization *(Platform Foundation Complete!)*  
**Branch:** `phase3b6/platform-integration`  
**Merged Phase 3B.5 Baseline (`main`):** `5089287afec6eee719577907069a072c96cc288d` (PR #26)  
**Database Revision:** `20261214_0008` (**zero new migrations, zero new tables, zero new roles, zero new dependencies**)  
**Date:** 14 December 2026  
**Additional Expenditure:** **₹0 / $0**

---

## 1. Platform Foundation Closure Summary

All Phase 3B platform components are integrated, verified end-to-end against real PostgreSQL 16 (`FORCE RLS` across 6 tables), and ready to support **Phase 3C (Secure Financial Ingestion)**:

| Component | Status | Key Artifact |
|---|---|---|
| Core schema & `FORCE RLS` (3B.1) | Merged | `20261211_0001`–`0002` |
| Auth, sessions & audit (3B.2A–F) | Merged | `20261214_0003`–`0006`, `/api/v1/auth/*` |
| Workspace management & RBAC (3B.3A–C) | Merged | `20261214_0007`, `/api/v1/workspaces/*` |
| Agent catalogue, entitlements & operator CLI (3B.4) | Merged | `20261214_0008`, `/api/v1/agents`, `operator_cli.py` |
| Customer onboarding (3B.5) | Merged | `/api/v1/onboarding/*` (`ON-R01`/`ON-R02` resolved) |
| Integrated E2E platform & partial `ED-F03`/`ON-R03` tests (3B.6) | **Draft PR #27** | `test_platform_integration_3b6.py` |

---

## 2. Frontend Shell Integration Contracts

Existing React/Vite frontend (`frontend/`) can integrate directly using:
1. `POST /api/v1/auth/session` + `GET /api/v1/auth/me` + `POST /api/v1/auth/logout` (Bearer JWT).
2. `GET /api/v1/onboarding/status` → route customer to Workspace Setup (`workspace_required`), Pending Activation (`pending_entitlement`), or Ready (`ready_for_agent_setup`; keep CFO run button disabled while `cfo_execution_engine_available === false`).
3. `POST /api/v1/onboarding/workspace` (idempotent `201` create / `200` retry).
4. `/api/v1/workspaces/*` for settings, members, archival (`confirm=true`), and ownership transfer.
5. `GET /api/v1/agents` & `GET /api/v1/workspaces/{workspace_id}/agents`.

---

## 3. Phase 3C Technical Handover — Secure Financial Ingestion

Every future Phase 3C financial ingestion endpoint MUST reuse:
- `Depends(require_entitled_agent("cfo_agent", allowed_roles=EXECUTION_ALLOWED_ROLES))`:
  - **First (authentication layer):** Verified JWT signature/claims and active-session validation (`auth_sessions`) precede the database authorization query. (Do **not** describe JWT/session authentication as executing inside the single PostgreSQL statement below.)
  - **Second (database authorization snapshot):** A consistent single-statement PostgreSQL snapshot verifies active/verified user + active workspace + active membership + role (`owner`/`admin`/`analyst`) + active `cfo_agent` catalogue + valid `trial`/`active` entitlement.
- `get_authenticated_db_session()` (`agentcloud_app` role, `FORCE RLS`, transaction-local `app.current_user_id` & `app.current_workspace_id`).
- Mandatory same-transaction `public.audit_events` persistence inside `SECURITY DEFINER` mutation functions (fail-closed rollback on `SQLSTATE 53300`).
- **Original Mandatory Phase 2 Financial Gates (`C-01`–`C-06`):**
  - **`C-01`:** Missing due dates classified separately as `Due Date Unknown`, excluded from confirmed overdue totals and confirmed aging buckets, and separately counted/valued.
  - **`C-02`:** Missing control totals disclosed as unavailable/not independently reconciled; reconciliation mismatches block affected reports.
  - **`C-03`:** Credit notes, advances, and overpayments correctly modeled or explicitly rejected with actionable errors (never silently discarded or netted).
  - **`C-04`:** Production-safe XLSX ingestion (signature/type checks, compressed/decompressed ZIP/XML resource limits, sheet/row/cell/formula/external-link policy, safe errors, timeouts, cleanup).
  - **`C-05`:** Correct corrupted characters (mojibake) in Business Brief output without rewriting historical PoC calculations (carried into Phase 3D/3E).
  - **`C-06`:** Synthetic PoC validation (`21/21` Phase 2 tests) is **not** production financial validation and must never be represented as such.
- **Additional Engineering Controls (supplementing `C-01`–`C-06`):**
  - Deterministic `Decimal` arithmetic (no binary floating-point) and source lineage; AI must not invent, calculate, or alter financial figures.
  - Explicit multi-tenant boundary tests before claiming tenant isolation.
  - Mandatory audit persistence and safe error handling (no financial payloads or secrets in logs).

---

## 4. Remaining Production & Supplementary Acceptance Gates (Preserved Open)

- **`PI-R01` (Supplementary concurrency acceptance — Phase 3F / before commercial provisioning):**
  - Both `grant`/`revoke` serialization orders deterministically tested.
  - Exact final entitlement state and audit assertions across races.
  - Concurrent entitlement revocation versus authorization check.
  - Concurrent membership revocation versus authorization check.
- **`PI-R02` (Supplementary migration verification — before commercial provisioning):**
  - Catalogue comparison snapshot must include dedicated operator function `EXECUTE` privileges (currently omitted despite earlier summary wording).
  - Relevant role membership and effective privileges.
  - Comparison against an independently established original `20261214_0007` baseline (not captured only after an initial downgrade).
  - Exact affected security catalogue restoration and exact audit-failure `SQLSTATE`/reason assertions.
- **`ED-F03` / `ON-R03` status correction:** Partially covered (not exhaustively closed); remaining items are tracked under `PI-R01` and `PI-R02`.
- `WD-07` in-app membership consent (mandatory before open public signup).
- `WD-08` orphaned-workspace support runbook.
- `WR-B03` trusted DB runtime credential boundary.
- `WR-D01` reverse-order revocation/archival/suspension races & exhaustive race audit assertions (supplementary regression).
- `WR-D02` full mid-stream ASGI client-disconnect cancellation (Phase 3F).
- `ED-F01` individually attributable operator credentials (mandatory before multi-operator deployment).
- `IS-03`–`IS-05`, `SR-07`, live Supabase Auth/hook/freshness, SMTP, production secrets/deploy/rollback, deletion/anonymization policy, and `C-01`–`C-06`.

---

## 5. Status & Next Step

Phase 3B.6 closure documentation updated for `PI-R01`–`PI-R03` and ready for Founder-authorized merge of **PR #27** (`phase3b6/platform-integration`), followed by **Phase 3C — Secure Financial Ingestion** (`phase3c/secure-financial-ingestion`).
