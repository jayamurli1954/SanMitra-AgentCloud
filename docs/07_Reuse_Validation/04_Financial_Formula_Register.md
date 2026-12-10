# Financial Formula Register

**Scope:** Independent deterministic formulas used only by the Phase 2 PoC. These are not a claim of parity with either existing engine.

| ID | Metric / invariant | Formula / rule | Rounding and evidence |
|---|---|---|---|
| F-01 | Currency | Currency must equal INR (case-insensitive) | No conversion; other currency rejected |
| F-02 | Money normalization | Decimal(value).quantize(0.01, ROUND_HALF_UP) | ₹0.005 rounds to ₹0.01; binary float not used for calculation |
| F-03 | Item reference date | due_date if present; otherwise bill_date | Missing due date generates warning; lineage points to source row |
| F-04 | Days overdue | max(0, (as_of - reference_date).days) | Calendar days; date on as-of is not overdue |
| F-05 | Overdue flag | reference_date < as_of | Future and same-day due items excluded |
| F-06 | Open balance by side | sum(Pending amount for all rows) | Decimal sum, displayed to two places |
| F-07 | Past-due bucket | overdue days 1–30, 31–60, 61–90, 91+ | Buckets include overdue records only; not-due balance kept separate |
| F-08 | Optional control total | control total == F-06 | Mismatch rejects workbook; tolerances are zero paise |
| F-09 | Optional partial payment consistency | Original amount - Paid amount == Pending amount | Both optional values required together; exact paise equality |
| F-10 | Duplicate check | casefold(trim(Party)), casefold(trim(Bill no)) unique per sheet | Duplicate rejected; future production key semantics need customer/source validation |
| F-11 | Period integrity | bill_date <= as_of | Future document dates rejected; future due dates are permitted |
| F-12 | Financial source evidence | Aggregates link to input sheet and contributing row numbers | Summary cash links to Summary row; AR/AP totals and aging link to each participating detail row |

## Deliberately excluded metrics

No financial health score, current ratio, net margin, cash runway, cash-flow forecast, collection probability, tax liability, GST compliance status or “ability to pay” conclusion is produced. The workbook contract lacks the full ledger, balance sheet, allocation history and assumptions needed to support these measures. FYTD income/expense values are retained but not turned into ratios in this PoC.

## Independent expected calculations

As of 10 Dec 2026:

- Cash = ₹125,000.00.
- AR total = ₹25,000 + ₹15,000 + ₹10,000 + ₹5,000 = ₹55,000.00.
- Past-due AR = ₹25,000 (6 days) + ₹15,000 (51 days) + ₹5,000 (100 days using bill-date fallback) = ₹45,000.00.
- AR aging: 1–30 ₹25,000.00; 31–60 ₹15,000.00; 61–90 ₹0; 90+ ₹5,000.00.
- AP total = ₹15,000 + ₹8,000 + ₹8,000 + ₹4,000 = ₹35,000.00.
- Past-due AP = ₹15,000 (1 day) + ₹8,000 (70 days) + ₹4,000 (9 days using bill-date fallback) = ₹27,000.00.
- AP aging: 1–30 ₹19,000.00; 31–60 ₹0; 61–90 ₹8,000.00; 90+ ₹0.

These expected values were authored from the fictional fixture rows and checked in unit tests; they do not use an existing financial engine.
