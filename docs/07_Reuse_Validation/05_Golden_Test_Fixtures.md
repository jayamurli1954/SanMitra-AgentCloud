# Golden Test Fixtures

All data is fabricated for validation. No actual SanMitra/customer data is included. Workbook: `validation/phase2/fixtures/sanmitra_demo_enterprises.xlsx`.

## Fixture profile

- Company: SanMitra Demo Enterprises Pvt. Ltd.
- Synthetic company ID: SM-DEMO-001
- Currency: INR
- Reporting date: 2026-12-10
- Cash and bank: ₹125,000.00
- FYTD income/expense (stored, not analyzed): ₹900,000.00 / ₹600,000.00
- Receivable control: ₹55,000.00; payable control: ₹35,000.00

## Receivables inputs

| Bill | Due date | Original | Paid | Pending | Expected as-of result |
|---|---|---:|---:|---:|---|
| AR-001 | 2026-12-05 | 30,000 | 5,000 | 25,000 | 6 days overdue, 1–30 |
| AR-002 | 2026-10-20 | 15,000 | 0 | 15,000 | 51 days overdue, 31–60 |
| AR-003 | 2027-01-10 | 10,000 | 0 | 10,000 | Not due |
| AR-004 | Blank; bill date 2026-09-01 | 5,000 | 0 | 5,000 | 100 days using fallback, 90+; warning |

## Payables inputs

| Bill | Due date | Pending | Expected as-of result |
|---|---|---:|---|
| AP-001 | 2026-12-09 | 15,000 | 1 day overdue, 1–30 |
| AP-002 | 2026-10-01 | 8,000 | 70 days overdue, 61–90 |
| AP-003 | 2027-02-01 | 8,000 | Not due |
| AP-004 | Blank; bill date 2026-12-01 | 4,000 | 9 days using fallback, 1–30; warning |

## Expected validations

| Scenario | Expected outcome |
|---|---|
| Valid workbook | Totals/aging equal formula register |
| Missing company ID/name, as-of date, currency or cash | Reject |
| Duplicate party + bill number | Reject |
| Invalid or future bill date | Reject |
| Negative open balance / credit note | Reject for separate treatment |
| Missing due date | Fallback to bill date and disclose |
| Original minus paid differs from pending | Reject |
| Control total differs from detail | Reject |
| Non-INR currency | Reject |
| Empty worksheet without header | Reject; header-only sheet means zero rows |
| Malformed XLSX / empty bytes / >5 MiB | Reject before producing a report |
| ₹0.005 amount | Normalize to ₹0.01 |

Fixture generator and test mutations are implemented in `financial_poc.py` and `test_financial_poc.py`. See Document 06 for executed results.
