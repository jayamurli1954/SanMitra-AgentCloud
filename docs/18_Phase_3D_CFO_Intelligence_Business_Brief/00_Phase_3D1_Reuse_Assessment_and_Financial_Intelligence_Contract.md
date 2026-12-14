# Phase 3D.1 — Reuse Assessment & Financial Intelligence Contract

**Status:** Proposal for Founder Decision Gate (**STOP** before Phase 3D.2 implementation)  
**Branch:** `phase3d/cfo-intelligence-business-brief`  
**Merged Phase 3C Baseline (`main`):** `f251b046ca51088145d71a7219d73efdddd1cce0` (PR #28; CI run `49302062596` passed)  
**Database Revision:** `20261214_0009` (**9 `FORCE RLS` tables**)  
**Date:** 14 December 2026  
**Additional Expenditure:** **₹0 / $0**

---

## 1. Mandatory Reuse Assessment (Read-Only Reference Inspection)

Reference repositories `D:\sanmitra_unified-Next` and `D:\SSDV` were inspected strictly read-only. Zero files in either repository were altered.

| Source File | Existing Capability | Decision | Key Reuse / Adaptation Findings |
|---|---|---|---|
| `D:\sanmitra_unified-Next\app\modules\office_ai\agents\morning_brief.py` (454 lines) | Pure `assemble_morning_brief()`, `format_inr()` (Indian digit grouping), `_classify()`, `_cash_cover()`, lookahead window (`7d`), `TOP_N = 5`, `STALE_UPLOAD_DAYS = 3` | **ADAPT** (structure & formatting) | **Critical `C-01` defect (line 84):** `ref = item.get("due_date") or item.get("document_date")` silently invents due dates when blank. Must replace with strict `due_date_status == 'unknown'` separation. Also strip compliance deadlines and external `httpx` AI narrator call for MVP (`SMAC-PRD-019`). Use clean UTF-8 `₹` (`C-05`). |
| `D:\SSDV\src\ssdv\officemitra\insights.py` (366 lines) | `build_why()`, `build_red_flags()`, rule-based insight tone (`danger`/`warning`) | **REFERENCE / DEFER** | Coupled to `MisSnapshot`, monthly time series, DSO policy, and equity — inputs unavailable in the 3-sheet snapshot workbook. Adapt only the rule-based exception tone concept. |
| `D:\SSDV\src\ssdv\mis\kpis.py` (14.5 KB) & `packs.py` (14.4 KB) | Decimal KPI & CEO/CFO pack helpers | **DEFER** | Require posted ledger/SQLite `MisSnapshot`. |
| `D:\SSDV\src\ssdv\mis\forecast.py` (2.7 KB) | 30/60/90-day cash forecast | **DEFER** | Explicitly out of scope per `SMAC-PRD-019`; do not fabricate cash forecasts. |
| `D:\sanmitra_unified-Next\app\modules\business\financial_health.py` (17 KB) | Full financial health KPI assembler | **DEFER** | Requires 6-month trend & ledger dashboard not present in snapshot workbook. |
| `validation/phase2/financial_poc.py` (258 lines) | Synthetic PoC `business_brief()`, `Decimal`, `ROUND_HALF_UP`, aging buckets (`1-30`, `31-60`, `61-90`, `90+`) | **ADAPT RULES** (validation-only) | Still falls back `due_date or bill_date` (violates `C-01`). Adapt bucket definitions while excluding `unknown` due dates from confirmed overdue totals and aging buckets. Fix mojibake (`C-05`). |

---

## 2. Input Contract (Strictly Phase 3C Validated Data)

Every Phase 3D intelligence computation **MUST** accept an explicit `(workspace_id, upload_id)` and consume **only**:
- `public.financial_uploads` where `status = 'accepted' AND report_eligible = true`.
- Immutable `public.financial_snapshot_items` belonging to that exact `upload_id` & `workspace_id`.
- Never combine different `company_id`, `as_of_date`, or `upload_id` versions.
- Never silently select "latest upload" as "latest reporting date".
- Every output carries full lineage: `upload_id`, `version_number`, `content_sha256`, `contract_version`, `parser_version`, `company_id`, `company_name`, `as_of_date`, `financial_year_start`, `currency`.

---

## 3. Deterministic Financial Intelligence Modules (`Decimal` Only)

All amounts use Python `Decimal`, quantized to `0.01` (`ROUND_HALF_UP`). Percentages quantized to `0.01%` (`ROUND_HALF_UP`). Zero-denominator ratios return `null` with an explicit note — never `0%`, `Infinity`, or `NaN`. Missing optional inputs remain `null` — never coerced to `0`.

### 3.1 Receivables & Payables (Symmetric Structure)
- **`total_outstanding`**: Sum of all `pending_amount` for that side.
- **Mutually exclusive due-date classification (`C-01`):**
  - `confirmed_overdue` (`due_date_status == 'known'` AND `due_date < as_of_date`) — count, total, top-5 largest parties/bills.
  - `due_today` (`due_date_status == 'known'` AND `due_date == as_of_date`) — count, total.
  - `not_yet_due` (`due_date_status == 'known'` AND `due_date > as_of_date`) — count, total.
  - `due_date_unknown` (`due_date_status == 'unknown'`) — **separately** counted & valued; **excluded** from confirmed overdue totals and aging buckets.
  - *Invariant:* `confirmed_overdue + due_today + not_yet_due + due_date_unknown == total_outstanding`.
- **Confirmed Aging Buckets** (based solely on `confirmed_overdue`, days = `(as_of_date - due_date).days`):
  - `1_30` (1–30 days), `31_60` (31–60 days), `61_90` (61–90 days), `90_plus` (>90 days).
  - *Invariant:* Sum of 4 buckets == `confirmed_overdue.total`.
- **Upcoming Horizons** (from `due_today` + `not_yet_due`): `7_days`, `14_days`, `30_days`. Receivables in horizons are labeled **scheduled receivables** (not guaranteed cash inflows).
- **Concentration:** Grouped by `casefold(party)` (displaying canonical casing): `top_1_share_pct`, `top_3_share_pct`, `top_5_share_pct`, and top-5 party list.

### 3.2 Cash, Liquidity & Working Capital Exposure
- `reported_cash_and_bank`: exact value from `Summary`.
- `identified_obligations_7d` = `ap.confirmed_overdue + ap.due_today + ap.upcoming_7d` (same for `14d`, `30d`).
- `cash_coverage_ratio_7d` = `reported_cash_and_bank / identified_obligations_7d` (`null` if obligations == 0).
- `indicative_funding_gap_7d` = `max(0, identified_obligations_7d - reported_cash_and_bank)` (labeled indicative, **not** a comprehensive cash flow forecast).
- `net_trade_exposure` = `ar.total_outstanding - ap.total_outstanding` (explicitly distinguished from comprehensive accounting working capital).

### 3.3 FYTD Performance & Statutory Exposure (Conditional)
- Only computed when **both** `income_fytd` and `expense_fytd` are non-null: `indicative_surplus_deficit = income_fytd - expense_fytd` and `indicative_margin_pct` (when `income_fytd > 0`). **Never** labeled "audited net profit".
- `reported_gst_payable` and `gst_registration_type` surfaced verbatim if supplied; no compliance deadlines or tax calculations invented.

### 3.4 Explicitly Prohibited / Unsupported Metrics
Must **never** be calculated or implied from the 3-sheet snapshot:
- DSO, DPO, Current Ratio, Quick Ratio, Inventory Turnover, Cash Conversion Cycle, Audited Net Profit, Comprehensive Cash Flow Forecast, Composite Unexplained Risk Score.

### 3.5 Deterministic Risk Indicators (Proposed Rules, No Composite Score)
| Code | Trigger (Proposed Default) | Severity |
|---|---|---|
| `HIGH_OVERDUE_AR` | `ar.confirmed_overdue / ar.total >= 25%` | `high` (≥40%) / `medium` (25–39.99%) |
| `HIGH_OVERDUE_AP` | `ap.confirmed_overdue / ap.total >= 25%` | `high` (≥40%) / `medium` (25–39.99%) |
| `CUSTOMER_CONCENTRATION` | Top-1 customer `>= 30%` of AR | `high` (≥50%) / `medium` (30–49.99%) |
| `SUPPLIER_CONCENTRATION` | Top-1 supplier `>= 30%` of AP | `high` (≥50%) / `medium` (30–49.99%) |
| `NEAR_TERM_FUNDING_GAP` | `indicative_funding_gap_7d > 0` | `high` |
| `UNKNOWN_DUE_DATES` | Any `due_date_unknown` item on AR or AP | `medium` (≥10% of side total) / `low` |
| `UNRECONCILED_CONTROL_TOTAL` | `not_independently_reconciled` on either side (`C-02`) | `medium` |
| `INCOMPLETE_FYTD_DATA` | `income_fytd` or `expense_fytd` missing | `info` |
| `STALE_REPORTING_DATE` | `(reference_date - as_of_date).days > 7` | `medium` (>7d) / `high` (>30d) |

---

## 4. CFO Business Brief Structure (Deterministic, No Paid LLM, `C-05` Clean UTF-8)

1. Business identity, reporting date & reference evaluation date.
2. Executive financial summary (key KPIs with clean UTF-8 `₹` and Indian grouping).
3. Financial data quality & reconciliation status (`C-01`, `C-02`, default FY start disclosure).
4. Cash & liquidity position (identified obligations, coverage, indicative gap).
5. Receivables intelligence (overdue, aging, top-5, concentration, unknown due dates).
6. Payables intelligence (overdue, aging, upcoming obligations, supplier concentration, unknown due dates).
7. Working capital (`net_trade_exposure`).
8. FYTD performance (only when both income & expense provided; else explicit omission note).
9. Statutory exposure (reported GST payable/type if supplied).
10. Rule-based financial risks (exact rule code, formula, observed value, threshold, severity).
11. Prioritized management actions (deterministic templates referencing verified figures only — **no** prompt-injection execution from party/company strings).
12. Data limitations & prohibited-metric disclosure + full snapshot lineage.
