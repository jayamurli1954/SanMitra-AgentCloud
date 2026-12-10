# Test Execution Evidence

**Execution environment:** Local Windows workspace; Python 3.11.9; preinstalled openpyxl 3.1.5. No packages were installed.
**Command:** `python -m unittest discover -s validation/phase2 -p "test_*.py" -v`
**Target:** Isolated PoC only; no reference-repository code was imported or executed.

## Final run

**21 tests passed; 0 failed** in approximately 1.3 seconds.

| Test | Result | Evidence |
|---|---|---|
| normal totals and independent aging | PASS | AR 55,000 / overdue 45,000; AP 35,000 / overdue 27,000; expected buckets match |
| partial payment reconciles | PASS | 30,000 original - 5,000 paid = 25,000 pending |
| inconsistent partial payment | PASS | Rejected |
| missing due date fallback/disclosure | PASS | Bill-date fallback appears in brief warning and 90+ aging |
| future due date not overdue | PASS | Excluded from overdue/buckets |
| duplicate invoice | PASS | Rejected |
| invalid invoice date | PASS | Rejected |
| invoice date after reporting date | PASS | Rejected |
| negative amount / credit note | PASS | Rejected explicitly |
| control total mismatch | PASS | Rejected |
| non-INR currency | PASS | Rejected |
| missing company ID | PASS | Rejected |
| missing reporting date | PASS | Rejected |
| missing cash balance | PASS | Rejected |
| source row provenance | PASS | Cash links Summary row 5; item rows 2–5 retained |
| ROUND_HALF_UP to paise | PASS | 1.005 -> Decimal 1.01 |
| empty detail sheet without header | PASS | Rejected |
| malformed XLSX | PASS | Rejected |
| oversized input | PASS | >5 MiB rejected before workbook parse |
| empty bytes | PASS | Rejected |

## Run history and test integrity

The first run had seven failures due to incorrect test cell coordinates/blank-cell mutation semantics, type/row expectations and warning text. After fixing the synthetic test helper and assertions, a rerun then exposed three blank-cell cases where `openpyxl.cell(..., value=None)` does not clear an existing cell. The tests were corrected to explicitly set `.value = None`; the final full suite passed. One subsequent run failed to import because a text replacement inserted literal newline escape tokens; this was corrected before the passing final run. These authoring failures were not financial calculation mismatches and are retained here for transparent evidence.

## Explicitly not run

Remote unified tests and SSDV tests were not executed. Only GitHub source/tree APIs were available for those reference repositories; no clean checkout and dependency environment for either was mounted. No API integration, tenant isolation, billing, performance, malware, decompression-bomb, deletion, or production tests were run.

After aligning the fictional as-of date to 10 Dec 2026, one test detected that AR-002 had been moved into the 61–90 bucket while its golden expectation remained 31–60. The fixture due date was corrected to 20 Oct 2026 (51 days past due), and the complete 21-test suite passed again.
