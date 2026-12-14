# Phase 3F.2 — Security Catalogue and Concurrency Evidence (Revised)

## 1. Critical `DI-P01` Security Fix (`backend/app/cfo/service.py`)
`resolve_active_session()` returns session metadata **including revoked sessions** so callers can inspect state. During `SF-F04`, `test_sf_f04_di_p01_real_revocation_and_wr_d01_races` caught that `_revalidate_delivery_authz()` checked only `if row is None`.

**Fix applied:** Single PostgreSQL statement now returns and **explicitly enforces**:
- `row is not None`
- `row["user_id"] == user_id`
- `row["session_status"] == "active"`
- `row["user_status"] == "active"`
- `bool(row["email_verified"]) is True`
- `row["expires_at"] > row["db_now"]`
- `row["session_revoked_after"] is None or row["authenticated_at"] > row["session_revoked_after"]`
- `bool(row["entitled"]) is True`

## 2. Full Security Catalogue (`SF-F02`)
`_capture_full_security_catalogue()` explicitly captures: roles, role memberships, schema ACLs, table ownership & RLS/FORCE RLS, table ACLs, **column ACLs**, **`PUBLIC` (`grantee = 0`)** via `aclexplode()`, policies, function ownership/`prosecdef`/`proconfig`/ACLs, effective `EXECUTE`, triggers, constraints, and default ACLs.

Verified unconditionally by:
- `test_sf_f01a_refused_downgrade_with_accepted_upload_leaves_state_unchanged` (`SQLSTATE 2BP01`, revision stays `20261214_0009`, rows & catalogue unchanged)
- `test_sf_f01b_independent_0008_baseline_roundtrip` (`0008 → 0009 → 0008 → 0009` exact equality)

## 3. Migration `20261214_0010` — Finite Monetary Integrity (`FI-P02-NAN` / `FI-P02-PREC`) — **Verified and closed**
- Added 13 explicitly named `CHECK (... <> 'NaN'::numeric)` constraints across `financial_uploads` (10) and `financial_snapshot_items` (3), plus pre-migration read-only `NaN` preflight (`SQLSTATE 22023`, `EXISTING_NONFINITE_MONETARY_DATA`).
- Hardened `public.record_financial_upload()` with strict pre-conversion regex validation (`^[0-9]+(\.[0-9]{1,2})?$`) rejecting `NaN`, `Infinity`, `-Infinity`, `1.234`, `1e5`, negatives, non-numeric strings, and invalid JSON types before casting to `numeric(18,2)`.
- Verified by `backend/tests/test_migration_0010_and_final_3f2.py`:
  - `test_0010_roundtrip_and_exact_catalogue_equality` (`0009 → 0010 → 0009 → 0010`, explicit `PUBLIC` absence asserted)
  - `test_0010_authorized_direct_persistence_nan_prec_and_boundaries` (valid `0.00`/`0.01`/`9999999999999999.99`/`NULL` succeed; 11 invalid values fail with `22023`/`22003`; all 4 table counts unchanged)
  - `test_0010_all_13_monetary_column_check_constraints_reject_nan` (all 13 constraints verified in `pg_constraint` and `23514` `CheckViolation`)
  - `test_0010_invalid_existing_nan_refuses_upgrade_safely` (real `NaN` row seeded under `0009` refuses upgrade to `0010` with `22023`, leaves revision at `0009`)
  - `test_di_p01_revocation_during_report_calculation` (session revoked mid-calculation on separate DB connection → `401` on both Intelligence and Business Brief)
  - `test_pi_r01_grant_first_then_revoke_reverse_order` (live in Linux CI: grant holds lock first, revoke waits, final state `revoked`)

## 4. Trust Boundary (`WR-B03`)
Custom PostgreSQL GUC identity (`set_transaction_tenant_context`) is **not** tamper-proof against a compromised trusted application DB credential or arbitrary SQL execution.
