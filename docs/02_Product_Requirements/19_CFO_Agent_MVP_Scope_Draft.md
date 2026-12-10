# CFO Agent MVP Scope — Draft

**Document ID:** SMAC-PRD-019
**Status:** Proposed Phase 1 scope for founder review
**Product hypothesis:** CFO Agent with Business Brief
**Implementation status:** Not authorized

## 1. Smallest useful vertical slice
One authenticated user creates one company workspace, uploads a documented .xlsx snapshot workbook, resolves validation errors, and receives a deterministic, evidence-linked Business Brief. The brief summarizes cash, collections, payments, overdue/open items, and any supported compliance dates. The report can be downloaded by that user.

This slice proves the customer journey without requiring ERP migration, direct Tally connectivity, multi-client CA workflows, subscription billing changes, or a general-purpose agent platform.

## 2. Proposed inputs
Initial import is a deliberately limited .xlsx workbook, subject to customer validation and Phase 2 contract validation. The reference implementation currently supports these sheets:
- Summary sheet with as-of date, cash and bank balance, and optional FYTD income, FYTD expense, GST payable, financial year start, and GST registration type. Currency is not represented as an explicit field in the evidenced reference workbook contract and must be decided/added before claiming multi-currency support.
- Receivables and Payables sheets with Party, Bill no, Bill date, Due date, and Pending amount columns. The current parser accepts aliases and scans up to 20 rows for a header.
- A reference implementation enforces a 5 MiB upload cap and requires a Summary sheet containing as-of date and cash/bank data after normalization.
- Receivables and payables rows with party label, document number, document/due dates, and outstanding amount.
- GST registration type is optional; compliance dates are out of scope until an evidenced input source and calculation contract are approved.

The existing template is a strong reuse candidate, not an approved AgentCloud contract. It accepts common aliases; this is not evidence that arbitrary exports from Tally, Zoho, Busy, or MitraBooks are supported. The current route is gated by OfficeMitra module/feature dependencies and stores snapshots in the existing tenant model. AgentCloud identity, tenancy, storage, retention, and currency contracts need independent design. No direct database connection or live Tally HTTP path is in this MVP.

## 3. Processing and report
1. Validate file type/size, columns, dates, currency, amounts, duplicate rows, and required totals.
2. Show mapping and validation results before calculation; retain import version and source-row provenance.
3. Normalize supported values to a versioned BusinessSnapshot-like contract.
4. Run deterministic date/bucket classifications and supported calculations only.
5. Generate a Business Brief with as-of date, cash, due/overdue AR/AP, source coverage, caveats, and top actions based on explicit rules.
6. Optionally produce a short AI explanation from the already computed facts, with numeric values locked and source evidence attached. AI narration is not required for first acceptance and must remain disabled until provider/privacy approval.
7. Render/download the report; do not auto-email it or change accounting records.

A cash forecast is a candidate follow-on. Unified and SSDV forecast contracts/formulas differ and should not be combined until Document 18A validation and golden-fixture parity are complete.

## 4. Roles and workspace
MVP target: one company per pilot workspace. Roles: owner/admin and analyst/viewer. Server-side checks apply to imports, report retrieval, exports, and jobs. CA multi-client access is excluded until client-level authorization and isolation are designed and tested.

## 5. In scope
- Authentication and company workspace using an approved identity boundary.
- .xlsx template upload, validation preview, versioned snapshot, provenance.
- Deterministic Business Brief and evidence-linked downloadable report.
- Import/report history, access audit events, error monitoring without financial payloads.
- Pilot entitlement that can be revoked; exact production subscription model remains open.
- Synthetic data and golden expected outputs for acceptance.

## 6. Out of scope
- Autonomous journal posting, voucher preparation, record mutation, payments, statutory filing, or investment recommendations.
- Live TallyPrime connection or remote agent installed on a customer PC.
- General support for every accounting export; direct Zoho/Busy/QuickBooks/Xero APIs.
- Full ledger/financial statement reconstruction from arbitrary files.
- Multi-company CA practice dashboard, white-label, public agent catalog, marketplace, SDK, visual workflows.
- 30/60/90 cash forecasting until the formula/data contract is selected and validated.
- Final pricing, billing integration, or publicly available trial launch.

## 7. Acceptance criteria
- Given a valid synthetic .xlsx workbook, import creates a normalized snapshot with exact source row references and correct company/as-of/currency.
- Invalid dates, missing required values, duplicate rows, unsupported currency, and malformed amounts are reported; no report is produced from unresolved material errors.
- Deterministic brief totals and aging classifications match golden fixtures with documented rounding.
- Missing data suppresses unsupported observations and appears in the report as a limitation.
- Each amount is traceable to input rows and each rule to a named version.
- Re-import does not duplicate or silently overwrite an earlier snapshot.
- Another tenant/company cannot read, export, or execute a report for this workspace; negative tests cover API and job paths.
- AI, if later enabled, cannot alter numeric values, invent source facts, or hide missing inputs.
- User can download the report and see the import, calculation, and generation timestamps.
- Pilot owner can revoke an analyst/viewer’s access and the restriction takes effect immediately.

## 8. Open decisions
- Whether to adopt the existing .xlsx layout or create an AgentCloud-specific version; currency field/format; and whether FYTD income/expense summaries are required.
- Whether the first brief includes only AR/AP due/overdue or additional supported signals.
- Company/user roles, account model, retention period, deletion behavior.
- Whether AI narration is included in pilot, and which provider terms are acceptable.
- Pilot entitlement and usage limits; separate AgentCloud subscription design.
- Whether customer validation favors a cash forecast over the Business Brief.
