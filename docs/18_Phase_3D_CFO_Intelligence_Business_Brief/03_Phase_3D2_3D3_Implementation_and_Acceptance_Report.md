# Phase 3D.2 & 3D.3 — CFO Intelligence & Business Brief Report (Draft PR)

**Status:** Draft PR — Pending Independent Review & Founder Merge Authorization  
**Branch:** `phase3d/cfo-intelligence-business-brief`  
**Merged Phase 3C Baseline (`main`):** `f251b046ca51088145d71a7219d73efdddd1cce0` (PR #28; CI run `49302062596` passed)  
**Database Revision:** `20261214_0009` (**9 `FORCE RLS` tables; zero new migrations, zero new tables, zero new dependencies**)  
**Date:** 14 December 2026  
**Additional Expenditure:** **₹0 / $0**

---

## 1. Approved Decisions (`ID-01`–`ID-08`) & Refinements (`DI-R01`–`DI-R07`)

| ID | Implementation |
|---|---|
| `ID-01` | Pure on-demand deterministic calculation from accepted, `report_eligible=true` uploads (`financial_uploads` + `financial_snapshot_items`); zero new tables/migrations/cache. |
| `ID-02` / `DI-R02` | Confirmed overdue aging buckets: `1–30`, `31–60`, `61–90`, `91+ days` (`due_date < as_of_date`). Separate `due_today`, `not_yet_due`, `due_date_unknown` (`C-01`). |
| `ID-03` / `DI-R01` | Upcoming horizons (`7d`, `14d`, `30d`) are **strictly future** (`0 < days_until_due <= horizon`), excluding `due_today`. `identified_obligations_h = overdue + due_today + upcoming_h` (no double counting!). |
| `ID-04` / `DI-R04` | Transparent SME management heuristics evaluated on **unrounded `Decimal` ratios** (`39.996%` → `medium`, not `high`), rounded only for presentation. No unexplained composite risk score. |
| `ID-05` / `C-05` / `DI-R07` | 12-section Business Brief emitted as structured JSON, clean UTF-8 Markdown, and clean UTF-8 plain text (`\u20b9` rupee symbol, zero mojibake). Untrusted workbook strings escaped against Markdown/HTML injection. |
| `ID-06` | 100% deterministic pure Python (`Decimal`); zero external AI / zero paid LLM calls. No LLM-generated financial hallucinations; financial correctness remains subject to deterministic calculation, data quality, and acceptance testing. |
| `ID-07` / `DI-R03` | Read-only `GET` endpoints permit `owner`/`admin`/`analyst`/`viewer` (`REPORT_VIEW_ALLOWED_ROLES`) with `Cache-Control: private, no-store`, reusing `FORCE RLS` + `is_active_entitled_cfo_reader`. Viewer remains blocked from uploads/mutations. |
| `ID-08` / `DI-R05` | Explicitly UTC-aware evaluation date (`datetime.now(UTC).date()`); aging strictly uses workbook `as_of_date`; future-dated snapshots flagged `FUTURE_DATED_SNAPSHOT`; override disclosed (`is_historical_eval_override`). |
| `DI-R06` | Full lineage & versioning on every output (`workspace_id`, `upload_id`, `upload_version`, `content_sha256`, `contract_version`, `parser_version`, `company_id`, `company_name`, `as_of_date`, `financial_year_start`, `currency`, `evaluation_date`, `intelligence_engine_version`, `risk_policy_version`, `business_brief_version`). No volatile timestamps. |

---

## 2. API Endpoints Mounted (`/api/v1/workspaces/{workspace_id}/cfo`)

- `GET /uploads/{upload_id}/intelligence` (`?evaluation_date=YYYY-MM-DD` optional)
- `GET /uploads/{upload_id}/business-brief` (`?evaluation_date=YYYY-MM-DD` optional)

Both enforce `Cache-Control: private, no-store`, `Pragma: no-cache`, `X-Content-Type-Options: nosniff`, `404` for missing/cross-tenant uploads, `409` for rejected/non-eligible uploads, `403` for revoked entitlements, and `401` for revoked sessions.

---

## 3. Preserved Open Gates & Phase 3E Handover

- **Preserved gates:** `FI-P01`–`FI-P03`, `PI-R01`–`PI-R02`, `WD-07`, `WD-08`, `WR-B03`, `WR-D01`, `WR-D02`, `ED-F01`, `IS-03`–`IS-05`, `SR-07`, `C-06` (synthetic validation is not production financial validation), live Supabase Auth/SMTP/prod gates, financial retention/deletion policy.
- **Excluded metrics:** DSO, DPO, current ratio, quick ratio, inventory turnover, cash conversion cycle, audited net profit, comprehensive cash flow forecast, composite risk score.
- **Phase 3E Handover:** Frontend dashboard (`frontend/`) can render KPI cards, aging bars, 7/14/30-day liquidity panel, risk badges, and Markdown/plain-text Business Brief directly from the two read-only endpoints above.


---

## 4. Independent Review Corrections (`DI-F01`–`DI-F05`)

| Finding | Resolution |
|---|---|
| `DI-F01` | Replaced the 2 separate `READ COMMITTED` queries in `backend/app/cfo/service.py` with a single consistent MVCC SQL statement (correlated `jsonb_agg` of `financial_snapshot_items` inside `financial_uploads` query under `FORCE RLS` + `is_active_entitled_cfo_reader`). Independently verifies retrieved item counts and totals (`ar/ap_item_count`, `ar/ap_detail_total`, `ar/ap_due_date_unknown_count/total`) against persisted snapshot metadata before returning. Legitimate empty accepted workbooks remain supported. |
| `DI-F02` | Added `_revalidate_delivery_authz()` after intelligence/brief calculation and before returning HTTP responses: checks `public.resolve_active_session(...)` (live session revocation/expiry) and `public.is_active_entitled_cfo_reader(...)` (entitlement, membership, workspace status, user eligibility). Fails closed (`401`/`403`/`404`) with zero financial payload leaked. |
| `DI-F03` | Separated `as_of_date`, `evaluation_date`, `utc_current_date` (always populated), `historical_staleness_days`, and `current_staleness_days` in `backend/app/cfo/engine.py`. Future `evaluation_date` overrides (`> utc_current_date`) are rejected (`422`). |
| `DI-F04` | Rewrote `plain_text` rendering in `backend/app/cfo/brief.py` independently (no Markdown stripping or backslash escapes). Added `financial_year_start`, `current_staleness_days`, historical override banner, customer/supplier concentration summary (Top-1/3/5 + largest party), and full versioned lineage in both Markdown and plain text. |
| `DI-F05` | Added `test_di_f03_f04_f05_boundaries_shuffled_order_plain_text_and_future_eval_rejected` and `test_di_f01_f02_f05_admin_analyst_cross_tenant_sub_and_revocation_paths` covering `admin`/`analyst`/`viewer`/`owner`, cross-tenant `upload_id` substitution (`404`), revoked membership, suspended user, archived workspace, unrounded concentration boundary (`49.996%` → `medium`), staleness boundaries (`7`/`8`/`30`/`31`), shuffled order invariance, negative FYTD surplus, and plain-text escaping. |


---

## 5. Residual Phase 3F Acceptance Gates (`DI-P01`–`DI-P03`)

Per independent review disposition, **`DI-P01`–`DI-P03`** are mandatory acceptance gates (no real customer financial data may be processed until applicable gates close):

- **`DI-P01` (Final authorization hardening — Phase 3F):**
  - Unify final post-calculation authorization into a single PostgreSQL snapshot covering active session, verified identity, workspace membership, workspace status, catalogue, and entitlement.
  - Make server-derived `session_ref` mandatory for externally reachable financial report services.
  - Add deterministic real-PG16 authorization-change tests during retrieval/calculation; document linearization point and unavoidable network-delivery boundary.
- **`DI-P02` (Supplementary financial acceptance — Phase 3F):**
  - Complete remaining extreme-value `Decimal`, large cash-coverage/FYTD ratio, below/equal/above risk-threshold, unknown due-date threshold, multi-company/version, accepted-empty-dataset, inconsistent-snapshot-refusal, and JSON/Markdown/plain-text parity traceability tests (referencing existing tests where adequate).
- **`DI-P03` (Customer-facing financial safety — Phase 3E/3F):**
  - Render all workbook-derived values as untrusted text (no arbitrary HTML); preserve exact `Decimal` strings; prevent sensitive financial caching/cross-workspace leakage; clear financial state on logout, workspace switch, and revocation; clearly separate historical evaluation from current staleness; verify viewer restrictions; block financial values from third-party analytics/telemetry.
