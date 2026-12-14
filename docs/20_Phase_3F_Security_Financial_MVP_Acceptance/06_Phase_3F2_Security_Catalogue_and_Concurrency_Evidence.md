# Phase 3F.2 — Security Catalogue and Concurrency Evidence

## 1. Unified Final Authorization Snapshot (`DI-P01`)
`backend/app/cfo/service.py` now enforces:
- Mandatory non-empty 3-tuple `session_ref: tuple[str, str, str]` (removed optional `None` bypass).
- Single PostgreSQL statement for post-calculation authorization:
  ```sql
  SELECT s.session_id,
         public.is_active_entitled_cfo_reader(:wid) AS entitled
    FROM public.resolve_active_session(:p, :s, :sid) AS s
  ```
- Fails closed with `401` on inactive/revoked session and `403`/`404` on revoked entitlement/workspace.

## 2. Full PostgreSQL Security Catalogue Equality (`FI-P02`, `PI-R02`)
`test_fi_p02_pi_r02_exact_catalogue_roundtrip_and_direct_db_invariants` compares across `20261214_0009 → 20261214_0008 → 20261214_0009`:
- Tables, ownership, `relrowsecurity`, `relforcerowsecurity`
- All `pg_policies` definitions
- Table & grantee privileges (`information_schema.role_table_grants`)
- Function ownership, `prosecdef`, `proconfig`, and `EXECUTE` privileges for `agentcloud_app`, `agentcloud_auth_sync`, `agentcloud_entitlement_ops`, and `public`
- Triggers (`information_schema.triggers`)

Exact equality asserted (`restored_0009 == baseline_0009`).

## 3. Direct Database Invariant & Trust Boundary (`FI-P02`, `WR-B03`)
- Direct `record_financial_upload()` call with mismatched totals rejected with `DBAPIError` and rolled back.
- **Preserved `WR-B03` limitation:** Custom PostgreSQL GUC-based tenant identity (`set_transaction_tenant_context`) is **not** tamper-proof against a compromised trusted application DB credential or arbitrary SQL execution. It protects against accidental cross-tenant queries and untrusted HTTP input.
