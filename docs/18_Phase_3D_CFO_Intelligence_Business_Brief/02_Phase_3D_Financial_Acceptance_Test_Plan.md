# Phase 3D — Financial Acceptance Test Plan

**Status:** Proposed acceptance matrix (independent expected values — never derived from implementation)  
**Branch:** `phase3d/cfo-intelligence-business-brief`  
**Date:** 14 December 2026

| Test ID | Scenario | Independently Derived Expected Result |
|---|---|---|
| `T-3D-01` | Known synthetic AR/AP totals | Exact `Decimal` sums match hand-calculated totals to `0.01`. |
| `T-3D-02` | Aging boundary dates (`0`, `1`, `30`, `31`, `60`, `61`, `90`, `91` days) | `0` → `due_today`; `1,30` → `1_30`; `31,60` → `31_60`; `61,90` → `61_90`; `91` → `90_plus`. |
| `T-3D-03` | Missing due dates (`C-01`) | Classified strictly as `due_date_unknown`; excluded from `confirmed_overdue` and all 4 aging buckets; invariant sum holds. |
| `T-3D-04` | Missing control totals (`C-02`) | `not_independently_reconciled` disclosed in intelligence, risks (`UNRECONCILED_CONTROL_TOTAL`), and Business Brief. |
| `T-3D-05` | Rejected / `report_eligible=false` upload | Returns `409`/`422`; intelligence and Business Brief refuse generation. |
| `T-3D-06` | Zero balances & zero denominators | `cash_coverage_ratio_*` / concentration percentages / margin return `null` (never `ZeroDivisionError`, `Infinity`, `NaN`, or `0%`). |
| `T-3D-07` | Concentration calculation | Case-insensitive party grouping; `top_1`, `top_3`, `top_5` exact `ROUND_HALF_UP` percentages. |
| `T-3D-08` | Missing `income_fytd` or `expense_fytd` | `indicative_surplus_deficit` is `null`; never coerced to `0`; `INCOMPLETE_FYTD_DATA` disclosed. |
| `T-3D-09` | Multiple companies / reporting dates / upload versions | Explicit `upload_id` selection returns only that exact snapshot; never merges across versions or companies. |
| `T-3D-10` | Max supported `NUMERIC(18,2)` values & rounding | Exact arithmetic without overflow or float artifacts (`0.005` → `0.01` `ROUND_HALF_UP`). |
| `T-3D-11` | Lineage completeness | Output contains exact `upload_id`, `version_number`, `content_sha256`, `contract_version`, `parser_version`, `as_of_date`, `currency`. |
| `T-3D-12` | Cross-tenant, revoked session, revoked entitlement, archived WS | Denied (`404`/`401`/`403`) via real PG16 API tests. |
| `T-3D-13` | Role matrix (`owner`/`admin`/`analyst`/`viewer`) | Verified per approved `ID-01` & `REPORT_VIEW_ALLOWED_ROLES`. |
| `T-3D-14` | Deterministic repeatability | Calling twice on identical `upload_id` & `eval_date` produces byte-identical JSON & Business Brief text. |
| `T-3D-15` | Business Brief numerical consistency & `C-05` UTF-8 | Every rupee figure in Brief text matches JSON KPIs verbatim; clean `₹` symbol (`\u20b9`), zero mojibake (`â‚¹`, `Ã`, `\ufffd`). |
| `T-3D-16` | Unsupported metrics prevention | Output keys/text never emit `DSO`, `DPO`, `current_ratio`, `quick_ratio`, `cash_conversion_cycle`, or "audited net profit". |
| `T-3D-17` | Untrusted party/company strings (prompt/HTML safety) | Treated strictly as escaped/literal data; never alter control flow or calculations. |

*Synthetic fixtures only; `C-06` preserved (not production financial validation).*
