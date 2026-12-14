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

## 3. Known Database Finding (`FI-P02-NAN`)
Under a valid authorized context (`test_sf_f03_authorized_direct_db_financial_invariants`), 5 invalid financial payloads were rejected by DB invariants without auth/entitlement errors (`wrong_ar_total`, `wrong_ar_count`, `wrong_currency`, `blocking_issue_on_accepted`, `wrong_unk_count`).

**Open finding:** PostgreSQL treats `'NaN'::numeric >= 0` as `TRUE`, so a direct DB call with `"cash_and_bank": "NaN"` bypassed `CHECK (cash_and_bank >= 0)`. The Python parser already rejects `NaN`/`Infinity` at the API layer; closing this DB-level gap requires an **approved forward migration** (merged `20261214_0009` was intentionally NOT altered).

## 4. Trust Boundary (`WR-B03`)
Custom PostgreSQL GUC identity (`set_transaction_tenant_context`) is **not** tamper-proof against a compromised trusted application DB credential or arbitrary SQL execution.
