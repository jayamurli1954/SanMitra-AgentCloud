# Phase 3F.1 — Security and Financial Acceptance Plan (`Phase 3F.2`)

**Scope:** Backend, database, workbook security, deterministic financial correctness, and `RI-MVP-01`.  
**Status:** Planning only — awaiting Phase 3F.2 authorization.

## 1. Security & Database Hardening
- **`DI-P01`:** Unify post-computation session + entitlement verification into a single PostgreSQL statement; make `session_ref` mandatory in `backend/app/cfo/service.py`; add deterministic revocation-race tests.
- **`PI-R01` & `WR-D01`:** Deterministic two-order lock tests for grant/revoke, membership revocation, workspace archival, and account suspension with exact `SQLSTATE` and audit assertions.
- **`PI-R02` & `FI-P02`:** Capture complete PostgreSQL security catalogue baseline (`relrowsecurity`, `relforcerowsecurity`, policies, table/column ACLs, function `EXECUTE` ACLs incl. `agentcloud_entitlement_ops`, triggers) and assert exact equality across `0008↔0009` downgrade/re-upgrade.
- **`WR-D02`:** ASGI client-disconnect cancellation test complementing existing `pg_cancel_backend()` (`SQLSTATE 57014`).
- **`FI-P01`:** Hard timeout / isolated worker termination for workbook parsing, concurrent ingestion cap, and guaranteed temporary resource cleanup on timeout/cancel/error.
- **`ED-F01`:** Design recording authenticated DB principal alongside declared `--operator` identity (single founder-controlled credential remains pilot minimum).

## 2. Financial Correctness & `RI-MVP-01`
- **`DI-P02`:** Max-value Decimal (`9999999999999999.99`), exact risk-threshold boundaries (just below/at/just above), zero-denominator handling, and multi-snapshot isolation.
- **`FE-P02`:** Exhaustive runtime validators for every nested financial structure, Business Brief outer vs nested lineage equality, requested vs returned `upload_id`, and post-revalidation export context equality.
- **`RI-MVP-01` — Unsupported Legal and Tax Inference Prevention:**
  - Verify existing CFO Intelligence JSON, Business Brief Markdown, Business Brief plain text, and React UI **never**:
    1. Equate overdue/old trade payables with extinguished or remitted liabilities.
    2. Classify old creditors as automatically taxable income.
    3. Recommend automatic liability write-offs or journal entries.
    4. Infer GST or income-tax liabilities from insufficient workbook data.
    5. Present indicative heuristic risk observations as legal/tax determinations.
  - Verify explicit separation between **reported financial values**, **calculated indicators**, **missing evidence**, and **limitations/disclosures**.
  - Scope boundary: zero case-law retrieval, zero tax calculation modules, zero regulatory knowledge tables in Phase 3F.

## 3. Exit Criteria for Phase 3F.2
- All automated security, catalogue, concurrency, resource-limit, `DI-P01`/`DI-P02`, `FI-P01`/`FI-P02`, `PI-R01`/`PI-R02`, `WR-D01`/`WR-D02`, `FE-P02`, and `RI-MVP-01` tests pass locally and in Linux CI (`postgres:16`, zero skips in CI).
- Zero unapproved dependencies; `pip-audit` and `npm audit` report 0 vulnerabilities.
