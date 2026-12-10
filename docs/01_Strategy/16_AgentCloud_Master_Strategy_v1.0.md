# SanMitra AgentCloud Master Strategy v1.0

**Document ID:** SMAC-STR-001  
**Status:** Draft for founder approval  
**Prepared:** 10 December 2026  
**Owner:** Muralidhar Rao, SanMitra Tech Solutions

> This reconstructed strategy consolidates the project handover. Proposed, indicative, and open items are not approved commitments. It is not a verbatim transcript.

## 1. Executive summary
SanMitra AgentCloud is an additional recurring-revenue business line built from SanMitra’s existing financial and professional capabilities. It should offer focused agents without requiring customers to replace their accounting software. The proposed direction is reuse-first, cloud-first commercially, hybrid technically, and finance/accounting first. No AgentCloud application implementation or production release is authorized by this strategy draft.

## 2. Vision and mission
**Vision:** A trusted digital workforce for accounting, finance, compliance, legal, and business administration.  
**Mission:** Make useful professional-grade intelligence and workflow automation accessible through affordable specialized agents.

Proposed brand: SanMitra AgentCloud. Proposed tagline: “Your Intelligent Digital Workforce.” Branding remains subject to founder approval.

## 3. Business context and commercial tracks
SanMitra has MitraBooks, OfficeMitra, LegalMitra, MandirMitra, GruhaMitra, SSDV/Virtual CFO, and Business Morning Brief capabilities. One paying customer each is reported for LegalMitra, MandirMitra, and GruhaMitra. Actual MRR, churn, acquisition cost, conversion, and support load are unknown. Existing revenue does not establish AgentCloud demand.

- Existing applications: retain customers, improve activation/support, grow product revenue.
- AgentCloud: independently subscribable capabilities usable with customers’ existing systems.
Technology may be shared while commercial identities remain distinct.

## 4. Strategic principles
Reuse before rebuilding; commercial value before platform complexity; independent agent access; deterministic financial accuracy; traceability; low initial investment; expansion through validated revenue; protection of existing products; one primary agent track at a time.

## 5. Customers and market
Proposed initial segments: SMEs, CA/accounting firms, finance managers, outsourced CFO practices in India. International expansion follows evidence of demand and validation of privacy, localization, support, and operating requirements. Founder-led discovery should measure time saved, accuracy, onboarding effort, usefulness, willingness to pay, support effort, and retention.

## 6. Proposed portfolio and beachhead
CFO Agent is the proposed first offer, subject to technical reuse feasibility and customer demand. Business Brief may initially be bundled. Future candidates include bank reconciliation, GST reconciliation, MSME compliance, receivables, cash flow, financial forensics, accounts payable, audit, legal, temple, and housing agents. This list is not build authorization.

Positioning hypothesis: **Financial intelligence without changing your accounting software.**

## 7. CFO Agent product hypothesis
A remote-source review for Phase 1 verified an existing unified OfficeMitra .xlsx template/parser candidate with Summary, Receivables, and Payables sheets (5 MiB cap); this remains subject to AgentCloud currency, tenant/storage, provenance and privacy contract validation. This is not evidence of generic export compatibility. SSDV local Tally connectivity is not a cloud connector. Other file formats or integrations require contract validation. Potential outputs include financial health, liquidity/working capital, receivables/payables ageing, cash forecasts, risk observations, evidence-linked explanations, reports, and Business Brief. CA multi-client access is a candidate feature, not assumed MVP scope.

The PRD must select the smallest useful vertical slice. Initially exclude autonomous accounting postings, record mutation, bank payments, statutory filing, autonomous investment decisions, and claims to be a qualified human CFO. Begin in read/analyze and recommend modes; prepare outputs for human review only where approved.

## 8. Architecture direction
Proposed logical layers: customer portal; identity/tenant and commercial entitlements; agent orchestration; secure adapters; deterministic financial services; ingestion/canonical mapping; security, monitoring, and governance.

Reuse hierarchy: existing API; lightweight adapter; approved service extension; justified shared extraction; new component only if a genuine gap exists. Defer universal agent platform, large shared-library extraction, microservices migration, Kubernetes, and complete SSDV cloud migration.

Existing infrastructure is evidence to evaluate, not an approved topology. Prove isolation, reliability, cost, supportability, and backup/restore before choosing deployment. Do not provision infrastructure during planning.

## 9. Integration strategy
Begin with validated file ingestion if commercially sufficient. SSDV documentation describes TallyPrime XML and HTTP paths; Zoho, Busy, and MitraBooks as CSV workflows. Unified source includes internal MitraBooks/OfficeMitra snapshot code and APIs for later validation. Do not label CSV workflows live APIs. Remote access to locally installed Tally needs a separately designed secure connectivity approach. QuickBooks and Xero remain future validation.

## 10. AI and financial governance
Financial figures come from deterministic, tested calculations. AI may explain verified values with evidence, disclose missing data and forecast assumptions, and must not invent figures. Use golden datasets and adversarial tests. Review provider data retention, privacy, commercial terms, reliability, and cost. Do not send customer data through unverified aggregators.

## 11. Security and launch gates
Before pilots/launch require tenant and CA-client isolation tests, least privilege, encryption, safe file handling, prompt-injection safeguards, consent, retention/deletion, audit trails, backup/restore, usage and cost limits, monitoring, incident response, applicable privacy/contract review, and rollback readiness. Existing controls must be verified in the AgentCloud execution path.

## 12. Commercial and investment assumptions
Recurring subscription is the model hypothesis. Indicative prices from the handover: Starter ₹999/month; Professional ₹2,499/month; CA/Advisory ₹4,999/month onward. These are validation inputs, not final terms.

Indicative incremental spend estimate: ₹3,000–₹12,500/month or ₹9,000–₹37,500 over 90 days; excludes founder time, tax, legal, independent security review, and contractors. This is not spending authority. Prior MRR/customer/design-partner targets are aspirational, not forecasts or commitments. Validate acquisition, conversion, retention, support, and unit economics.

## 13. Roadmap and gates
Proposed sequence: Phase 0 foundation; Phase 1 PRD/architecture; Phase 2 reuse validation; Phase 3 ingestion; Phase 4 CFO vertical slice; Phase 5 workspace/Brief; Phase 6 quality/security; Phase 7 pilots; Phase 8 commercial launch. Dates remain unset until scope and dependencies are approved.

Gates: strategy approval; independent reuse proof; MVP acceptance; validated demand; sustainable operating/support costs; demand for next agent; repeated need before shared-platform expansion; recurring revenue/workload before hiring.

## 14. Decisions and open assumptions
See docs/00_Project_Foundation/03_Decision_Register.md. CFO Agent selection, Brief bundling, pricing, budget, timeline, topology, model/provider, connectors, and final branding remain proposed/open. Confirmed direction is to preserve existing products, pursue reuse-first independent agent monetization, prioritize finance initially, and keep initial investment low with AI-assisted solo-founder execution.

## 15. Approval
**Founder decision:** Pending.  
Approval of this draft may authorize PRD/architecture preparation only if explicitly stated. It does not authorize application implementation, cloud setup, spending, or production release.
