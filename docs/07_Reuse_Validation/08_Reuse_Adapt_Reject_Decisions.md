# Reuse, Adapt, Reject and Defer Decisions

Decisions below are Phase 2 recommendations from source contracts and an isolated PoC. They are not approval to alter either reference product or start Phase 3.

| Capability | Decision | Reason and conditions |
|---|---|---|
| OfficeMitra 3-sheet workbook layout | **ADAPT** | Keep Summary/Receivables/Payables and established open-balance fields; add company ID/name/currency, row lineage and optional controls. Confirm product contract before implementation. |
| Existing OfficeMitra XLSX parser/template | **ADAPT CANDIDATE** | Useful parsing precedent and aliases; current raw output lacks company, currency and source-row refs. Existing route is feature/tenant-bound and should not be reused as a standalone API. Source file unchanged. |
| Business Snapshot | **ADAPT** | Good normalized agent-facing shape, but missing company/currency/lineage and assumes current product fields. Define AgentCloud version. |
| Unified Financial Health | **DEFER** | Pure assembler needs ledger dashboard, six-month trend and AR/AP aging inputs. Workbook cannot supply those; do not fabricate ratios or score. |
| Unified AR/AP allocation | **REFERENCE / FUTURE ADAPTER** | Uses posted invoices/bills and allocation records to compute outstanding, scoped to tenant/app/accounting entity. Workbook supplies already-open Pending amounts without payment allocation history. |
| Morning Brief deterministic rules | **ADAPT SELECTED RULES** | Snapshot-only deterministic assembly can inform brief structure. PoC implements its own smaller rules and does not claim parity; exclude GST deadline calendar and AI narration until validated. |
| OfficeMitra runtime/router/store | **REJECT AS-IS FOR AGENTCLOUD** | Depends on OfficeMitra feature gates, current user/tenant context, Mongo store, worker/session setup, delivery channels. Snapshot is keyed per tenant, not company/workspace. |
| Existing tenant dependency | **REFERENCE PATTERN ONLY** | Trusted tenant comes from auth dependency and product feature flags. Standalone product identity and company-level boundary are not present here. |
| Existing billing | **DEFER** | Registry has current app keys and Razorpay flow, no AgentCloud product/entitlement. Separate contract required. |
| SSDV MIS/KPI functions | **REFERENCE** | Deterministic, Decimal-based calculations exist but depend on posted-ledger models, local SQLite/session, company file and policy. Not a standalone workbook callable API. |
| SSDV aging and cash forecast | **REFERENCE; FORECAST DEFERRED** | Aging uses invoice allocation history and ledger types; 30/60/90 forecast is a distinct method. No formula parity or shared output assumption. |
| Tally HTTP/XML path | **DEFER** | Local Tally host and desktop trust boundary do not work as cloud connectivity by assumption. Requires separate consented connector threat model. |
| New AgentCloud PoC code | **VALIDATION-ONLY** | It is isolated under `validation/phase2/`, synthetic and deterministic. Not production-ready; no auth, persistence, hardened parser, observability or integration. |

## Summary

Best-supported next implementation candidate is a standalone upload-to-deterministic-brief slice that adapts the workbook contract, not the OfficeMitra route/runtime. Before Phase 3: founder approve revised product contract; establish Cloud access/source baseline; design identity, tenant/company, entitlement, storage and retention; validate file-security limits; review formulas/credit-note semantics; then authorize production implementation separately.
