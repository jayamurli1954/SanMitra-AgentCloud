# Phase 3F.2 — Financial Validation and Traceability Report (Revised — `SF-F07`, `SF-F09`)

## 1. End-to-End Pipeline Validation (`test_sf_f07_full_pipeline_synthetic_financial_validation`)
Validated through **Workbook → Isolated Subprocess Parser → Normalized PostgreSQL Snapshot → CFO Intelligence → Business Brief JSON / Markdown / Plain Text**:
- **Trading workbook (`ar_control=2,50,000`, `ap_control=4,00,000`, `cash=3,00,000`):**
  - `7d` obligations = `400000.00` (overdue `2,00,000` + due today `50,000` + next 7d `1,50,000`, zero double counting).
  - Indicative `7d` funding gap = `100000.00`.
  - Unknown due date AR = `100000.00` (excluded from confirmed overdue).
  - Outer `brief.lineage == intel.lineage`; formatted `"4,00,000.00"` present in both Markdown and plain text.
- **Unsupported credit note:** Rejected with `HTTP 422`, persisted with `report_eligible = False`.

## 2. `RI-MVP-01` Positive & Negative Safety Checks (`test_sf_f09_ri_mvp_01_positive_and_negative_advisory_checks`)
- Aged payables (`400d` and `1200d` overdue, totaling `₹35,00,000.00` in `91_plus`):
  - **Positively verified:** exact `5000000.00` total & `3500000.00` `91+` aging; management actions & unsupported-transaction disclosure present; missing GST (`None` → `"Not provided"`) distinguished from reported GST (`₹90,000.00`).
  - **Negatively verified:** zero occurrences of `delmos`, `section 41(1)`, `section 38`, `deemed income`, `taxable income`, `write-off the liability`, `extinguished liability`, `cessation of liability`, `post a journal entry`.
- React UI / export presentation remains open for Phase 3F.3 (`FE-P03`).

## 3. Pilot Boundary (`FI-P03` / `C-06`)
Synthetic validation does **not** establish production customer financial accuracy. **Representative financial validation with founder-approved non-PII data is mandatory before any pilot involving real customer financial data.**
