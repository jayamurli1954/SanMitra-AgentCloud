## Phase 1 evidence update — targeted focus

Remote source revisions read-only through GitHub: unified `d1c8eb6a4336dd15c1a131f66c3debbdfad4a3e3`; SSDV `b488475cb47e29da1092712e6c3ded3004e18db0`. These are not local working-tree baselines and do not include local uncommitted changes. Cloud task mounts were not verified.

The first candidate vertical slice is an `.xlsx` Summary / Receivables / Payables workbook that normalizes to a Business Snapshot. The unified upload adapter has a 5 MiB cap, alias matching, and header search in the first 20 rows. Its current route is coupled to OfficeMitra module/feature authorization and tenant-scoped persistence; the template does not establish an explicit currency or company identity. Phase 2 should focus on parser/normalizer behavior, currency and provenance gaps, authorization/storage coupling, synthetic fixture parity, and selected calculation input sufficiency. Do not repeat broad repository inventory work.

Detailed source findings and use decisions are in `docs/03_Architecture/18A_Reuse_and_Integration_Decision_Matrix.md`.
# Targeted Capability Reuse Validation Plan

**Status:** Planning only; no integrations implemented.  
**Evidence date:** 10 December 2026.  
**Rule:** Validate only capabilities needed by the founder-approved MVP. Do not treat presence of a file or an existing product integration as AgentCloud readiness.

For every selected item record exact source path, callable function/class, API route (if applicable), input/output schema, units and period conventions, tenant/client context, authentication/authorization, external services, error handling, tests and test results, operational dependencies, license/commercial constraints, reuse path, cloud feasibility, gaps, and acceptance evidence. Do not inspect secrets or real customer records.

| Capability | Initial evidence/location | Validation questions and acceptance evidence | Priority |
|---|---|---|---|
| OfficeMitra agent runtime | Unified app/modules/office_ai/agents/runtime.py and related agent/router code | Invocation contract, queue/scheduling, idempotency, tenant propagation, permission levels, failures, audit/cost telemetry, tests; prove isolated demo execution | Critical |
| BusinessSnapshot | Unified app/modules/office_ai/agents/snapshot.py and sources/mitrabooks.py | Schema/version, required/optional fields, decimals/currency/date semantics, provenance, client/tenant binding, data minimization; validate with synthetic fixtures | Critical |
| Morning Brief | Unified app/modules/office_ai/agents/morning_brief.py and services/brief_service.py | Inputs, scheduler/delivery, retry/dedup, factual grounding, consent/preferences, output evidence, provider costs and tests | High |
| SSDV MIS / Virtual CFO | SSDV src/ssdv/mis/, src/ssdv/officemitra/, docs/USER_MANUAL.md | Public callable interface vs CLI/UI coupling, SQLite assumptions, company/license boundary, deterministic outputs, packaging dependencies, portability; compare fixture output with golden expected results | Critical |
| Financial forecasting | Unified business cash_flow_forecast.py; SSDV MIS forecast modules | Formula parity, horizon/period, opening cash and assumptions, missing-data behavior, currency rounding, sensitivity and tests; reconcile known fixtures | High |
| Receivables and payables ageing | Unified allocation/business services; SSDV cash/aging.py | Due-date rules, unapplied credits, partial payments, ageing buckets, tenant/client context, tie-out to ledger; test representative synthetic cases | High |
| Tally ingestion | SSDV src/ssdv/connectors/, src/ssdv/ingest/tally_daybook.py, tally_http.py | XML/export versions, local HTTP security, duplicate/import idempotency, balancing, encoding, company selection, malformed input, file provenance; test offline fixtures | Critical |
| Zoho / Busy / MitraBooks imports | SSDV connector docs and generic CSV pipeline | Confirm CSV shape, mapping and validation; do not assert live APIs from CSV support. Identify unified MitraBooks API/snapshot contracts separately | Medium |
| Authentication and tenant context | Unified app/core auth and tenant modules; AGENTS.md policies | Trusted identity/context source, tenant/client scoping at every query and job, role checks, cross-tenant negative tests; never trust request-body tenant IDs | Critical |
| Tenant isolation | Unified tenancy/module controls; SSDV is local single-user/company model | Threat-model database, cache, object storage, background job, export, and logs. Prove cross-tenant and cross-CA-client access is denied | Critical |
| Billing and subscriptions | Unified app/core/billing/ and product gating | Trace checkout/webhook lifecycle, idempotency, failed/refund/plan changes, reconciliation; distinguish product billing from standalone AgentCloud plans | High |
| Agent entitlements | Unified billing/pricing/gating and module access | Define mapping from SKU/plan to agent, tenant/company count, limits, trials, suspension and enforcement on UI/API/jobs; test bypass attempts | Critical |
| Usage monitoring and cost controls | OfficeMitra AI telemetry and billing usage services | Identify measured events, token/provider costs, per-tenant limits, alerts, retention and failure behavior; validate cost attribution without customer content | High |
| Customer portal/frontend | Unified frontend roots and shared components | Identify reusable screens and auth/session assumptions, accessibility/localization, agent workspace boundaries, build dependencies and tests | High |
| GST analysis | Unified GST/TDS preparation services; SSDV GST analysis | Establish calculation/input contract, source reconciliation, filing status labels, CA review gate; no filing or IRP claim | Medium |
| Bank reconciliation | Unified app/modules/business bank recon and front-end | Determine supported statement formats, match confidence, human approval, posting effects, idempotency, tenant boundary, test coverage | Medium |

## Sequence
1. Founder approves a narrow MVP workflow.
2. Inspect only its source paths and repository instructions.
3. Record contracts and a dependency/data-flow diagram.
4. Build synthetic fixtures and compare expected deterministic outputs.
5. Review tenant/auth behavior and error cases.
6. Produce reuse decision: reuse as-is, adapter, approved extension, extraction justified, or rebuild.
7. Report gaps and effort before requesting implementation approval.

This plan authorizes no implementation, migration, extraction, installation, or production access.
