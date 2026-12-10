Codex needs the complete project context, including our original business objective, previous discussions, OpenCode audit findings, subsequent corrections, commercial status, Master Strategy and development decisions.

Rather than providing just the last development prompt, I suggest giving Codex the following **consolidated project handover document**. This should serve as its permanent reference throughout the development of SanMitra AgentCloud.

Copy and paste the entire content below into Codex.

# SANMITRA AGENTCLOUD

## Consolidated Project Context, Strategic Decisions and Engineering Handover

**Date:** 10 December 2026\
**Founder:** Muralidhar Rao\
**Organisation:** SanMitra Tech Solutions\
**Document version:** 1.0\
**Purpose:** Transfer the complete relevant project context from ChatGPT to Codex for continued planning and development.

---

# 1. FOUNDER BACKGROUND

Muralidhar Rao is the founder of SanMitra Tech Solutions, Bengaluru, India.

Professional background:

- B.Com and Postgraduate Diploma in HR and Industrial Relations.
- More than 40 years of experience in accounting, finance, audit, compliance and business operations.
- Eight years of experience in a Chartered Accountant firm.
- 31 years of experience with Eureka Forbes Ltd.
- Former Senior Manager — Accounts and Finance.
- Extensive experience in SAP FI, CO, SD and MM.
- Experience in financial systems implementation, business processes and end-user training.

The founder possesses extensive business and financial domain knowledge but relies primarily on AI coding assistants for software engineering.

SanMitra is currently operated as a solo-founder technology business.

Development instructions should therefore be clear, structured and supported by documentation, with major decisions submitted for founder approval.

---

# 2. ORGANISATION AND EXISTING PRODUCT PORTFOLIO

Parent organisation:

**SanMitra Tech Solutions**

Website:

[https://www.sanmitratech.in](https://www.sanmitratech.in)

Contact:

[contact@sanmitratech.in](mailto:contact@sanmitratech.in)

SanMitra has already developed multiple business applications.

## 2.1 MitraBooks ERP

A comprehensive accounting and business management application.

Existing capabilities include:

- Chart of accounts.
- Accounting vouchers.
- General ledger.
- Sales and purchase invoices.
- Purchase orders.
- Payroll.
- Cost centres.
- Financial statements.
- Management information systems.
- Boardroom reporting.
- Audit trails.
- GST-related functionality.
- Bank reconciliation.
- Accounts receivable and payable.
- OCR-assisted accounting.
- Accounting data imports.
- Tally, Zoho and QuickBooks-related integration capabilities requiring individual verification.

MitraBooks is a major source of reusable accounting and financial computation capabilities.

## 2.2 OfficeMitra AI

An AI-assisted business intelligence and financial decision-support layer.

Existing capabilities reportedly include:

- Financial health analysis.
- Business intelligence.
- Agent execution runtime.
- Read-only business data access.
- BusinessSnapshot or canonical financial data structures.
- Management reporting.
- Scheduled financial intelligence.
- Business Morning Brief.
- Financial risk observations.
- AI-assisted interpretation.

The OfficeMitra components in the unified repository should be distinguished from the SSDV desktop implementation.

## 2.3 LegalMitra

An AI-assisted legal research and practice management application.

Existing capabilities include:

- Legal research.
- Statutory research.
- Legal drafting.
- Case management.
- Matter management.
- Legal diary.
- Document templates.
- OCR.
- Retrieval-augmented generation.
- Citation trust and verification mechanisms.
- Guided legal workflows.
- Client and matter intelligence.

LegalMitra currently has one confirmed paying customer.

## 2.4 MandirMitra

A temple administration and accounting application.

Existing capabilities include:

- Donations.
- Seva and pooja management.
- Prasadam.
- Annadanam.
- Financial accounting.
- Human resources and payroll.
- Asset management.
- Gold and silver inventory.
- Bank management.
- QR-based passes.
- Panchang-related features.
- Kannada receipt support.

MandirMitra currently has one confirmed paying customer.

## 2.5 GruhaMitra

A residential association and housing society management application.

Existing capabilities include:

- Maintenance billing.
- Square-foot-based billing.
- Water-based billing.
- Fixed billing.
- Supplementary billing.
- Late payment charges.
- Receipts and payments.
- Journal vouchers.
- Member portal.
- QR and UPI-related functionality.
- Gate management.
- Asset management.
- Opening balances.
- Residential society accounting.

GruhaMitra currently has one confirmed paying customer.

## 2.6 SSDV / OfficeMitra Desktop

An existing financial analytics and decision-support toolkit.

Reported capabilities include:

- CEO and CFO dashboards.
- Board-level management information.
- Financial statement analysis.
- Accounts receivable ageing.
- Accounts payable ageing.
- Cash flow forecasting.
- 30/60/90-day cash projections.
- Scenario analysis.
- Financial health indicators.
- Financial forensics.
- MSME compliance analysis.
- Tally data ingestion.
- Financial data validation.
- Read-only financial analysis.
- Ask Why functionality using AI.
- Multi-company and accounting firm views.
- Desktop licensing and installation.

The desktop deployment is reported as single-tenant. Multi-company desktop functionality must not be confused with secure cloud multi-tenancy.

## 2.7 Virtual CFO

An existing financial intelligence and decision-support initiative.

Relevant capabilities are expected to be available across SSDV and OfficeMitra.

The exact implementation boundaries and reusable functions must be verified.

## 2.8 Daily Business Morning Brief

An existing scheduled business intelligence capability.

The objective is to provide management with relevant financial, operational and business observations.

This must not be confused with SanMitra's separate daily AI News Brief media and YouTube publishing initiative.

## 2.9 Other products

SanMitra also has other initiatives, including InvestMitra, NexTrade and SanMitra WebStudio.

These are not part of the initial AgentCloud development scope.

---

# 3. EXISTING REPOSITORIES AND LOCAL WORKSPACE

The following folders already exist on the founder's Windows computer.

## Repository 1

Local path:

`D:\sanmitra_unified-Next`

GitHub:

[https://github.com/jayamurli1954/sanmitra_unified-Next](https://github.com/jayamurli1954/sanmitra_unified-Next)

Contains the unified SanMitra application portfolio and shared services.

## Repository 2

Local path:

`D:\SSDV`

GitHub:

[https://github.com/jayamurli1954/SSDV](https://github.com/jayamurli1954/SSDV)

Contains financial intelligence, forensic analysis, Virtual CFO and desktop application capabilities.

## Repository 3 — New project workspace

Local path:

`D:\SanMitra-AgentCloud`

This is the designated workspace for the new AgentCloud initiative.

The founder has already created this folder, and OpenCode has generated existing audit documentation within it.

Do not assume that Git has already been initialised or that application scaffolding exists. Inspect and report the actual state.

## Repository protection policy

The existing unified and SSDV repositories must initially be treated as read-only.

No existing application should be modified, restructured, migrated or redeployed without explicit founder approval.

Existing customers and production applications must not be disrupted.

AgentCloud development should take place primarily within the new AgentCloud workspace.

---

# 4. ORIGINAL BUSINESS OBJECTIVE

The original discussion concerned developing independently monetisable AI agents for accounting, finance, legal and professional business functions.

The founder made the following initial strategic decisions:

- Architecture: Hybrid.
- Target market: India and international markets.
- Initial development priority: Finance.
- Deployment: Cloud-first.
- Investment approach: Low initial investment.
- Business model: Recurring commercial revenue.
- Development model: Solo founder supported by AI coding assistants.

Initially, several agents were proposed, including Bank Reconciliation, CFO, GST, Receivables and Compliance agents.

The founder then pointed out that many of the underlying capabilities already exist within the SanMitra unified repository, SSDV, Virtual CFO and OfficeMitra.

Consequently, the strategy was changed from building entirely new agents to first identifying existing reusable capabilities.

The objective is to commercialise existing intellectual property wherever possible rather than duplicate it.

---

# 5. ORIGINAL OPENCode AUDIT

OpenCode was instructed to conduct a comprehensive read-only audit of the existing repositories.

The audit documentation was created under:

`D:\SanMitra-AgentCloud\docs\00_Existing_Product_Audit`

The initial audit covered:

1. Product inventory.
2. System architecture.
3. Capability classification.
4. AI and automation.
5. Integration and interoperability.
6. Security and compliance.
7. Technical debt.
8. Scalability.
9. Operational runbooks.
10. Product maturity and go-to-market readiness.
11. Competitive positioning.
12. AgentCloud strategic fit and gap analysis.
13. Executive summary and recommendations.
14. Solo Founder Revised Strategy.

The original audit identified approximately:

- 8 products or product initiatives.
- 132 capabilities.
- 9 AI models or model-related implementations.
- 6 workers.
- 7 integrations.
- 21 reusable or adaptable assets.

These figures should be treated as reported audit findings rather than independently established facts.

The initial audit proposed a relatively large development programme involving:

- Approximately 13 months of development.
- Five to six engineers.
- Investment of approximately ₹3–5 crore.
- Early extraction of a shared computation platform.
- Repositioning existing products around AgentCloud.

This approach was rejected as unsuitable for the founder's current business circumstances.

A subsequent Solo Founder Revised Strategy proposed a much smaller investment, no permanent engineering hires and initial commercialisation of SSDV.

However, the underlying audit contained material factual errors regarding existing frontends, tests, billing and CI/CD.

---

# 6. CORRECTED OPENCode AUDIT

The founder challenged the original findings because the existing products already had frontends, testing infrastructure, deployments and release processes.

OpenCode subsequently revised its audit using Git history and public repository evidence.

## 6.1 Unified repository

Reported corrected findings:

- 876 commits.
- Main branch: `main`.
- Release tags include:
  - `backend-v1.2.0`
  - `backend-v1.3.0`
  - `mandirmitra-v1.3.0`
- Latest security and OfficeMitra agent commits dated 4–7 December 2026.
- 596 test files under `tests/`.
- Multi-product React/Vite PWA frontend.
- Existing authentication and multi-tenancy.
- Existing Razorpay billing service.
- Billing webhooks.
- Pricing and entitlement gating.
- i18next frontend internationalisation.
- Security scanning.
- Release versioning and rollback discipline.

Recent work reportedly includes:

- Voucher posting security fixes.
- Log sanitisation.
- OfficeMitra agent runtime.
- Morning Brief.
- LegalMitra citation trust.
- Quantum-readiness checks.

## 6.2 Unified CI/CD workflows

The revised audit identified 15 workflows:

- `ci.yml`
- `codeql.yml`
- `semgrep.yml`
- `security-trivy.yml`
- `global-e2e-playwright.yml`
- `accounting-stability-gate.yml`
- `daily-ops-check.yml`
- `keep-alive.yml`
- `legalmitra-weekly-smoke.yml`
- `mitrabooks-shell-smoke.yml`
- `release-tag.yml`
- `render-deploy.yml`
- `render-staging-autodeploy.yml`
- `vercel-staging-deploy.yml`
- `ci-red-alert.yml`

Release discipline reportedly includes semantic version tags, a VERSION file, preflight checks and rollback to known-good releases.

## 6.3 SSDV repository

Reported corrected findings:

- 15 commits.
- Main branch: `main`.
- Tag: `v1.0.0`.
- Latest desktop installer and licensing commits dated 19 November 2026.
- 65 test files.
- Desktop installer.
- Licensing.
- Trial enforcement.
- Virtual CFO toolkit.
- `desktop.yml` build workflow for Windows and macOS installers.

## 6.4 Deployment

Reported deployment configuration:

- Backend: Render.
- Frontend: Vercel.
- Backend configuration: `render.yaml`.
- Render deployment workflows.
- Vercel staging deployment workflow.
- Vercel API rewrites to Render.
- Hostname-specific frontend routing.
- Existing product subdomains.

## 6.5 Corrected audit claims

| Original incorrect claim         | Corrected finding                                                  |
| -------------------------------- | ------------------------------------------------------------------ |
| No frontend                      | Multi-product React/Vite frontend                                  |
| API-only products                | Existing customer-facing applications                              |
| No tests                         | 596 unified and 65 SSDV test files, plus reported Playwright tests |
| No CI                            | 15 unified workflows and one SSDV workflow                         |
| No billing                       | Razorpay billing, webhooks and entitlement management              |
| No internationalisation          | i18next frontend integration                                       |
| No release discipline            | Semantic versioning, preflight and rollback                        |
| Only SSDV has a usable interface | Existing unified product frontends are present                     |

The audit reported eight Playwright E2E tests separately. Do not double-count these without verifying whether they overlap with the other test counts.

## 6.6 Revised audit documents

OpenCode added:

- `00_Correction_Notice.md`
- `15_GitHub_CI_Evidence.md`

OpenCode also reported revising documents:

01, 02, 03, 05, 07, 09, 10, 11, 12, 13 and 14.

The revised documents supersede the original inaccurate findings.

Read the actual files in the AgentCloud workspace.

Do not rely exclusively on this summary when source-level decisions are required.

## 6.7 Remaining verification requirements

The corrected audit is evidence of substantial engineering activity, but:

- Commit counts do not prove product quality.
- Test file counts do not prove passing tests.
- CI workflow existence does not prove successful CI runs.
- Security scanning does not establish complete security.
- Deployment configuration does not establish operational availability.
- Existing authentication does not automatically establish correct AgentCloud tenant isolation.
- Existing AI safeguards do not establish guaranteed numerical accuracy.
- Existing billing does not automatically establish independent agent subscriptions.

These distinctions must be maintained in all subsequent documentation.

---

# 7. DEPLOYMENT ANOMALY — RESOLVED

The revised audit identified that the following domains had returned the corporate website instead of the expected product workspace:

- `gruhamitra.sanmitratech.in`
- `mandirmitra.sanmitratech.in`

The founder investigated and corrected the problem.

The root cause was Hostinger DNS configuration for the subdomains.

The founder has confirmed that the issue is resolved.

This is no longer an outstanding AgentCloud blocker.

Do not modify DNS, Vercel or production hosting configuration based on the superseded audit finding.

---

# 8. CURRENT COMMERCIAL STATUS

The founder confirmed that existing SanMitra products already have paying customers.

| Product            | Confirmed paying customers |
| ------------------ | -------------------------- |
| LegalMitra         | 1                          |
| MandirMitra        | 1                          |
| GruhaMitra         | 1                          |
| MitraBooks ERP     | Not confirmed              |
| OfficeMitra AI     | Not confirmed              |
| SSDV / Virtual CFO | Not confirmed              |
| Total confirmed    | 3                          |

SanMitra is therefore an early-revenue business, not a completely pre-revenue startup.

Actual monthly recurring revenue, customer acquisition costs, signup counts, trial conversion and retention statistics have not yet been provided.

Do not invent these figures or assume that unconfirmed products have zero customers.

---

# 9. REVISED STRATEGIC DIRECTION

The corrected OpenCode audit recommended selecting the commercial beachhead based on existing traction, improving activation and allowing existing product revenues to fund AgentCloud.

ChatGPT agreed with the commercial discipline but identified an important distinction.

AgentCloud is intended to create an additional business line, not merely increase sales of existing SanMitra applications.

For example:

A business using Tally may not wish to replace its ERP with MitraBooks.

However, the same business may be willing to subscribe to:

- CFO Agent.
- Bank Reconciliation Agent.
- GST Reconciliation Agent.
- MSME Compliance Agent.
- Receivables Agent.

The AgentCloud business opportunity is to provide independent access to these capabilities without requiring customers to migrate their existing accounting systems.

The commercial model must therefore distinguish between:

## Track A — Existing business applications

- Maintain existing products.
- Retain existing customers.
- Improve onboarding.
- Increase customer acquisition.
- Generate recurring revenue.

## Track B — SanMitra AgentCloud

- Independently subscribable AI agents.
- Reuse existing financial and professional intelligence.
- Support external accounting systems.
- Generate additional recurring revenue.
- Develop one commercial agent at a time.

Both tracks may share technology but should maintain independent commercial identities.

Independent commercialisation does not necessarily require independent codebases for every capability.

---

# 10. MASTER STRATEGY v1.0

ChatGPT prepared Document 16 — SanMitra AgentCloud Master Strategy v1.0 on 10 December 2026.

The document identifier is:

`SMAC-STR-001`

The strategy has been prepared for founder approval.

The founder subsequently asked whether Codex could be used to start building.

This indicates the intention to proceed with Codex-led engineering preparation. It does not constitute unrestricted authorisation for production implementation or approval of every proposed commercial assumption.

## 10.1 Vision

Establish SanMitra AgentCloud as a trusted digital workforce for accounting, finance, compliance, legal and business administration.

## 10.2 Mission

Make professional-grade business intelligence and workflow automation accessible to SMEs, accounting firms and professional practices through affordable, specialised AI agents.

## 10.3 Proposed brand

**SanMitra AgentCloud**

Proposed tagline:

**Your Intelligent Digital Workforce**

Proposed positioning:

Accurate by design. Intelligent by capability. Accountable by architecture.

Branding remains subject to final founder approval.

## 10.4 Strategic principles

- Reuse before rebuilding.
- Commercial value before platform complexity.
- Independent access to agent capabilities.
- Financial accuracy.
- Traceability and accountability.
- Low initial investment.
- Revenue-driven expansion.
- Cloud-first commercial deployment.
- Hybrid technical architecture.
- One primary commercial agent development track at a time.
- Protection of existing SanMitra products.

---

# 11. TARGET CUSTOMERS AND GEOGRAPHIC STRATEGY

## Initial customers

- Chartered Accountant firms.
- Small and medium enterprises.
- Finance managers.
- Outsourced CFO professionals.
- Accounting and bookkeeping firms.

## Subsequent customers

- Legal professionals.
- Temple trusts.
- Residential associations.
- International accounting firms.
- Enterprise customers.

## Geographic strategy

The original founder decision was to address both India and international markets.

The proposed execution sequence is:

1. India-first commercial launch.
2. Singapore as a candidate international market.
3. USA, Canada and UK as subsequent expansion opportunities.

The geographic sequence beyond India is a recommendation, not a final approved commitment.

Architecture should accommodate:

- Multiple currencies.
- Multiple financial years.
- Multiple languages.
- Different accounting frameworks.
- Jurisdiction-specific statutory requirements.
- Country-specific tax and compliance rules.

International architectural readiness must not be represented as validated international statutory compliance.

---

# 12. PROPOSED AGENT PORTFOLIO

## Priority 1

1. SanMitra CFO Agent.
2. SanMitra Business Brief Agent.

Business Brief should initially be considered part of the CFO Agent package rather than a completely separate development programme.

## Priority 2

3. Bank Reconciliation Agent.
4. GST Reconciliation Agent.
5. MSME Compliance Agent.
6. Receivables Agent.

## Priority 3

7. Cash Flow Agent.
8. Financial Forensics Agent.
9. Accounts Payable Agent.
10. Audit Assistant Agent.
11. Legal Research Agent.
12. Legal Drafting Agent.
13. Legal Practice Agent.

## Priority 4

14. Temple Administration Agent.
15. Housing Society Agent.

## Future

16. Cybersecurity Agent.
17. Additional specialised professional agents.

This is a strategic portfolio, not authorisation to build all agents.

The first agent selection remains subject to technical reuse feasibility, customer demand and founder approval.

---

# 13. PROPOSED FIRST COMMERCIAL PRODUCT

## SanMitra CFO Agent

Product proposition:

**Financial intelligence without changing your accounting software.**

Target customers:

- SMEs.
- Chartered Accountant firms.
- Finance managers.
- Outsourced CFO professionals.

The CFO Agent should leverage:

- Virtual CFO.
- OfficeMitra AI.
- SSDV analytics.
- Financial health engines.
- Existing cash flow forecasting.
- Financial risk analysis.
- Tally data ingestion.
- Existing agent execution runtime.
- Business Morning Brief.

The rationale is to convert existing financial intelligence into a commercially independent cloud offering.

The first product should not require customers to purchase MitraBooks ERP.

## 13.1 Proposed MVP capabilities

- Independent customer registration.
- Company workspace.
- Excel and CSV accounting data imports.
- Tally export ingestion.
- MitraBooks integration through existing interfaces.
- Financial data validation.
- Financial health dashboard.
- Revenue and profitability analysis.
- Liquidity analysis.
- Working capital analysis.
- Receivables ageing.
- Payables ageing.
- Inventory analysis where data is available.
- 30/60/90-day cash flow forecasts.
- Financial risk alerts.
- Business Morning Brief.
- Ask Your CFO functionality.
- Evidence-linked AI observations.
- Management action recommendations.
- Downloadable management reports.
- Controlled CA firm multi-client workspace.
- Independent subscription and entitlement management.
- Financial calculation and agent activity audit history.

This is a proposed scope. The detailed PRD must prioritise the smallest commercially useful vertical slice.

## 13.2 MVP exclusions

The CFO Agent must not initially:

- Post accounting entries autonomously.
- Modify accounting records.
- Execute bank payments.
- File statutory returns.
- Make autonomous investment decisions.
- Represent itself as a qualified human CFO.
- Provide unsupported financial or statutory conclusions.

The product provides professional decision support.

---

# 14. TECHNOLOGY ARCHITECTURE STRATEGY

The proposed architecture is hybrid and reuse-first.

Logical layers:

1. Customer portal.
2. Commercial and identity layer.
3. Agent orchestration layer.
4. Secure API and adapter layer.
5. Existing financial computation services.
6. Data connectivity layer.
7. Security, monitoring and governance.

## 14.1 Customer portal

Potential responsibilities:

- Agent catalogue.
- Customer onboarding.
- Subscription management.
- Company workspace.
- Agent dashboard.
- Reports.
- Notifications.
- Agent execution history.

Reuse existing React/Vite components wherever practical.

## 14.2 Commercial and identity layer

Potential responsibilities:

- Authentication.
- Tenant management.
- Company management.
- Role-based permissions.
- Subscription management.
- Razorpay integration.
- Agent entitlements.
- Usage quotas.
- Trial management.

Evaluate existing unified services before implementing new ones.

## 14.3 Agent orchestration layer

Potential responsibilities:

- Agent registry.
- Execution runtime.
- Scheduling.
- Job management.
- Execution history.
- Approval workflows.
- Audit events.
- Error handling.
- Cost tracking.

Evaluate the existing OfficeMitra runtime first.

## 14.4 Financial computation layer

Reuse existing deterministic financial engines from:

- Unified repository.
- SSDV.
- Virtual CFO.
- OfficeMitra.

Do not rebuild existing accounting or financial calculation engines without establishing a genuine functional gap.

## 14.5 Canonical data layer

Investigate the existing BusinessSnapshot or equivalent canonical financial data structures.

Evaluate:

- Chart of accounts mapping.
- Trial balance.
- General ledger.
- Receivables.
- Payables.
- Bank balances.
- Inventory.
- Financial statements.
- Reporting periods.
- Company identifiers.
- Currency.
- Data provenance.

The actual schema must be established from existing source code.

## 14.6 Connector strategy

Initial proposed connectors:

- Excel.
- CSV.
- Tally export.
- MitraBooks API or snapshot.

Future connectors:

- QuickBooks.
- Zoho Books.
- Xero.
- Other accounting and ERP systems.

Do not assume that every existing connector is production-ready.

## 14.7 Reuse decision hierarchy

Apply the following order:

1. Reuse existing API.
2. Create a lightweight adapter.
3. Extend an existing service with approval.
4. Extract a shared module only when justified.
5. Develop a new component only when no suitable existing capability exists.

Do not undertake a complete shared computation library extraction as an initial activity.

## 14.8 Deployment strategy

Existing infrastructure reportedly includes:

- Render.
- Vercel.
- MongoDB.
- PostgreSQL.
- GitHub Actions.
- Hostinger DNS.

The final AgentCloud deployment topology is not yet approved.

Evaluate reuse of existing infrastructure against security, tenant isolation, operating cost and production reliability.

Do not provision new infrastructure during planning.

---

# 15. AI MODEL STRATEGY

AgentCloud should remain model-independent.

The commercial application should use an appropriately controlled provider interface.

Potential development environment capabilities include:

- Codex.
- Google Antigravity.
- OpenCode.
- Claude Code.
- Local Ollama.
- FreeLLMAPI.

The founder has previously configured local models including:

- `llama3.1:8b`
- `qwen3:8b`
- `gemma3:12b`
- `nomic-embed-text`

These are available development resources, not automatically approved production models.

The founder's computer is a Dell Latitude 5420 with approximately:

- Intel Core i5-1145G7.
- 16 GB RAM.
- Intel Iris Xe graphics.

Do not assume that this computer is suitable for hosting production inference.

Distinguish between AI coding tools and AI models used within commercial applications.

Production customer data must not be sent through unverified free-model aggregators.

Evaluate provider terms, data retention, privacy, commercial-use permissions, reliability and costs before approval.

Avoid building a complex universal AI gateway initially.

---

# 16. FINANCIAL ACCURACY AND AI GOVERNANCE

Financial accuracy is a principal product differentiator.

Mandatory principles:

- Financial figures must come from deterministic calculations.
- AI must interpret and explain verified financial information.
- AI must not invent financial figures.
- Missing information must be disclosed.
- Forecast assumptions must be visible.
- Financial calculations must be traceable to source data.
- Recommendations must reference supporting evidence.
- AI-generated outputs must be validated.
- Accounting records must not be silently altered.
- Changes to financial calculation logic require explicit review and regression testing.

Do not claim that AI cannot hallucinate merely because guardrails exist.

Verify actual behaviour through adversarial and numerical acceptance tests.

## Agent permission levels

L0 — Read and analyse.

L1 — Recommend.

L2 — Prepare outputs for human approval.

L3 — Execute after explicit human approval.

L4 — Restricted autonomous execution, deferred to future versions.

The CFO Agent should initially operate primarily at L0 and L1, with selected L2 capabilities.

---

# 17. SECURITY AND COMMERCIAL LAUNCH REQUIREMENTS

The following controls are mandatory before commercial launch:

1. Tenant isolation.
2. Client-company isolation.
3. Role-based access.
4. Least-privilege permissions.
5. Financial calculation regression tests.
6. Encryption in transit.
7. Encryption at rest.
8. AI grounding and numerical validation.
9. Prompt-injection safeguards.
10. Malicious document safeguards.
11. Customer consent.
12. Data retention and deletion.
13. Agent execution audit trail.
14. Backup and restoration.
15. AI usage limits.
16. Cost controls.
17. Error monitoring.
18. Incident response.
19. Applicable DPDP and contractual obligations.
20. Production rollback procedures.

Security claims must be evidence-based.

Important distinctions:

- Append-only logs are not necessarily tamper-proof.
- JWT secrets do not establish post-quantum security.
- Existing encryption implementations require verification.
- Database isolation must be tested with negative and adversarial cases.
- CI security scanning does not establish certification.
- Existing financial compliance functionality does not prove complete statutory compliance.

No unsupported security, compliance or certification claims are permitted.

---

# 18. COMMERCIAL MODEL

The proposed business model is recurring subscriptions.

Indicative CFO Agent pricing:

## Starter

₹999 per month.

Potential scope:

- One company workspace.
- Supported accounting data imports.
- Financial health dashboard.
- Monthly report.
- Limited AI-assisted queries.

## Professional

₹2,499 per month.

Potential scope:

- Starter capabilities.
- Cash flow forecasting.
- Working capital intelligence.
- Business Brief.
- Financial risk alerts.
- Enhanced management reporting.

## CA and Advisory Firm

₹4,999 per month onwards.

Potential scope:

- Professional capabilities.
- Up to five client companies initially.
- Multi-client dashboard.
- Client-specific reports.
- Firm administration.
- Additional company subscriptions.

These are proposed prices for customer validation.

Do not hard-code them as final commercial terms without approval.

Additional revenue opportunities:

- Annual subscriptions.
- Assisted onboarding.
- Additional company subscriptions.
- Premium agents.
- Agent bundles.
- Custom reports.
- CA referral programmes.
- Future white-label licensing.
- Future embedded agent APIs.

---

# 19. INVESTMENT FRAMEWORK

The founder wishes to maintain low initial investment and expand through revenue.

Proposed incremental monthly expenditure:

| Category                | Minimum | Maximum |
| ----------------------- | ------- | ------- |
| AI development tools    | ₹0      | ₹3,000  |
| AI inference APIs       | ₹500    | ₹2,000  |
| Cloud infrastructure    | ₹1,500  | ₹4,000  |
| Monitoring and backups  | ₹0      | ₹1,000  |
| Email and notifications | ₹0      | ₹500    |
| Contingency             | ₹1,000  | ₹2,000  |
| Total                   | ₹3,000  | ₹12,500 |

Proposed 90-day incremental budget:

₹9,000–₹37,500.

These estimates exclude founder remuneration, taxation, legal expenses, independent security assessments and specialist contractor costs.

They are planning assumptions, not approved expenditure authorisation.

No permanent engineering recruitment is planned initially.

---

# 20. COMMERCIAL TARGETS

Proposed management targets:

| Metric                            | Day 90  | Month 6 | Month 12  |
| --------------------------------- | ------- | ------- | --------- |
| Existing product paying customers | 10      | 20      | 40        |
| AgentCloud paying subscriptions   | 3–5     | 15–20   | 40–60     |
| Commercial agent offerings        | 1       | 1–2     | 3–5       |
| AgentCloud MRR                    | ₹10,000 | ₹30,000 | ₹1,00,000 |
| CA design partners                | 3–5     | 5–8     | 10–15     |

These are aspirational management targets, not revenue forecasts or actual customer commitments.

Progress must be determined by customer demand, technical readiness, retention, operating costs and support requirements.

---

# 21. GO-TO-MARKET STRATEGY

Initial customer acquisition should be founder-led.

Priority channels:

- Chartered Accountant network.
- Professional contacts.
- LinkedIn.
- Existing SanMitra customers.
- SanMitra website.
- YouTube.
- Product demonstrations.
- Professional associations.
- Referral partnerships.

The founder already publishes OfficeMitra Finance Insights articles.

Topics include:

- Profit is Vanity, Cash is Reality.
- Working Capital Explained.
- Why Growing Businesses Run Out of Cash.
- The Hidden Cost of Inventory.
- Your Biggest Customer May Also Be Your Biggest Risk.
- The Supplier Who Quietly Financed Your Business.
- The Budget Nobody Believed.

These provide a natural educational and product demonstration channel for the CFO Agent.

The proposed initial customer acquisition funnel is:

- 100 qualified prospects.
- 30 meaningful conversations.
- 20 product demonstrations.
- 5 design partners.
- 3 paying AgentCloud customers.

These are targets rather than measured conversion statistics.

The initial CA design partner programme should evaluate:

- Time saved.
- Financial accuracy.
- Reporting usefulness.
- Onboarding effort.
- Support requirements.
- Willingness to pay.

Avoid unlimited custom development for individual pilot customers.

---

# 22. REMAINING BUSINESS AND TECHNOLOGY GAPS

The corrected OpenCode audit identified:

1. Product activation and conversion analytics are not adequately instrumented.
2. Customer support is largely manual and founder-dependent.
3. Application-level observability is limited.
4. MandirMitra, GruhaMitra and OfficeMitra reportedly lack published pricing.
5. SSDV requires adaptation for secure hosted multi-tenant use.

Additional AgentCloud-specific gaps requiring validation:

- Independent agent onboarding.
- Independent subscriptions.
- Agent-specific entitlements.
- External accounting data connectivity.
- Secure cloud execution of financial engines.
- Multi-client accounting firm workspaces.
- AI usage measurement.
- Customer-level cost monitoring.
- Financial data provenance.
- Automated operational monitoring.

The absence of a particular monitoring library does not automatically establish the absence of all observability.

Inspect existing mechanisms before introducing new dependencies.

---

# 23. NINETY-DAY ROADMAP

## Weeks 1–2

- Project foundation.
- Master Strategy.
- Master PRD.
- Technical architecture.
- Reuse validation planning.
- Customer discovery.

## Weeks 3–4

- Technical proof of concept.
- Independent financial data ingestion.
- Existing financial computation reuse.
- Canonical data mapping.
- Financial accuracy verification.

## Weeks 5–7

- Minimum CFO Agent workspace.
- Financial dashboard.
- Business Brief.
- Reports.
- Agent entitlement controls.

## Weeks 6–8

- Security testing.
- Tenant isolation.
- Financial regression testing.
- AI accuracy.
- Backup restoration.
- Staging validation.

## Weeks 9–11

- Controlled customer pilots.
- CA design partner programme.
- Customer feedback.
- Onboarding improvements.

## Weeks 12–13

- Paid conversion.
- Commercial launch subject to acceptance gates.
- Operating cost assessment.
- Selection of subsequent development priorities.

The schedule is provisional and must be revised if technical or commercial blockers arise.

---

# 24. TWELVE-MONTH ROADMAP

## Quarter 1

CFO Agent MVP, Business Brief, independent subscriptions and commercial validation.

## Quarter 2

Improve the CFO Agent and evaluate either Bank Reconciliation or GST Reconciliation as the next commercial offering.

## Quarter 3

Evaluate MSME Compliance, Receivables and further financial automation.

## Quarter 4

Evaluate Legal Agents, additional accounting connectors and international pilots.

Expansion is conditional on customer demand and revenue.

---

# 25. EXPLICITLY DEFERRED DEVELOPMENT

Do not initially build:

- Universal AI chatbot platform.
- AI model aggregator offering hundreds of models.
- General-purpose AI workspace.
- Agent marketplace.
- Third-party developer SDK.
- Visual workflow builder.
- Large-scale microservices migration.
- Complete SSDV cloud migration.
- Complete financial computation library extraction.
- Kubernetes infrastructure.
- Multi-region infrastructure.
- Autonomous financial transactions.
- Proprietary foundation model training.
- Permanent engineering team.
- Unnecessary custom billing infrastructure.

The founder previously discussed a separate multi-model aggregation business concept. That concept must not be confused with AgentCloud.

AgentCloud is a specialised professional AI agent business.

---

# 26. DEVELOPMENT TOOLS AND RESPONSIBILITIES

The original proposal divided development between OpenCode and Google Antigravity.

The founder subsequently asked whether Codex could be used as the primary development tool.

The revised recommendation is:

## Codex

Primary engineering agent.

Responsibilities:

- Architecture.
- Backend development.
- Frontend development.
- Integration.
- Testing.
- Documentation.
- Implementation planning.
- Technical troubleshooting.

## ChatGPT

Strategic and business planning.

Responsibilities:

- Business strategy.
- Product requirements.
- Commercial planning.
- Development prompts.
- Architecture review.
- Milestone review.
- Founder-facing explanations.

## Google Antigravity

Independent implementation review, frontend review, UI/UX and browser testing.

## OpenCode

Independent code audit, repository analysis and alternative implementation review.

## GitNexus

Codebase relationships and dependency analysis where useful.

Avoid multiple coding agents independently modifying the same files simultaneously.

Codex should be the primary engineering agent, with other tools providing targeted independent verification.

---

# 27. DEVELOPMENT GOVERNANCE

Every significant development assignment must follow:

1. Approved requirements.
2. Existing capability inspection.
3. Implementation plan.
4. Affected file and dependency identification.
5. Founder approval.
6. Controlled implementation.
7. Automated testing.
8. Independent review.
9. Staging validation.
10. Founder acceptance.
11. Controlled production release.
12. Rollback readiness.

Maintain:

- AGENTS.md.
- README.md.
- GOALS.md.
- PLANS.md.
- Architecture decision records.
- Risk register.
- Decision register.
- Development log.
- Test evidence.
- Acceptance criteria.

Never silently modify existing financial logic.

Never deploy unreviewed changes.

Never expose credentials or production customer data.

Never claim completion without evidence.

---

# 28. STRATEGIC DECISION REGISTER

The following decisions were proposed in the Master Strategy.

STR-001 — Establish AgentCloud as a separate business line.

STR-002 — Preserve existing SanMitra products and brands.

STR-003 — Adopt hybrid, reuse-first architecture.

STR-004 — Adopt cloud-first commercial deployment.

STR-005 — Finance and accounting as initial domain.

STR-006 — CFO Agent as first commercial offering.

STR-007 — Bundle Business Brief into CFO Agent initially.

STR-008 — Target CA firms and SMEs.

STR-009 — India-first launch with international expansion.

STR-010 — Solo founder with AI-assisted development.

STR-011 — Proposed 90-day incremental budget of ₹9,000–₹37,500.

STR-012 — One primary agent development track at a time.

STR-013 — No disruptive compute extraction or product migration.

STR-014 — Mandatory financial and security acceptance gates.

STR-015 — Revenue-driven expansion and recruitment.

Distinguish between founder-confirmed strategic direction and ChatGPT-proposed execution details.

Do not mark every proposed decision as formally approved merely because it appears in this document.

---

# 29. PROJECT DOCUMENTATION STRUCTURE

Proposed documentation structure:

```
D:\SanMitra-AgentCloud\
|
|-- AGENTS.md
|-- README.md
|-- GOALS.md
|-- PLANS.md
|
|-- docs\
    |
    |-- 00_Existing_Product_Audit\
    |   |-- 00_Correction_Notice.md
    |   |-- Existing audit documents 01–14
    |   |-- 15_GitHub_CI_Evidence.md
    |
    |-- 00_Project_Foundation\
    |   |-- 00_Project_Onboarding_Report.md
    |   |-- 01_Engineering_Governance.md
    |   |-- 02_Development_Phases.md
    |   |-- 03_Decision_Register.md
    |   |-- 04_Risk_Register.md
    |   |-- 05_Open_Questions.md
    |   |-- 06_Development_Log.md
    |
    |-- 01_Strategy\
    |   |-- 16_AgentCloud_Master_Strategy_v1.0.md
    |
    |-- 02_Product_Requirements\
    |   |-- 17_AgentCloud_Master_PRD_v1.0.md
    |   |-- 19_CFO_Agent_PRD_v1.0.md
    |
    |-- 03_Architecture\
    |   |-- 18_AgentCloud_Technical_Architecture.md
    |
    |-- 04_Quality_and_Security\
    |   |-- 20_QA_Acceptance_Framework.md
    |
    |-- 05_Commercial\
    |   |-- 21_Monetisation_and_GTM_Plan.md
    |
    |-- 06_Development\
        |-- 22_Development_Execution_Plan.md
```

The actual application source structure must be determined during technical architecture planning.

Do not create unnecessary application scaffolding.

---

# 30. DEVELOPMENT PHASES

Phase 0 — Project onboarding and engineering foundation.

Phase 1 — Master PRD and technical architecture.

Phase 2 — Existing capability reuse and integration validation.

Phase 3 — Independent financial data ingestion.

Phase 4 — CFO Agent financial intelligence.

Phase 5 — Customer workspace and dashboard.

Phase 6 — Business Brief integration.

Phase 7 — Subscription and entitlement management.

Phase 8 — Security, financial accuracy and regression testing.

Phase 9 — Staging deployment and controlled customer pilots.

Phase 10 — Commercial launch.

Each phase must have:

- Objectives.
- Scope.
- Dependencies.
- Deliverables.
- Acceptance criteria.
- Risks.
- Test requirements.
- Approval gates.

---

# 31. STRATEGIC APPROVAL GATES

G0 — Master Strategy approved.

G1 — Existing financial engine reuse demonstrated independently of MitraBooks.

G2 — MVP and mandatory technical acceptance criteria satisfied.

G3 — Commercial validation through paying customers or equivalent validated demand.

G4 — Operating costs and customer support remain sustainable.

G5 — First agent stable and demand for the second agent established.

G6 — Shared infrastructure expansion justified by repeated requirements.

G7 — Recruitment or specialist contractor expenditure justified by recurring revenue and workload.

Do not progress automatically when a gate has not been satisfied.

---

# 32. CURRENT PROJECT STATUS

Completed or reported completed:

- Initial business concept.
- Existing product audit.
- Corrected OpenCode audit.
- Solo Founder Revised Strategy.
- DNS issue resolution.
- Preliminary commercial baseline.
- Master Strategy v1.0 draft.
- Recommendation to use Codex as primary engineering agent.

Pending:

- Review of actual revised audit files by Codex.
- Project foundation documentation.
- Formal strategy approval register.
- Master PRD v1.0.
- Technical architecture.
- Exact reusable component contracts.
- CFO Agent detailed PRD.
- QA and acceptance framework.
- Commercial execution plan.
- Application implementation.
- Staging and commercial deployment.

No AgentCloud application implementation has yet been authorised through this handover.

---

# 33. IMMEDIATE ASSIGNMENT FOR CODEX

Begin Phase 0 — Project Onboarding and Engineering Foundation.

## Step 1 — Inspect workspace

Inspect:

`D:\SanMitra-AgentCloud`

Determine:

- Existing directory structure.
- Existing documentation.
- Git repository status.
- Existing configuration.
- Existing project instructions.
- Existing application source code, if any.

## Step 2 — Review existing audit documentation

Read all available documents under:

`D:\SanMitra-AgentCloud\docs\00_Existing_Product_Audit`

Give precedence to:

- Correction Notice.
- Revised audit documents.
- GitHub and CI evidence.
- Corrected Solo Founder Strategy.

Do not repeat the complete repository audit.

Identify only unresolved contradictions and targeted verification requirements.

## Step 3 — Inspect existing repositories in read-only mode

Inspect:

`D:\sanmitra_unified-Next`

`D:\SSDV`

Record:

- Git status.
- Current branch.
- Current commit identifier.
- Relevant repository instructions.
- High-level reusable component locations.
- Access restrictions.

If access outside the AgentCloud workspace requires permission, request only the necessary read access.

Do not change sandbox settings or request unrestricted system access unnecessarily.

## Step 4 — Establish project foundation

Create or carefully update:

- AGENTS.md
- README.md
- GOALS.md
- PLANS.md
- docs/00_Project_Foundation/00_Project_Onboarding_Report.md
- docs/00_Project_Foundation/01_Engineering_Governance.md
- docs/00_Project_Foundation/02_Development_Phases.md
- docs/00_Project_Foundation/03_Decision_Register.md
- docs/00_Project_Foundation/04_Risk_Register.md
- docs/00_Project_Foundation/05_Open_Questions.md
- docs/00_Project_Foundation/06_Development_Log.md

Also preserve this consolidated handover as:

`docs/00_Project_Foundation/07_Consolidated_ChatGPT_Project_Handover.md`

Prepare Document 16 in the strategy folder using this handover as a reference, clearly marking proposed decisions and assumptions.

Preserve useful existing content.

Do not overwrite revised audit evidence.

## Step 5 — Prepare targeted reuse validation plan

Identify what must be verified for:

- Virtual CFO.
- OfficeMitra agent runtime.
- Business Morning Brief.
- BusinessSnapshot.
- SSDV financial analytics.
- Tally ingestion.
- Financial health engine.
- Receivables ageing.
- Payables ageing.
- Cash flow forecasting.
- Bank reconciliation.
- GST reconciliation.
- MSME compliance.
- Authentication.
- Tenant isolation.
- Billing.
- Entitlements.
- Existing frontend components.

For each capability, plan to establish:

- Exact source file.
- Existing function or class.
- Existing API endpoint.
- Input contract.
- Output contract.
- Authentication requirements.
- Tenant dependencies.
- External dependencies.
- Existing tests.
- Reuse approach.
- Independent commercialisation feasibility.
- Remaining gaps.

Do not implement these integrations during Phase 0.

## Step 6 — Report and stop

Provide a founder-facing completion report containing:

1. Workspace assessment.
2. Documentation reviewed.
3. Files created or updated.
4. Existing repository Git status before and after.
5. Corrected technical understanding.
6. Critical reuse opportunities.
7. Proposed development phases.
8. Outstanding decisions.
9. Technical risks.
10. Commercial risks.
11. Blockers.
12. Recommended next action.

Confirm whether either existing repository was modified.

Stop after Phase 0 and await founder approval.

---

# 34. STRICT PHASE 0 RESTRICTIONS

During this assignment, do not:

- Modify existing product repositories.
- Create application source code.
- Install dependencies.
- Initialise Git without approval.
- Create Git branches.
- Commit or push code.
- Access production databases.
- Inspect secret values.
- Inspect actual customer records.
- Modify production infrastructure.
- Change DNS.
- Deploy applications.
- Change financial calculation logic.
- Extract shared computation libraries.
- Begin application implementation.
- Automatically proceed to Phase 1.

Only project planning, documentation and read-only engineering assessment are authorised.

---

# 35. FINAL GOVERNING PRINCIPLE

SanMitra AgentCloud must not become an unnecessarily complex technology platform that takes months to build before acquiring customers.

The objective is to convert existing SanMitra intellectual property into independently monetisable professional AI agents.

Preserve existing products.

Reuse proven capabilities.

Validate financial accuracy.

Protect customer data.

Develop one commercial offering at a time.

Establish paying customers.

Expand through revenue.

**Build the business through agents. Build the platform through the business.**

---

END OF CONSOLIDATED PROJECT HANDOVER

Acknowledge this document, inspect the existing AgentCloud workspace and begin the authorised Phase 0 assignment.

Do not ask for the original ChatGPT conversation link again. This handover provides the relevant consolidated project context. Where exact technical evidence is needed, consult the existing repository source and audit documentation.

Stop after completing Phase 0 and submit the completion report for founder review.

## **What you should do now**

1. Open Codex in the `D:\SanMitra-AgentCloud` workspace.
2. Copy the entire handover document above.
3. Paste it into the existing Codex conversation.
4. Allow Codex to complete Phase 0.
5. Share its completion report with me.

## **How we will maintain continuity going forward**

Rather than repeatedly transferring long ChatGPT conversations, we will maintain permanent project documentation.

| File                                          | Purpose                               |
| --------------------------------------------- | ------------------------------------- |
| `AGENTS.md`                                   | Permanent engineering instructions    |
| `GOALS.md`                                    | Business objectives                   |
| `PLANS.md`                                    | Development roadmap                   |
| `07_Consolidated_ChatGPT_Project_Handover.md` | Complete consolidated project history |
| `03_Decision_Register.md`                     | Approved and proposed decisions       |
| `04_Risk_Register.md`                         | Outstanding risks                     |
| `06_Development_Log.md`                       | Progress across coding sessions       |
| Master PRD                                    | Functional requirements               |
| Technical Architecture                        | Engineering design                    |

This will allow Codex, OpenCode and Antigravity to work from the same documented foundation, regardless of whether they can access our ChatGPT conversations.

**Important:** The handover consolidates the relevant discussions and decisions rather than reproducing every message verbatim. I have distinguished reported audit findings from verified facts, and proposed pricing, budgets and development decisions from formally approved requirements. Codex must validate these against the actual local documentation and source code.

We will proceed with **Document 17 — Master PRD v1.0** after reviewing Codex's Phase 0 completion report.