# SanMitra AgentCloud Technical Architecture — Draft

**Document ID:** SMAC-ARCH-018
**Status:** Phase 1 planning draft for founder review
**Prepared:** 10 December 2026
**Evidence baseline:** Remote GitHub source snapshots identified below; local reference worktrees were not inspected or changed in this task.

## 1. Purpose and status

This document proposes a low-risk technical direction for the CFO Agent MVP. It is not an implementation design approval. Product identity, hosting, tenancy, data retention, pricing, and accepted input contract remain open. Phase 2 must validate source contracts and parity before any reuse is approved. No source code, deployment, production service, or migration is authorized by this draft.

## 2. Evidence and boundaries

| Source | Exact inspected remote revision | Relevant verified evidence |
|---|---|---|
| jayamurli1954/sanmitra_unified-Next | d1c8eb6a4336dd15c1a131f66c3debbdfad4a3e3 | OfficeMitra agent runtime, Business Snapshot normalization, MitraBooks and upload source adapters, tenant-scoped upload routes/store, cash-flow forecast function, existing module/feature gate, product billing registry |
| jayamurli1954/SSDV | b488475cb47e29da1092712e6c3ded3004e18db0 | Local-first journal generator/MIS, SQLite sidecar, deterministic 30/60/90 cash forecast, local Tally XML/HTTP connector, desktop client entitlements |

These are GitHub remote snapshots. They do not contain or represent uncommitted changes in local reference worktrees. The GitHub account could read these public repositories; a Codex Cloud task mount was not verified in this session.

## 3. Proposed high-level shape

For a first pilot, prefer a modular single service boundary over microservices:

1. **Web client:** sign-in, one-company workspace, workbook upload/preview, report history, report download and access management.
2. **Identity and workspace boundary:** authenticate a user, resolve organization/company membership and permissions on every request and asynchronous job. Select the identity provider and data model only after the product identity/tenant decision.
3. **Import boundary:** accept a documented `.xlsx` workbook, enforce size/type limits, parse to a versioned canonical snapshot, validate it, retain source-row lineage, and create an immutable import version. Current source evidence has a 5 MiB limit and Summary/Receivables/Payables template; AgentCloud must make an explicit decision to adopt or adapt this contract.
4. **Deterministic financial domain:** pure functions consume validated, typed snapshot data and produce metrics plus formula/version/evidence references. Keep decimal arithmetic, currency and period semantics explicit. Suppress unsupported metrics instead of filling gaps.
5. **Report assembly:** construct the Business Brief from calculation results, warnings, coverage and evidence references. AI narration is optional, disabled by default pending privacy/provider decision, and cannot supply or alter numbers.
6. **Persistence and jobs:** store tenant/company-scoped import versions, calculations, reports and audit events. Job identifiers and cached results must include the authorization scope; retries must be idempotent.
7. **Commercial entitlement:** check an AgentCloud-specific entitlement at API and job boundaries. Existing product pricing/payment paths are evidence for current products only, not an approved AgentCloud subscription integration.
8. **Operations:** structured logs/metrics without financial payloads; health checks, backup/restore, deletion workflow, incident response, cost attribution and rollback plan before pilot.

This is a logical decomposition, not a selected stack or infrastructure bill of materials. Do not choose databases, model vendors, queue technology, cloud region, or CI deployment until the open decisions are resolved.

## 4. Data and calculation contracts

### 4.1 Candidate input contract

A workbook version carries an import ID, company ID, uploader, timestamp, source software label (optional), template/parser version, as-of date, and explicit currency. It contains cash/bank total, optional FYTD income/expense and GST payable, and optional open receivables/payables with party, document number/date, due date and outstanding amount. Currency is an unresolved gap in the inspected unified workbook template and must be added or constrained to a single explicitly declared currency before calculations are presented.

Normalize dates, amounts and missing values at the boundary. Validate duplicate keys, sign conventions, totals, reporting date, and required coverage. Preserve worksheet/row references for each normalized item. The exact materiality and duplicate rules require fixtures and founder/product decisions.

### 4.2 Snapshot and report contract

Return a versioned snapshot with explicit `as_of`, currency, coverage flags, source metadata, balances, optional period summaries, AR/AP lists, validation issues and lineage. Report calculations carry formula IDs/version, input references, rounding policy and caveats. Any forecast must also declare method and horizon. No final forecast method is selected in Phase 1.

### 4.3 Isolation and lifecycle

Every read/write query, job, export, cache key and audit event must resolve to an authenticated tenant and company. Membership revocation must prevent future requests and queued work from serving data. Decide retention, deletion, backup erasure limits and legal hold handling before accepting real customer information. No real data is permitted in Phase 1 validation.

## 5. Reuse direction (provisional)

- **Strong candidate to adapt:** unified OfficeMitra spreadsheet parsing/template and canonical snapshot concepts. The route is tied to existing OfficeMitra feature/module checks and the existing tenant/store implementation; do not directly expose it as AgentCloud without an identity, authorization, retention and storage boundary review.
- **Candidate after parity work:** deterministic cash forecast function in unified (`assemble_cash_flow_forecast`). It expects dashboard and AR/AP aging structures, whereas workbook upload normalizes a Business Snapshot; a tested adapter and input sufficiency proof are required.
- **Reference only for MVP:** SSDV forecast methodology, journal-first MIS and local Tally connector. These are useful comparison/evaluation material, not a hosted connector. SSDV's local SQLite and localhost Tally HTTP assumptions cannot be treated as cloud tenant infrastructure.
- **Do not assume reuse:** general agent marketplace, shared library extraction, existing billing, or cross-product tenant plumbing. Remote code shows limited current structures, not a turnkey AgentCloud platform.

See Document 18A for the detailed capability/reuse matrix.

## 6. Security, privacy and financial controls

- Enforce server-side authentication, tenant/company authorization and least privilege at every API, job, export and storage access.
- Treat uploaded workbooks as untrusted: type/size validation, safe parser limits, no macros/execution, controlled temporary storage, malware scanning decision, and deletion of temporary artifacts.
- Encrypt network and persisted data; define key/secrets management and backups before hosting selection.
- Avoid logging workbook contents, party names, balances, credentials or model prompts containing customer facts.
- Use synthetic fixtures only until privacy, consent, retention, subprocessors, access and deletion controls are approved.
- Numeric outputs derive solely from deterministic functions; narrative is grounded to a fixed calculation payload and independently checked for unsupported claims.
- No ledger posting, payment initiation, tax filing, or autonomous external action.

## 7. Quality and release gates

Before an implementation PR is accepted, establish golden fixtures from synthetic data; formula parity for any reused engine; import edge cases; decimal/date/currency behavior; tenant and company negative tests including background jobs/cache/export; entitlement bypass tests; deletion and restore drills; report provenance tests; operational monitoring; and founder acceptance of the pilot workflow. No claim of production readiness follows from documentation or remote source inspection alone.

## 8. Proposed delivery sequence

1. Founder reviews PRD, CFO scope, architecture and decision matrix.
2. Phase 2 validates the workbook parser/snapshot contract, candidate calculation inputs, tenant/auth coupling and source revision policy through targeted source checks and synthetic fixtures.
3. Approve target identity, hosting, data lifecycle, subscription and security design.
4. Only then authorize the first CFO Agent vertical slice in a separate scoped implementation plan.

## 9. Decisions required

1. Confirm CFO Agent + Business Brief as the beachhead and primary pilot outcome.
2. Adopt or adapt the existing three-sheet `.xlsx` contract; define currency and company metadata.
3. Decide one-company account/workspace boundaries and identity/consent model.
4. Select data retention, deletion, hosting/region, encryption and backup requirements.
5. Decide whether AI narration is excluded from first pilot or considered later after provider/privacy review.
6. Choose whether forecast is excluded from first vertical slice; if included, choose and validate one method.
7. Approve AgentCloud-specific entitlement and commercial model.
8. Define pilot acceptance targets, support ownership, and operational readiness.

## 10. Limitations

This is a planning draft based on remote code at the stated revisions. It does not inspect local uncommitted reference work, confirm Codex Cloud mounts, validate deployment configuration, test parser behavior, benchmark load, establish compliance, or prove business demand. All reuse statements are candidates until Phase 2 evidence and tests.
