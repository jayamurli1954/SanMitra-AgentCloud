# SanMitra AgentCloud Master PRD v1.0

**Document ID:** SMAC-PRD-017
**Status:** Phase 1 draft for founder review
**Prepared:** 10 December 2026
**Scope:** Product requirements and acceptance planning only; no implementation is authorized.

## 1. Product summary
SanMitra AgentCloud is a proposed subscription service that offers specialized business agents using existing SanMitra financial capabilities. Customers should be able to receive useful financial intelligence without migrating from their accounting system. Existing-product revenue is not evidence of AgentCloud demand.

**Beachhead hypothesis:** CFO Agent with a Business Brief. This remains proposed. The MVP must be narrower than the broad agent portfolio and is specified separately in Document 19.

## 2. Problem and outcomes
SME owners and finance professionals often have accounting data but lack timely, consistent interpretation of liquidity, working capital, and near-term cash risks. A useful product should:
- reduce time spent assembling management reports;
- show where each reported figure came from;
- disclose incomplete data and assumptions;
- provide actionable, reviewable observations without changing accounting records.

Outcome measures to validate: time from import to first useful report, successful import rate, reconciliation/validation errors, report usefulness, time saved, repeat usage, support effort, conversion, retention, and per-customer operating cost. Targets are open until discovery.

## 3. Personas
| Persona | Need | Authority and constraints |
|---|---|---|
| SME owner/director | Understand cash, collections, payments, and risks quickly | Reads/reviews; does not delegate accounting authority to AI |
| Finance manager/bookkeeper | Import and validate data; explain variances | Can correct mappings; no autonomous ledger posting |
| CA/advisory firm principal | Review multiple client companies efficiently | Multi-client access requires explicit client-level permissions and isolation |
| Client company administrator | Approve company access and data sharing | Controls membership, consent, and revocation |

The initial MVP should support one company workspace per account unless customer research justifies and security design approves a CA multi-client scope.

## 4. Core journey and product boundary
Proposed journey: register/sign in → create a company workspace → upload supported accounting exports → map and validate periods/accounts → run deterministic analysis → review an evidence-linked report and Business Brief → export/share under user control.

The product is decision support. It does not post vouchers, alter books, initiate payments, file returns, or replace a qualified accountant/CFO.

## 5. Functional requirements
**Identity and workspace**
- FR-01: A user can register/sign in and create a company workspace after identity, tenant, and consent contracts are approved.
- FR-02: Every company, import, calculation, report, and background job is bound to an authenticated tenant and company context.
- FR-03: Users can view and revoke company access; role and client boundaries are enforced server-side.

**Import and validation**
- FR-04: Accept only a documented MVP workbook format; the current candidate is the existing .xlsx Summary/Receivables/Payables template, subject to Phase 2 source-contract validation. Reject unsupported or malformed files safely.
- FR-05: Preview source name, date range, currency, reporting period, row count, and mapping before processing.
- FR-06: Validate required fields, dates, debit/credit or balance rules where applicable, duplicates, currency, and arithmetic invariants.
- FR-07: Show row-level errors and unresolved mappings; do not silently drop material rows.
- FR-08: Preserve source file identity, import timestamp, mapping version, and source-row references for report provenance.
- FR-09: Re-import is idempotent or explicitly creates a versioned new snapshot; it never mutates accounting records.

**Analysis and report**
- FR-10: Generate only metrics supported by validated inputs. Missing data suppresses affected metrics and is explained.
- FR-11: Financial calculations use deterministic decimal arithmetic, documented formulas, period rules, and regression fixtures.
- FR-12: Forecasts display the method, horizon, source period, assumptions, and limitations.
- FR-13: Every material figure and recommendation links to its source data or calculation evidence.
- FR-14: AI may produce concise grounded explanations; numerical values are inserted from calculation outputs and cannot be changed by the model.
- FR-15: Users can view, download, and explicitly share reports. The MVP does not send reports to third parties without user action.
- FR-16: Record import, calculation, report, permission, and export events without logging financial payloads or secrets.

**Commercial controls**
- FR-17: Product access is gated by an approved subscription/entitlement contract, usage limits, and trial policy.
- FR-18: Existing product pricing/billing behavior is not changed by AgentCloud unless a separate approved integration plan covers it.
- FR-19: User can see current plan, limits, usage, and renewal/cancellation terms before purchase.

## 6. Non-functional requirements
- Security: least privilege; tenant and company isolation; protected uploads; secure transport/storage; scoped background jobs; audited access.
- Privacy: purpose limitation, consent, retention/deletion rules, data minimization, provider review, and documented export behavior.
- Accuracy: deterministic calculations; reconciliation checks; golden fixtures; explicit missing-data behavior; no unsupported claims.
- Reliability: retries are idempotent; failures are visible; no partial report presented as complete.
- Performance: define dataset limits and latency targets after representative synthetic profiling; do not invent SLOs now.
- Accessibility/usability: clear import errors, keyboard-accessible review, responsive layout, plain-language explanations.
- Operations: logs/metrics without sensitive payloads, backup/restore, incident response, cost attribution, rollback.
- Portability: supported connector and model-provider boundaries are explicit; no assumed provider lock-in.

## 7. Data handling
Potential data includes company identity, chart of accounts, trial balances or journal exports, open receivables/payables, cash balances, tax indicators, reports, and usage metadata. The MVP must define data classification, source/derived data retention, encryption, backups, deletion verification, subprocessors, and whether model calls receive only minimized derived facts. No production or real customer data is authorized for Phase 1.

## 8. Permissions and agent behavior
Initial agent permission is read/analyze and recommend. Prepared outputs may be offered for human review only after explicit approval. No autonomous posting, bank payment, statutory filing, record mutation, or investment action. Human approval must not be represented as a safeguard unless enforced and audited.

## 9. Acceptance criteria
The MVP is not acceptable until:
1. Supported synthetic import fixtures pass schema, period, duplicate, and arithmetic validation; malformed cases produce actionable errors.
2. Every generated financial value matches an independently calculated golden result within stated currency rounding.
3. Missing or conflicting data prevents unsupported metrics and is clearly disclosed.
4. Report values trace to import source rows and named formulas/assumptions.
5. Cross-tenant and cross-company negative tests deny reads, writes, jobs, exports, and cached access.
6. Unauthorized users cannot bypass plan/agent entitlements through API, UI, or background jobs.
7. Model output cannot alter numeric values and unsupported assertions are rejected or clearly qualified.
8. Data deletion, backup restoration, incident handling, and rollback procedures are demonstrated in a non-production environment.
9. Pilot users can complete the import-to-report journey without manual database intervention.
10. Operating cost, support effort, and customer willingness to pay are measured before launch approval.

## 10. Exclusions
Universal agent marketplace; SDK/workflow builder; arbitrary live connectors; live bank access or payment execution; autonomous accounting; tax filing; legal/temple/housing agents; full SSDV cloud migration; microservices extraction; multi-region/Kubernetes; proprietary model training; unapproved white-labeling; and final pricing commitments.

## 11. Open decisions
- CFO Agent as beachhead and whether Business Brief is bundled.
- MVP workbook format and minimum financial dataset; the current candidate is .xlsx based on a verified existing parser/template.
- One-company versus CA multi-client workspace.
- Product identity, tenant model, retention, and hosting boundary.
- Subscription tiers, trial, limits, cancellation, taxes, and billing integration.
- Model provider and whether any customer data is sent to it.
- Target customer, willingness to pay, support model, and launch measures.

## 12. Traceability
Source reuse hypotheses and evidence are in Document 18A. Concrete MVP scope is in Document 19. Strategy proposals remain governed by the decision register. This PRD does not authorize implementation.
