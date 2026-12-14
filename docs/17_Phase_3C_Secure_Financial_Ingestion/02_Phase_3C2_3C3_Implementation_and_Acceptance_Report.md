# Phase 3C.2 & 3C.3 — Implementation & Acceptance Report (Draft PR)

**Status:** Draft PR — Pending Independent Review & Founder Merge Authorization  
**Branch:** `phase3c/secure-financial-ingestion`  
**Merged Phase 3B.6 Baseline (`main`):** `47c606aad59214dcb76bafb929758b87db7700fb` (PR #27)  
**Database Revision:** `20261214_0009` (**9 `FORCE RLS` tables**)  
**Date:** 14 December 2026  
**Additional Expenditure:** **₹0 / $0**

---

## 1. Approved Founder Decisions Implemented (`CD-01`–`CD-07`)

| Decision | Implementation Evidence |
|---|---|
| `CD-01` | `openpyxl==3.1.5` (MIT), `et-xmlfile==2.0.0` (MIT), `defusedxml==0.7.1` (PSFL) pinned with SHA-256 hashes in `backend/requirements.lock`; `pip check` clean; `pip-audit` **0 vulnerabilities**. |
| `CD-02` | `backend/app/ingestion/workbook_security.py` + `parser.py`: `.xlsx` only, `5 MiB` streamed upload cap, `25 MiB` actual decompressed cap, `100` ZIP entries, `100:1` ratio, `10` sheets, `5,000` rows/sheet (hard error, no silent truncation), `50` cols, `500` char cells, `250,000` aggregate cells, `10s` monotonic timeout, `reset_dimensions()`, rejects path traversal/duplicates/macros/OLE/ActiveX/external links/DTD/entities/encrypted files/**ALL formulas** (incl. cached). Values-only template via `template.py`. |
| `CD-03` | No raw `.xlsx` bytes retained (`raw_file_retained=false` CHECK constraint). Retains SHA-256, sanitized filename, contract/parser versions, lineage (`source_sheet`, `source_row`, `summary_lineage`), uploader ID, timestamps. Original file cannot be re-downloaded. |
| `CD-04` | `INR` only (`CHECK (currency IS NULL OR currency = 'INR')`); explicit currency column retained for future multi-currency expansion. No FX conversion. |
| `CD-05` | Option A: negative open balances, negative cash/bank overdrafts, and explicit unsupported `Transaction type` labels (`credit note`, `advance`, `overpayment`, `refund`, `on account`, `debit note`) rejected with non-judgmental actionable errors (`UNSUPPORTED_NEGATIVE_BALANCE`, `UNSUPPORTED_OVERDRAFT_BALANCE`, `UNSUPPORTED_TRANSACTION_TYPE`). |
| `CD-06` | Forward migration `20261214_0009_financial_ingestion.py`: `financial_uploads`, `financial_snapshot_items`, `financial_validation_issues`, all `FORCE RLS` (total `9`), composite tenant-safe FKs, `NUMERIC(18,2)`, `agentcloud_app` `SELECT` only, narrow `SECURITY DEFINER` `public.record_financial_upload(...)` owned by `agentcloud_security_definer`, mandatory same-transaction `audit_events` (`target_id uuid`, zero financial figures in metadata), `audit_events_user_insert` blocks fabricated `financial.*` events, downgrade refuses when accepted uploads exist. |
| `CD-07` | Workspace-scoped partial unique index `ux_financial_uploads_ws_sha256_accepted` guarantees idempotent `200` on identical accepted retry and at most 1 accepted record under concurrency; different bytes create new `version_number` (`201`); rejected uploads (`422`) remain retryable. |

---

## 2. API Endpoints Mounted (`/api/v1/workspaces/{workspace_id}/financial-ingestion`)

| Method & Path | Roles | Purpose |
|---|---|---|
| `GET /template` | `owner`/`admin`/`analyst`/`viewer` (entitled) | Download values-only `.xlsx` template |
| `POST /uploads` | `owner`/`admin`/`analyst` (entitled) | Streamed `.xlsx` upload (`X-Filename` header); `201` created / `200` duplicate / `422` rejected |
| `GET /uploads` | `owner`/`admin`/`analyst`/`viewer` (entitled) | List upload versions & reconciliation statuses |
| `GET /uploads/{upload_id}` | `owner`/`admin`/`analyst`/`viewer` (entitled) | Upload summary + validation issues |
| `GET /uploads/{upload_id}/items` | `owner`/`admin`/`analyst`/`viewer` (entitled) | Normalized items with `source_sheet` / `source_row` lineage (`?side=receivables\|payables`) |

*`ingestion_engine_available: true` is reported separately from `cfo_execution_engine_available: false`.*

---

## 3. Financial Gates (`C-01`–`C-06`) & Limitations

- **`C-01`:** Blank due dates persisted as `due_date=NULL`, `due_date_status='unknown'`, separately counted/valued, with `DUE_DATE_UNKNOWN` warning.
- **`C-02`:** `reconciled` / `not_independently_reconciled` (warning) / `reconciliation_failed` (error, `report_eligible=false`). Control totals reconcile submitted detail against supplied totals only — not GL accuracy.
- **`C-03`:** Unsupported negative balances, overdrafts, and labeled credit notes/advances/overpayments rejected explicitly; never discarded or netted.
- **`C-04`:** Hardened pre-flight + bounded parser verified against malicious fixtures.
- **`C-05`:** Business Brief mojibake fix preserved for Phase 3D/3E.
- **`C-06`:** Synthetic fixture tests are **not** production financial validation.
- **Preserved open gates:** `PI-R01`, `PI-R02`, `WD-07`, `WD-08`, `WR-B03`, `WR-D01`, `WR-D02`, `ED-F01`, `IS-03`–`IS-05`, `SR-07`, live Supabase Auth/SMTP/prod gates, retention/deletion policy.

---

## 4. Phase 3D Handover Notes

Phase 3D (CFO Intelligence & Business Brief) should consume only `status='accepted' AND report_eligible=true` rows from `public.financial_uploads` and `public.financial_snapshot_items`, keeping `due_date_status='unknown'` strictly excluded from confirmed overdue totals and aging buckets (`C-01`), disclosing `not_independently_reconciled` (`C-02`), fixing Business Brief character encoding (`C-05`), and using deterministic `Decimal` arithmetic only.


---

## 5. Independent Review Corrections (`FI-R01`–`FI-R10`)

| Finding | Resolution |
|---|---|
| `FI-R01` | Validated finite values, exponent bounds (`abs(exp) <= 30`), and magnitude (`<= NUMERIC(18,2)`) **before** quantization; caught `InvalidOperation`/`OverflowError`/`ValueError`; enforced aggregate total range check. |
| `FI-R02` | Replaced indiscriminate comma stripping with strict Indian (`1,00,000.00`) and international (`100,000.00`) digit-grouping regexes; checked trailing `Dr`/`Cr` before parentheses; rejected conflicting sign notations (`-500 Cr`, `(500) Cr`, `-(500)`); rejected raw monetary strings `> 100` chars before validation. |
| `FI-R03` | Rejected overlong `company_id` (`> 80`) and `company_name` (`> 160`) instead of silently truncating; preserved leading zeros; validated `fy_start <= as_of_date`; disclosed default Indian FY start (`DEFAULT_FY_START_APPLIED` warning). |
| `FI-R04` | Replaced blacklist-only check with explicit allowlist (`invoice`, `sales invoice`, `tax invoice`, `ordinary invoice`, `bill`, `purchase bill`, `vendor bill`, `supplier bill`, `ordinary bill`); blank permitted with contract note; unknown non-blank rejected (`UNSUPPORTED_TRANSACTION_TYPE`). |
| `FI-R05` | Hardened `public.record_financial_upload(...)` (now 10-arg) to verify JSON types/bounds, zero blocking errors on `accepted`, empty `p_items` on `rejected`, case-insensitive duplicate keys, SQL-computed item counts/totals/unknown-due-date counts/totals matching `p_summary`, and reconciliation status agreement (`INVALID_FINANCIAL_INVARIANT`, `22023`). Preserves `WR-B03` DB credential boundary disclosure. |
| `FI-R06` | Added `SECURITY DEFINER` `public.is_active_entitled_cfo_reader(uuid)` enforcing active/verified user + active workspace + active membership + active `cfo_agent` catalogue + valid `trial`/`active` entitlement on all 3 financial table `SELECT` policies. Verified `0` rows returned via direct SQL after entitlement revocation. |
| `FI-R07` | Added server-derived `p_session_id uuid` to `record_financial_upload(...)` and locked `public.auth_sessions FOR SHARE` inside the persistence transaction. Verified `SESSION_REVOKED` (`28000`) rejection when revoked prior to commit. |
| `FI-R08` | Added row-level `currency` check (`INR` only), retained strict pairing/arithmetic/date/duplicate/negative-cash checks. |
| `FI-R09` | Added explicit cached-value formula XML fixture (`<f>1+1</f><v>2</v>`) test alongside existing malicious workbook matrix. Cooperative monotonic deadline and cleanup retained; hard OS-level process termination remains a Phase 3F hardening item. |
| `FI-R10` | Verified concurrent identical accepted uploads (`ThreadPoolExecutor(max_workers=2)` → `1` accepted row, `1` `financial.upload.accepted` audit), downgrade refusal (`2BP01`) while accepted upload exists, and migration `0009 ↔ 0008` roundtrip. |

### Test Warning Disposition
- **Resolved:** `StarletteDeprecationWarning: 'HTTP_422_UNPROCESSABLE_ENTITY'` — migrated to `status.HTTP_422_UNPROCESSABLE_CONTENT`.
- **Expected test fixture warning:** `UserWarning: Duplicate name: 'xl/workbook.xml'` from `zipfile.py` inside `test_c04_malicious_and_malformed_workbooks_rejected` (intentionally constructs a duplicate-member ZIP fixture to verify rejection).


---

## 6. Residual Financial Security & Acceptance Gates (`FI-P01`–`FI-P03`)

Per independent review disposition, **`FI-R09`** and **`FI-R10`** are **not** claimed as exhaustively closed. The following residual gates are preserved as mandatory **Phase 3F** acceptance requirements prior to real customer financial data processing:

- **`FI-P01` (Workbook resource protection — Phase 3F):**
  - Actual hard processing timeout or independently demonstrated equivalent resource isolation (cooperative monotonic deadline checking is **not** a proven hard process timeout).
  - Bounded concurrent workbook processing, request-body upload timeout/resource protection.
  - Exhaustive tests for expanded ZIP size, compression ratio, entry count, sheet count, aggregate cell budget, malformed dimensions, and resource cleanup following cancellation, timeout, and failure.
- **`FI-P02` (Financial migration & authorization acceptance — Phase 3F):**
  - Exact affected security catalogue restoration across `0008 → 0009 → 0008 → 0009` (tables, column grants, RLS policies, function ownership, `SECURITY DEFINER`, `search_path`, `EXECUTE`, schema privileges).
  - Unchanged database state verification following refused downgrade.
  - Deterministic authorization-change tests *during* workbook parsing (membership revocation, entitlement revocation, user suspension, workspace archival, session expiry).
  - Financial read authorization across all applicable roles and revoked access states; mandatory audit rollback across all three financial tables; additional direct SQL invariant tests (malformed payloads, nonfinite values, date consistency, precision boundaries).
  - Preserves trusted-parser and `WR-B03` DB runtime credential boundaries.
- **`FI-P03` (Dependency & production financial acceptance):**
  - Fresh `pip-audit` executed on final lockfile; zero known vulnerabilities.
  - Preserves `C-06` (synthetic tests are not production financial validation), financial retention/deletion policy, and all platform/auth/commercial/deployment gates. No real customer financial data may be processed until applicable gates close.
