# Proposed Forward Migration `20261214_0010` — Finite Monetary `CHECK` Constraints & Precision Guard (`FI-P02-NAN`)

**Status:** **APPROVED, IMPLEMENTED & VERIFIED** (`backend/migrations/versions/20261214_0010_finite_monetary_checks.py`).  
Merged migration `20261214_0009` was **NOT** modified. Local `agentcloud_dev` and `agentcloud_test` are both upgraded to **`20261214_0010 (head)`** (`9` `FORCE RLS` tables).

---

## 1. Empirical PostgreSQL 16 Findings (`agentcloud_test`)

Direct probe of `CAST(:v AS numeric(18,2))` and `CHECK (>= 0)`:

| Test Input | PostgreSQL 16 Behaviour | `CHECK (>= 0)` | Risk |
|---|---|---|---|
| `'NaN'` | **ACCEPTED** (`NaN`) | **`TRUE`** (Postgres orders `NaN > all numbers`) | **Confirmed DB-level integrity gap (`FI-P02-NAN`)** |
| `'Infinity'` | REJECTED (`22003` `NumericValueOutOfRange`) | — | Safe |
| `'-Infinity'` | REJECTED (`22003` `NumericValueOutOfRange`) | — | Safe |
| `'99999999999999999.99'` | REJECTED (`22003` `NumericValueOutOfRange`) | — | Safe |
| `'1.234'` | Silently rounded to `1.23` | `TRUE` | **Precision gap on direct DB calls (`FI-P02-PREC`)** (Python parser enforces exact 2-dp) |
| `'abc'` | REJECTED (`22P02` `InvalidTextRepresentation`) | — | Safe |

## 2. Affected Tables & Columns
1. **`public.financial_uploads`:** `cash_and_bank`, `income_fytd`, `expense_fytd`, `gst_payable`, `ar_control_total`, `ap_control_total`, `ar_detail_total`, `ap_detail_total`, `ar_due_date_unknown_total`, `ap_due_date_unknown_total`.
2. **`public.financial_snapshot_items`:** `pending_amount`, `original_amount`, `paid_amount`.
3. **`public.record_financial_upload()`:** JSON-string pre-cast validation regex (`^-?[0-9]+(\.[0-9]{1,2})?$`) before casting to `numeric(18,2)` to reject `'NaN'`, `'Infinity'`, `'-Infinity'`, scientific notation, and `> 2` decimal places with `SQLSTATE 22023` (`INVALID_FINANCIAL_INVARIANT`).

## 3. Narrowly Scoped Proposed Change (`20261214_0010`)
- Add `CHECK (<col> IS NULL OR <col> <> 'NaN'::numeric)` (or `CHECK (<col> <> 'NaN'::numeric)` on `NOT NULL` cols) across all 13 monetary columns above.
- Update `public.record_financial_upload()` (preserving owner `agentcloud_security_definer`, `SET search_path`, and exact `EXECUTE` ACLs) to validate every monetary JSON text token against `^-?[0-9]+(\.[0-9]{1,2})?$` before `::numeric(18,2)` casting.
- **No** new tables, roles, columns, or dependencies.

## 4. Compatibility, Rollback & Security Implications
- **Compatibility:** Zero impact on valid finite 2-dp monetary records; existing valid Python-ingested uploads already conform.
- **Rollback (`downgrade()`):** Cleanly drops the added `CHECK` constraints and restores the `20261214_0009` definition of `record_financial_upload()`. No data loss.
- **Security:** Strictly narrows the DB trust boundary against direct SQL / compromised-app-layer injection of `NaN` or silently-rounded monetary values. Preserves all `FORCE RLS` policies and role ACLs.

## 5. Required Acceptance Tests Upon Approval
1. Authorized direct DB calls with `'NaN'`, `'Infinity'`, `'-Infinity'`, `'1.234'`, `'99999999999999999.99'`, `'abc'` all fail with `INVALID_FINANCIAL_INVARIANT` / `22023` / `22P02` / `22003` and leave all 3 financial tables + `audit_events` unchanged.
2. Direct `INSERT` of `'NaN'::numeric` as migrator into every monetary column fails `CHECK` (`23514`).
3. Full security catalogue equality across `0009 → 0010 → 0009 → 0010`.
