# Phase 3B.2E Request Security and Audit Acceptance Report

**Status:** **Draft PR Updated with Final Security Corrections — Awaiting Independent Review & Linux CI**  
**Revision:** `20261214_0005` (revises `20261214_0004` → `20261214_0003`)  
**Date:** 14 December 2026  
**Additional Expenditure:** **₹0 / $0**

---

## 1. Real-PostgreSQL Bug Caught & Fixed During Implementation

When first executing `public.record_auth_audit_event()` on PostgreSQL 16, `INSERT ... RETURNING id` raised `InsufficientPrivilege` because `agentcloud_security_definer` intentionally holds `INSERT` only (**not `SELECT`**) on `public.audit_events` (`20261211_0002:54`).

**Least-privilege fix:** Generated `v_audit_id := pg_catalog.gen_random_uuid()` inside PL/pgSQL and inserted with explicit `id`, eliminating `RETURNING` and avoiding any `SELECT` privilege expansion.

---

## 2. Controlled Migration & Preflight Evidence (`PREFLIGHT_OK`)

- `agentcloud_test`: `upgrade 20261214_0004 -> 20261214_0005` → `downgrade 20261214_0004` → `upgrade 20261214_0005`: **PASS**
- `agentcloud_dev`: `upgrade 20261214_0004 -> 20261214_0005` (after test acceptance): **PASS**
- Standalone preflight output:
```text
dev_migrator: alembic=20261214_0005 force_rls_tables=6
test_migrator: alembic=20261214_0005 force_rls_tables=6
dev_runtime: role=agentcloud_app super=False bypassrls=False checker=OK
test_app: role=agentcloud_app super=False bypassrls=False checker=OK
test_auth_sync: role=agentcloud_auth_sync super=False bypassrls=False checker=OK
PREFLIGHT_OK
```

---

## 3. Acceptance Controls Verified

- **Audit allowlist & append-only (`test_auth_audit_allowlist_privileges_and_append_only_e01`):** Valid user & system events persist with `workspace_id = NULL`; arbitrary `auth.*` event, invalid actor/user combo, disallowed metadata key (`jwt`), and oversized metadata fail with `DataError` / `SQLSTATE 22023`; `PUBLIC` & `agentcloud_auth_sync` denied; `UPDATE`/`DELETE`/`TRUNCATE` denied for `agentcloud_app`.
- **Atomic `logout-all` (`test_atomic_logout_all_and_legacy_overload_absent_e02`):** Single 5-arg overload confirmed in `pg_proc` (legacy 3-arg gone); missing/revoked/wrong-owner/expired initiating sessions rejected; stale token cannot invalidate newer legitimate session; provider global logout failure preserves local revocation.
- **HTTP E2E & connection-pool isolation (`test_auth_api_e2e_and_pool_isolation`):** All 4 `/api/v1/auth/*` endpoints verified end-to-end on `pool_size=1`; User A → User B zero leakage; `409` email collision; zero raw tokens in responses; `id(conn.connection.dbapi_connection)` identical across rollback with `app.current_user_id` confirmed `NULL`.
- **Final security corrections (`FE-01`–`FE-06`):** Recorded in `26_Phase_3B2E_Final_Security_Acceptance_Report.md` (forward migration `20261214_0005` strict SQL audit validation, atomic same-transaction session registration + mandatory audit insert with zero-row rollback proof, revocation-first semantics, `95/95` backend + `21/21` Phase 2 = `116/116` total).
- **Preserved deferred gates (not production readiness):** Live Supabase Auth & Custom Access Token Hook verification, authoritative email-verification freshness, `IS-05` data residency, physical user deletion/anonymisation policy, workspace RBAC (**Phase 3B.3**), production secret management, and **Phase 3B.2F** authentication security acceptance.
