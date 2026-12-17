# B1 financial validation matrix · 17 December 2026

All amounts are synthetic INR. The reporting and evaluation date is 14 December 2026. Days below are relative to that date. Fixed [expected results](../../backend/tests/b1_expected.json) are maintained independently of production code. Each row identifies its pytest parameter in [test_b1_financial_journey](../../backend/tests/test_track_b1.py). Actuals below are observations from the local PG16 run. Founder/accountant review is **pending for every row**.

| Scenario ID | Inputs and independent calculation | Expected decision and figures | Actual | Variance |
|---|---|---|---|---|
| service | One AR invoice at day −1 for 60.005 rounds half-up to 60.01. Another for 30 has no due date. Neither side supplies controls. | Accept. AR 90.01, AP 0, overdue 60.01, unknown 30, top customer 60.01 / 90.01 = 66.67%. Disclose unreconciled AR. | Accepted. AR 90.01, AP 0, overdue 60.01, unknown 30, top 66.67%, unreconciled. | 0 |
| manufacturing | AP days 0, 7, 8, 14, 15, 30, 31 have amounts 10, 10, 10, 10, 10, 20, 10. Supplier A accounts for first 70. Supplied control 80. | Accept. AR 0, AP 80, largest supplier 87.50%. Cumulative obligations through days 7/14/30 are 20/40/70. | Accepted. AR 0, AP 80 reconciled, 87.50%, 20/40/70. | 0 |
| aging | Eight AR invoices of 1 each due today or overdue by 1, 30, 31, 60, 61, 90, 91 days. Repeat in reverse order. | Accept. Total 8, overdue 7, four overdue buckets 2/2/2/1 in both orders. | Accepted. Total 8, overdue 7, 2/2/2/1 both orders. | 0 |
| zero | No invoices, bills or cash. | Accept. AR/AP each 0.00. | Accepted, 0.00/0.00. | 0 |
| maximum | Single invoice entered as a decimal string at the NUMERIC(18,2) maximum. | Accept. AR 9999999999999999.99, AP 0.00. | Accepted, 9999999999999999.99/0.00. | 0 |
| mismatch | AR detail 10 vs control 11. | Reject, CONTROL_TOTAL_MISMATCH. | Rejected as expected. | Exact |
| duplicate | Two identical invoices with the same party and bill number. | Reject, DUPLICATE_ROW. | Rejected as expected. | Exact |
| credit note | Positive 10 explicitly labeled credit note. | Reject, UNSUPPORTED_TRANSACTION_TYPE. | Rejected as expected. | Exact |
| advance | Positive 10 explicitly labeled advance. | Reject, UNSUPPORTED_TRANSACTION_TYPE. | Rejected as expected. | Exact |
| overpayment | Positive 10 explicitly labeled overpayment. | Reject, UNSUPPORTED_TRANSACTION_TYPE. | Rejected as expected. | Exact |
| currency | Workbook summary specifies USD. | Reject, UNSUPPORTED_CURRENCY. | Rejected as expected. | Exact |
| invalid | Non-workbook bytes with an xlsx filename. | Reject, INVALID_FILE_SIGNATURE. | Rejected as expected. | Exact |
| test_b1_company_histories | Two separate workspace owners. Submit 26 versions in the first workspace and a service workbook in the second. | History total 26, offset 25 selects version 1, foreign Brief and foreign workspace history denied. | 26, version 1, both reads denied. | Exact |

Accepted-case evidence checks repeated Brief JSON, embedded intelligence, and source digest in both text exports. The service case additionally verifies exported AR total and source sheet/row. Non-retention evidence is the persisted raw_file_retained flag returned by the API plus the migration 0009 constraint. Rejected cases check report eligibility and denial of the Brief. The history result exercises the API. Browser evidence is assigned to B4.

## Founder review

Review the input assumptions and expected calculations above before signing SF-P04, FI-P03 or C-06. Record reviewer, date, scenario exceptions and disposition against the reviewed commit. Automated parity alone leaves all three gates open.
