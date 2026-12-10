# CFO Agent Vertical Slice — Phase 3 Proposal

**Status:** Proposed after Phase 2; implementation not authorized.
**Target:** Single-company, standalone upload-to-Business-Brief slice; INR only.

## Goal

Let an authenticated pilot user select an authorized company workspace, upload the approved three-sheet XLSX, review validation and provenance, and receive a deterministic Business Brief with cash, open/overdue AR/AP and data-quality caveats. User downloads or views report; no accounting writes or external actions.

## Proposed boundary

1. Identity/session resolves user, tenant/workspace and company membership server-side.
2. Entitlement gate applies to upload, processing, report read/export and jobs.
3. XLSX ingest boundary uses approved schema, file size/resource limits, safe parse, schema validation, source hash and row-level lineage.
4. Each accepted import is immutable/versioned, keyed to tenant and company; validation errors block material report generation.
5. Pure Decimal calculation layer produces aggregates, due-date aging, warning list and formula-version evidence.
6. Brief renderer formats only calculation outputs and named rule-driven actions.
7. Persistence, audit, retention/deletion and background work are added only after a selected stack and security design.

## In scope for a first implementation increment

- One company per pilot workspace; explicit company ID/name, INR and report date.
- XLSX template download/upload, preview, schema validation, warnings and row provenance.
- Cash total, AR/AP open totals and overdue aging; no health score or forecast.
- Versioned import/report history and user-controlled report view/download.
- Role/entitlement checks and synthetic negative authorization tests.

## Excluded

Live MitraBooks, Tally, Zoho or Busy connections; ledger ingestion; payment-allocation reconstruction; financial statement or health scoring; cash forecast; GST/compliance conclusions; CA multi-client; AI narration; email/WhatsApp delivery; subscription payment integration; journal writeback; customer pilot data until security/privacy gates pass.

## Prerequisites before approval

- Founder approves the final PRD/workbook fields and formulas, including credit-note policy and duplicate key.
- Codex Cloud or another declared environment confirms primary/reference repository access and pinned source SHAs; reconcile local uncommitted source differences without touching them.
- Select standalone identity/tenant/company mapping, storage, hosting/region, secrets, entitlement, retention/deletion and backup boundary.
- Review hostile XLSX handling, decompression/resource limits, temporary storage, malware controls and upload limits.
- Specify API/UI, import/report lifecycle and observability; identify operational owner and support cost.

## Acceptance gates

Golden financial fixtures pass; malformed inputs fail closed; control totals and paise arithmetic reconcile; every figure points to source row and formula version; missing due dates are visible; cross-tenant/company API/job/export/cache tests deny access; entitlement revocation is enforced; retention/deletion and backup/restore are demonstrated; no model changes figures; founder accepts pilot journey. The Phase 2 PoC only supports the calculation/import subset and does not satisfy the security or lifecycle gates.

## Sequence and review

Separate implementation into narrow PRs after approval: (1) schema/parser and fixtures; (2) deterministic calculations/report; (3) authenticated workspace/persistence; (4) authorization, audit/lifecycle, hardening. Do not begin until Phase 3 is explicitly approved. Stack, database and cloud service are intentionally unselected.
