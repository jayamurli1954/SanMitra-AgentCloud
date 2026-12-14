# Phase 3C.1 — Reuse Assessment & Financial Data Contract

**Status:** Proposal for Founder Decision Gate (no Phase 3C.2 implementation or dependency installation yet)  
**Branch:** `phase3c/secure-financial-ingestion`  
**Merged Phase 3B.6 Baseline (`main`):** `47c606aad59214dcb76bafb929758b87db7700fb` (PR #27; CI run `49290364982` passed)  
**Database Revision:** `20261214_0008`  
**Date:** 14 December 2026  
**Additional Expenditure:** **₹0 / $0**

---

## 1. Mandatory Reuse Matrix (Read-Only Reference Inspection)

Reference repositories `D:\sanmitra_unified-Next` and `D:\SSDV` were inspected strictly read-only. Zero files in either repository were altered.

| Source File | Existing Capability | Decision | Concrete Adaptation / Gap Found |
|---|---|---|---|
| `D:\sanmitra_unified-Next\app\modules\office_ai\agents\sources\upload.py` (202 lines) | 3-sheet `.xlsx` parser (`Summary`, `Receivables`, `Payables`), sheet/column/summary synonym matching, 20-row header scan, `5 MiB` cap, `build_template_workbook()` | **ADAPT** (contract & alias concepts only) | Line 165 calls `load_workbook(BytesIO(content), read_only=True, data_only=True)` with **no** ZIP magic-byte validation, **no** decompressed-size/zip-bomb check, **no** XML DTD/entity protection, **no** formula/external-link/macro rejection, and **no** `wb.close()` cleanup. No row lineage, no company ID, no currency field, no control totals. |
| `D:\sanmitra_unified-Next\app\modules\office_ai\agents\snapshot.py` (186 lines) | Pure `normalize_snapshot()`, `normalize_open_item()`, `to_decimal()` (Indian commas/₹/Dr/Cr), `to_iso_date()`, `indian_fy_start()` | **ADAPT** (logic carefully fixed) | **Critical `C-03` gap (lines 128–129):** `if outstanding < 0: return None` **silently discards** advances/credit notes/overpayments. **Truncation gap (line 163):** `rows[:MAX_OPEN_ITEMS]` (5,000) silently drops rows without error/warning. `float` accepted in `to_decimal` via `str(value)`. Lacks `company_id`, `currency`, and `source_row`. |
| `D:\sanmitra_unified-Next\app\modules\office_ai\agents\morning_brief.py` (21 KB) | Pure deterministic brief assembler | **DEFER to Phase 3D** | Out of Phase 3C scope; reuse selected deterministic rules only after `C-01`–`C-05` fixes. |
| `D:\sanmitra_unified-Next\app\modules\business\financial_health.py` (17 KB) | Ledger-derived KPIs & chart specs | **DEFER** | Requires 6-month trend and full ledger dashboard not present in snapshot workbook. |
| `D:\sanmitra_unified-Next\app\modules\business\allocation_service.py` (23 KB) | Posted invoice/bill + payment allocation aging | **REFERENCE ONLY** | Coupled to MongoDB collections and posted allocation ledgers; workbook carries already-open balances. |
| `D:\sanmitra_unified-Next\app\modules\office_ai\agents_router.py` / `runtime.py` / `store.py` | Feature-gated FastAPI routes, Mongo store | **REJECT** | Coupled to OfficeMitra auth/tenant/Mongo/feature flags; incompatible with AgentCloud PG16 `FORCE RLS` + workspace/entitlement model. |
| `D:\SSDV\src\ssdv\cash\aging.py` (4.3 KB) | Invoice-allocation aging helpers | **REFERENCE ONLY** | Coupled to SSDV ledger types and SQLite session. |
| `D:\SSDV\src\ssdv\mis\kpis.py` (14.5 KB), `packs.py` (14.4 KB), `forecast.py` (2.7 KB), `officemitra\insights.py` (12.5 KB) | Decimal MIS KPIs, CEO/CFO packs, 30/60/90 forecast, insights | **DEFER to Phase 3D+** | Require posted-ledger `MisSnapshot`/SQLite; forecast deferred per PRD (`SMAC-PRD-019`). |
| `validation/phase2/financial_poc.py` (258 lines) | Isolated synthetic PoC: `Decimal`, `ROUND_HALF_UP`, `source_row`, optional `Original`/`Paid`, optional control totals | **VALIDATION-ONLY / ADAPT RULES** | Still falls back `due_date or bill_date` (violates `C-01`!). Still lacks ZIP/XML/formula/external-link/timeout hardening (`C-04`). `21/21` synthetic tests are **not** production financial validation (`C-06`). |

---

## 2. Minimum CFO Agent MVP Financial Data Contract (Proposed v1.0)

Derived from `SMAC-PRD-019` and Phase 2 `03_Financial_Workbook_Contract.md`, incorporating all mandatory corrections (`C-01`–`C-06`).

### 2.1 Accepted Workbook Structure
Three logical sheets (case-insensitive normalized matching, alias mapping logged in lineage):
1. **`Summary`** (required) — key/value rows.
2. **`Receivables`** (required; header-only valid = 0 open items).
3. **`Payables`** (required; header-only valid = 0 open items).

*Trial balance and general ledger sheets are **excluded** from MVP ingestion (not required by `SMAC-PRD-019`).*

### 2.2 `Summary` Fields
| Field | Required | Type / Format | Validation / Notes |
|---|---|---|---|
| `company_id` | Yes | Non-blank string (≤80 chars) | Customer-provided identifier scoped to workspace |
| `company_name` | Yes | Non-blank string (≤160 chars) | Display label only |
| `as_of_date` | Yes | Date (`YYYY-MM-DD`, `DD-MM-YYYY`, `DD/MM/YYYY`, `DD-MMM-YYYY`) | Reporting snapshot date |
| `currency` | Yes | ISO-4217 code (`INR` only in MVP) | Reject non-`INR` or mixed currencies; **never** net different currencies |
| `cash_and_bank_balance` | Yes | `Decimal` (2 dp, `>= 0`) | Combined reported cash & bank; no bank-level reconciliation implied |
| `income_fytd` | Optional | `Decimal` (2 dp, `>= 0`) | Preserved for Phase 3D if present; missing triggers disclosure |
| `expense_fytd` | Optional | `Decimal` (2 dp, `>= 0`) | Preserved for Phase 3D if present; missing triggers disclosure |
| `receivables_control_total` | Optional | `Decimal` (2 dp, `>= 0`) | Drives `C-02` reconciliation status |
| `payables_control_total` | Optional | `Decimal` (2 dp, `>= 0`) | Drives `C-02` reconciliation status |
| `financial_year_start` | Optional | Date | Defaults to Indian FY start (`1 Apr`) only if disclosed |
| `gst_registration_type` | Optional | `regular` / `composition` / `unregistered` | Informational only |
| `gst_payable` | Optional | `Decimal` (2 dp, `>= 0`) | Informational only; compliance dates out of scope |

### 2.3 `Receivables` & `Payables` Columns (Row-Level Lineage Retained)
| Column | Required | Type | Validation / Notes |
|---|---|---|---|
| `party` | Yes | String (≤160 chars) | Trimmed; cannot be blank |
| `bill_no` | Yes | String (≤80 chars) | Trimmed; duplicate key = `(side, casefold(party), casefold(bill_no))` |
| `bill_date` | Yes | Date | Cannot be after `as_of_date` |
| `due_date` | Optional | Date or blank | **C-01:** Blank → classified `Due Date Unknown`, **excluded** from confirmed overdue totals and aging buckets, separately counted & valued |
| `pending_amount` | Yes | `Decimal` (2 dp, finite) | **C-03:** Negative / `Cr` on AR / `Dr` on AP **explicitly rejected** in MVP (error code `UNSUPPORTED_NEGATIVE_BALANCE`) unless Founder approves separate classification model (`CD-05`) |
| `original_amount` | Optional pair | `Decimal` (2 dp, `>= 0`) | Must be supplied together with `paid_amount` |
| `paid_amount` | Optional pair | `Decimal` (2 dp, `>= 0`) | When paired, enforce `original_amount - paid_amount == pending_amount` |

### 2.4 Decimal, Rounding, Lineage & Status Semantics
- **Arithmetic:** Python `Decimal` only (never `float`); string parsing rejects `NaN`/`Infinity`; quantized to `0.01` with `ROUND_HALF_UP`. Exact raw cell text/value preserved in lineage metadata (`sheet_name`, `excel_row_number`, `raw_header_map`).
- **Silent truncation prohibited:** Exceeding row limit raises a hard validation error (`ROW_LIMIT_EXCEEDED`), never silent slicing.
- **`C-02` Reconciliation Status (per side & overall):**
  - `reconciled` — control total supplied and `sum(pending_amount) == control_total`.
  - `not_independently_reconciled` — control total omitted (disclosed as warning; does not block ingestion).
  - `reconciliation_failed` — control total supplied and `sum(pending_amount) != control_total` (blocks affected report generation).
- **Duplicate handling:** Intra-file duplicate `(side, party, bill_no)` → rejected with row numbers. Duplicate upload (`workspace_id` + SHA-256 `content_hash`) → idempotent response returning existing upload metadata without duplicate persistence.
- **Validation outcomes:** Structured `errors[]` (blocking, no financial snapshot committed) and `warnings[]` (non-blocking disclosures such as `DUE_DATE_UNKNOWN` count/value or `CONTROL_TOTAL_UNAVAILABLE`). No raw financial payloads in server logs.
