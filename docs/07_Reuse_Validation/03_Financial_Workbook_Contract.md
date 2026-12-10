# Proposed Financial Workbook Contract

**Status:** Phase 2 technical proposal; founder review required before product implementation.
**Reference:** Unified `agents/sources/upload.py` at `d1c8eb6a4336dd15c1a131f66c3debbdfad4a3e3`.

## Workbook layout

Keep the existing worksheet names and required headers for compatibility. Add only optional label/value rows and optional open-item columns. The source parser matches known labels loosely and ignores unknown Summary labels, making these proposed additions backward compatible with its existing summary parser. This does not mean the AgentCloud parser can use the existing OfficeMitra route/store unchanged.

### Summary

| Field | Required in AgentCloud | Reference template currently has it | Notes |
|---|---|---|---|
| Company ID | Yes | No | Stable customer-provided identifier; define uniqueness within account, avoid assuming legal registration ID |
| Company Name | Yes | No | Display name only; legal identity verification is outside PoC |
| As of date | Yes | Yes | Reporting date for balances and ageing |
| Currency | Yes | No | INR only in initial technical contract; reject other codes |
| Cash and bank balance | Yes | Yes | Combined reported amount; no bank-level reconciliation implied |
| Income FYTD | Optional | Yes | Not used to generate P&L ratios in this PoC |
| Expense FYTD | Optional | Yes | No cash-cover metric without approved period assumptions |
| Receivables control total | Optional | No | If present, must equal detail sum |
| Payables control total | Optional | No | If present, must equal detail sum |
| GST fields / FY start | Optional | Yes | Existing fields; excluded from PoC metrics |

### Receivables and Payables

Retain required columns `Party`, `Bill no`, `Bill date`, `Due date`, `Pending amount`. `Due date` may be blank; bill date is fallback and the report must disclose it. Add optional `Original amount` and `Paid amount` as a pair; when both supplied, enforce original minus paid equals pending. These fields demonstrate arithmetic validation but do not recover payment-allocation history.

Each normalized open item retains source sheet and Excel row number. Duplicate detection key in the PoC is normalized `(party, bill number)` within each side. A production contract must confirm invoice identifier semantics and whether a party ID is needed.

## Formula and validation contract

- Only INR is accepted. Money parses to Decimal and rounds to two places using `ROUND_HALF_UP` (₹0.005 -> ₹0.01).
- Summary requires company ID, company name, as-of date, currency and nonnegative cash/bank.
- Invoice/bill date must parse and cannot follow as-of date. Due date may be blank or in the future.
- Open item Pending amount must be present and nonnegative. Negative balances/credit notes are rejected; do not silently net them.
- Overdue reference date is due date, or bill date when due date is absent. An item is overdue only when reference date < as-of. Days past due = calendar-day difference; current/future items are not overdue.
- Overdue buckets: 1–30, 31–60, 61–90, 90+. Bucket totals sum only overdue open items. Not-yet-due remains separate.
- Optional control totals must equal the sum of Pending amounts by side.
- Files are limited to 5 MiB, mirroring the source parser limit. This size cap is not sufficient by itself against ZIP/XML decompression bombs; hardened production parsing requires resource limits and security review.

## Completeness and lineage

The PoC preserves source row numbers and reports missing due-date fallback. It does not establish a complete GL, bank reconciliation, customer identity, payment allocation ledger, or tax position. Empty detail sheet with headers means zero listed open items; empty/no-header sheet is invalid. The original workbook parser returns raw records without source row lineage and lacks explicit company/currency fields; adaptation is required.

## Minimal additive change

Add Company ID, Company Name and Currency label/value rows to Summary; optionally add control totals and paired Original/Paid columns. Required original fields remain unchanged. Phase 2 PoC tests this additive shape only. No change was made to the OfficeMitra reference template.
