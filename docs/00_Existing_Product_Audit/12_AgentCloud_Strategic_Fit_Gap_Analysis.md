# AgentCloud Strategic Fit & Gap Analysis

> **Solo-founder revision**: The 5–6 engineer, 13-month plan in §5 is superseded by `14_Solo_Founder_Revised_Strategy.md`, which re-sequences the same asset mapping as capability accretion driven by paying customers.

## SanMitra Technologies — Mapping Existing Assets to AgentCloud Vision

---

## 1. AgentCloud Vision (Inferred)

Based on the audit context, **AgentCloud** is envisioned as:
> **A unified, multi-tenant AI agent platform that connects to any accounting/ERP/data source via canonical connectors, runs deterministic compute + AI agents, and delivers insights/workflows/actions across SanMitra products and 3rd-party systems.**

**Core Pillars**:
1. **Canonical Connectors** — Standardized adapters for Tally, Zoho, QuickBooks, Xero, SAP, custom APIs
2. **Universal Agent Runtime** — Schedule, execute, monitor agents across tenants
3. **Deterministic Compute Layer** — Shared financial/legal/compliance compute (KPIs, forecasts, reconciliations)
4. **AI Orchestration** — Model routing, guardrails, narration, citations, cost control
5. **Multi-Product Workflow Engine** — Cross-domain workflows (Legal → GST → Cash → Brief)
6. **Developer Platform** — SDK for custom agents, connectors, workflows

---

## 2. Asset Mapping: Existing → AgentCloud

### 2.1 Directly Reusable (High Value, Low Effort)

| Existing Asset | AgentCloud Role | Reuse Strategy |
|----------------|-----------------|----------------|
| **Canonical Business Snapshot** (`snapshot.py`) | Universal data contract for all agents | **Extract as `sanmitra-agentcloud-core` package** — source-agnostic schema |
| **MitraBooks Source Adapter** (`mitrabooks.py`) | Reference connector implementation | **Generalize to `BaseConnector` interface** — plugin architecture |
| **Agent Runtime** (`runtime.py`, `worker.py`) | Core agent orchestration | **Extract as `sanmitra-agent-runtime`** — add plugin SDK, versioning |
| **Morning Brief Agent** (`morning_brief.py`) | Flagship agent template | **Template-ize** — configurable sections, multi-language |
| **Compliance Calendar** (`compliance_calendar.py`) | Reusable compliance engine | **Extract as `sanmitra-compliance-engine`** — rule-based, extensible |
| **Financial Health Compute** (`financial_health.py`) | Deterministic KPI engine | **Extract as `sanmitra-compute/financial`** — pure functions, tested |
| **Cash Flow Forecast Compute** (`cash_flow_forecast.py`) | Deterministic forecasting engine | **Extract as `sanmitra-compute/forecast`** — pure functions, tested |
| **Legal Proactive Alerts** (`proactive_service.py`) | Alert evaluation framework | **Generalize to `AlertEngine`** — pluggable evaluators |
| **Legal Workflow Engine** (`workflow_service.py`, `workflow_definitions.py`) | Multi-step workflow orchestrator | **Extract as `sanmitra-workflow-engine`** — declarative, human-gated |
| **Hybrid Legal Research** (`workflow_adapters.py`, `legal_compat/service.py`) | RAG + Web + LLM pattern | **Extract as `sanmitra-research`** — provider-agnostic |
| **SSDV MIS Snapshot** (`kpis.py` — `MisSnapshot`) | Comprehensive financial metrics | **Merge with Financial Health** — single source of truth |
| **SSDV Cash Forecast** (`forecast.py` — `CashForecast`) | Multi-horizon forecasting | **Merge with Cash Flow Forecast** — single source of truth |
| **SSDV Ask Engine** (`ask/__init__.py`) | NLQ over financial data | **Port to AgentCloud** — cloud LLM, multi-tenant, canonical snapshot |
| **SSDV Tally Connector** (`tally_http.py`, `tally_daybook.py`) | Reference ERP connector | **Generalize to `ERPConnector` base class** |
| **SSDV Forensics** (`msme_43bh.py`, `gstr2b_recon.py`) | Compliance/forensic agents | **Wrap as agents** — scheduled, alerting, reporting |

### 2.2 Adaptable (Medium Effort)

| Existing Asset | AgentCloud Role | Adaptation Needed |
|----------------|-----------------|-------------------|
| **Multi-Tenant Context** (`app/core/tenants/`) | Platform tenancy | Add organization/workspace hierarchy, SSO |
| **Feature Flag System** (`config.py`) | Agent/feature rollout | Migrate to dedicated flag service (LaunchDarkly-style) |
| **Audit Logging** (`app/core/audit/`) | Platform audit trail | Add structured events, correlation IDs |
| **Delivery Channels** (`office_ai/agents/delivery.py`) | Notification fabric | Add Slack, Teams, Webhook, Push providers |
| **RAG Pipeline** (`rag/service.py`) | Knowledge retrieval service | Multi-tenant, provider-agnostic, scaling |
| **Mandir/Gruha Ledger Posting** | Cross-system transaction pattern | Implement **Saga/Outbox pattern** for reliability |

### 2.3 Not Directly Reusable (Gaps)

| Gap | Description | Priority |
|-----|-------------|----------|
| **Connector SDK / Marketplace** | No framework for 3rd-party connectors | 🔴 Critical |
| **Agent SDK / Marketplace** | No framework for custom agents | 🔴 Critical |
| **Visual Workflow Builder** | Legal workflows are code-only | 🟠 High |
| **Multi-Source Snapshot Fusion** | Only MitraBooks adapter exists | 🟠 High |
| **Agent Observability** | No tracing, metrics, debugging UI | 🟠 High |
| **AI Gateway / Router** | Direct Anthropic/Gemini/Ollama calls | 🟠 High |
| **Cost Tracking & Quotas** | Heuristic constants only | 🟡 Medium |
| **Multi-Language (UI)** | i18next present; translation coverage incomplete | 🟡 Medium |
| **Agent/Admin Console** | Product PWAs exist; tenant/agent config UX depth unverified | 🟡 Medium |
| **Billing/Entitlements** | Razorpay billing + entitlement gating exist; dunning/plan-change/refund edges need review | 🟡 Medium |
| **SSO / SCIM** | Google OAuth only | 🟡 Medium |
| **Data Residency / Regions** | Single region | 🟢 Low |
| **Custom Domain / White-label** | Not supported | 🟢 Low |

---

## 3. Gap Analysis by AgentCloud Pillar

### Pillar 1: Canonical Connectors
| Requirement | Current State | Gap | Effort |
|-------------|---------------|-----|--------|
| **Connector Interface** | `mitrabooks.py` pattern (ad-hoc) | No formal interface, no lifecycle | Medium |
| **Tally Connector** | ✅ SSDV (full) | Needs multi-tenant, async, monitoring | Low |
| **Zoho Books** | ❌ | Full build | High |
| **QuickBooks/Xero** | ❌ | Full build | High |
| **SAP/NetSuite** | ❌ | Full build | Very High |
| **Custom REST/GraphQL** | ❌ | Generic HTTP connector | Medium |
| **Database (PG/MySQL)** | ❌ | Direct SQL connector | Medium |
| **File (CSV/Excel/JSON)** | ✅ Bank recon CSV | Generic file connector | Low |
| **Connector Registry** | ❌ | Discovery, versioning, config UI | High |
| **Connector Testing Framework** | ❌ | Contract tests, mock servers | Medium |

### Pillar 2: Universal Agent Runtime
| Requirement | Current State | Gap | Effort |
|-------------|---------------|-----|--------|
| **Agent Spec/Registry** | ✅ `runtime.py` | Add versioning, dependencies, permissions | Low |
| **Tenant Agent Config** | ✅ `AgentConfig` | Add UI, validation, inheritance | Medium |
| **Scheduling** | ✅ Claim-based worker | Cron expressions, timezones, calendars | Low |
| **Execution Sandbox** | ❌ | Resource limits, timeout, isolation | High |
| **Parallel/Async Execution** | ❌ Sequential | DAG support, fan-out/fan-in | Medium |
| **Agent Versioning/Rollback** | ❌ | Blue-green, canary | Medium |
| **Agent Marketplace** | ❌ | Install, update, review | High |
| **Custom Agent SDK** | ❌ | Python/TypeScript SDK, local dev | High |

### Pillar 3: Deterministic Compute Layer
| Requirement | Current State | Gap | Effort |
|-------------|---------------|-----|--------|
| **Financial KPIs** | ✅ `financial_health.py` + SSDV `kpis.py` | **Merge + deduplicate** — single library | Medium |
| **Cash Forecasting** | ✅ `cash_flow_forecast.py` + SSDV `forecast.py` | **Merge + deduplicate** — single library | Medium |
| **GST Computation** | ✅ `gst_returns.py` | Extract as library, add tests | Medium |
| **TDS Computation** | ✅ Routes exist | Extract as library | Medium |
| **MSME 43B(h)** | ✅ SSDV `msme_43bh.py` | Extract as agent + library | Low |
| **GSTR-2B Recon** | ✅ SSDV `gstr2b_recon.py` | Extract as agent + library | Low |
| **Banking Automation** | ✅ SSDV `banking/generate.py` | Extract as agent + library | Low |
| **Compliance Rules Engine** | ✅ `compliance_calendar.py` | Generalize: rule DSL, multi-jurisdiction | High |
| **Legal Compute** | ❌ | Matter timelines, deadline calc, billing | Medium |
| **Compute Testing** | ❌ | Property-based tests, golden files | High |

### Pillar 4: AI Orchestration
| Requirement | Current State | Gap | Effort |
|-------------|---------------|-----|--------|
| **Model Router** | ❌ Hardcoded per feature | Provider abstraction, fallback, routing rules | High |
| **Guardrail Framework** | ✅ Per-feature (code comments) | **Centralized: PII redaction, citation enforcement, number freeze** | High |
| **Prompt Management** | ❌ Inline in code | Versioned prompts, A/B testing, templating | Medium |
| **Token/Cost Tracking** | ❌ Heuristic constants | Real-time tracking, quotas, alerts | Medium |
| **Streaming/Async AI** | ❌ Blocking calls | Streaming responses, background jobs | Medium |
| **Evaluation Framework** | ❌ | Golden sets, regression testing | High |
| **Multi-Language AI** | ❌ | Indic languages (Kokoro/Parler integration) | Medium |

### Pillar 5: Multi-Product Workflow Engine
| Requirement | Current State | Gap | Effort |
|-------------|---------------|-----|--------|
| **Workflow Definition** | ✅ Legal (code) | Visual builder, YAML/JSON, versioning | High |
| **Cross-Domain Steps** | ❌ | Step types: compute, AI, human, connector, notification | Medium |
| **State Persistence** | ✅ Legal (Mongo) | Generalize, add time-travel/debug | Low |
| **Human Task Management** | ✅ Legal (gates) | Assignment, escalation, SLA, UI | Medium |
| **Workflow Marketplace** | ❌ | Templates, sharing, rating | High |
| **Trigger System** | ❌ Manual/API | Event-driven (webhook, schedule, data change) | Medium |

### Pillar 6: Developer Platform
| Requirement | Current State | Gap | Effort |
|-------------|---------------|-----|--------|
| **API Gateway** | ✅ FastAPI | Rate limiting, auth, docs, versioning | Low |
| **SDK (Python/TS)** | ❌ | Auth, types, local mock, deploy | High |
| **CLI** | ❌ | `agentcloud` CLI: dev, deploy, logs | Medium |
| **Local Dev Environment** | ❌ | Docker Compose, mock services | Medium |
| **CI/CD Templates** | ❌ | GitHub Actions, testing, release | Low |
| **Documentation Portal** | ❌ | Auto-generated, tutorials, examples | Medium |

---

## 4. Migration Strategy: SSDV → AgentCloud

### 4.1 Phase 1: Extract Shared Compute (Months 1-2)
```
sanmitra-compute/
├── financial/
│   ├── kpis.py          # ← Merge Financial Health + MisSnapshot
│   ├── forecast.py      # ← Merge Cash Forecast + CashForecast
│   ├── gst.py           # ← Extract gst_returns.py
│   ├── tds.py           # ← Extract TDS logic
│   └── banking.py       # ← Extract SSDV banking/generate.py
├── legal/
│   ├── deadlines.py     # ← Extract compliance_calendar.py
│   └── workflows.py     # ← Extract workflow_adapters.py
├── forensics/
│   ├── msme_43bh.py     # ← SSDV msme_43bh.py
│   └── gstr2b_recon.py  # ← SSDV gstr2b_recon.py
└── core/
    ├── snapshot.py      # ← Canonical BusinessSnapshot
    ├── money.py         # ← Decimal utilities
    └── dates.py         # ← FY, period utilities
```

### 4.2 Phase 2: Connector Framework (Months 2-3)
```
sanmitra-connectors/
├── base/
│   ├── connector.py     # Abstract base class
│   ├── snapshot.py      # SourceSnapshot interface
│   └── auth.py          # OAuth, API key, cert handling
├── tally/
│   ├── http.py          # ← SSDV tally_http.py
│   ├── daybook.py       # ← SSDV tally_daybook.py
│   └── config.py        # Tally-specific config
├── mitrabooks/
│   └── adapter.py       # ← office_ai/agents/sources/mitrabooks.py
├── zoho/                # NEW
├── quickbooks/          # NEW
└── registry.py          # Connector discovery, versioning
```

### 4.3 Phase 3: Agent Runtime v2 (Months 3-5)
```
sanmitra-agents/
├── runtime/
│   ├── spec.py          # AgentSpec, StepSpec
│   ├── registry.py      # Agent registry, versioning
│   ├── executor.py      # Sandbox, timeout, resources
│   ├── scheduler.py     # Cron, event, manual triggers
│   └── persistence.py   # Runs, steps, artifacts
├── sdk/
│   ├── python/          # Python agent SDK
│   └── typescript/      # TypeScript agent SDK
├── builtin/
│   ├── morning_brief/   # ← morning_brief.py
│   ├── compliance_cal/  # ← compliance_calendar.py
│   ├── ask/             # ← SSDV ask + canonical snapshot
│   ├── financial_health/ # ← financial_health.py
│   ├── cash_forecast/   # ← cash_flow_forecast.py
│   ├── msme_risk/       # ← msme_43bh.py
│   ├── gstr2b_recon/    # ← gstr2b_recon.py
│   └── legal_workflow/  # ← workflow_service.py
└── marketplace/         # Package format, install, update
```

### 4.4 Phase 4: AI Gateway (Months 4-5)
```
sanmitra-ai/
├── gateway/
│   ├── router.py        # Model selection, fallback
│   ├── guardrails.py    # PII, citations, number freeze
│   ├── prompts.py       # Versioned prompt templates
│   ├── cost.py          # Token tracking, quotas
│   └── providers/
│       ├── anthropic.py
│       ├── gemini.py
│       ├── ollama.py
│       └── openai_compat.py
├── evaluation/
│   ├── golden_sets/
│   └── runner.py
└── streaming/
    └── handler.py
```

### 4.5 Phase 5: Platform Services (Months 5-8)
- Multi-tenant admin console
- Billing/entitlements
- SSO/SCIM
- Observability (metrics, tracing, logs)
- Workflow visual builder
- Connector/agent marketplace UI

---

## 5. Resource Estimation

| Phase | Duration | Engineers | Key Skills |
|-------|----------|-----------|------------|
| 1: Shared Compute | 2 months | 2-3 | Python, financial domain, testing |
| 2: Connector Framework | 2 months | 2-3 | Python, API design, OAuth |
| 3: Agent Runtime v2 | 3 months | 3-4 | Distributed systems, Python, sandboxing |
| 4: AI Gateway | 2 months | 2-3 | LLM ops, Python, security |
| 5: Platform Services | 4 months | 4-5 | Full-stack, React, DevOps |
| **Total** | **~13 months** | **5-6 core** | |

**Parallel Track**: 2 engineers on SSDV migration (Tally connector, Ask agent, Forensic agents)

---

## 6. Risk Assessment

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| **Compute merge conflicts** (Financial Health vs MisSnapshot) | High | Medium | Side-by-side comparison, property-based tests, golden files |
| **Connector framework over-engineering** | Medium | High | Start with 2 connectors (Tally, MitraBooks), generalize after |
| **Agent sandbox security** | Medium | Critical | Use gVisor/Firecracker, strict resource limits |
| **AI cost unpredictability** | High | Medium | Hard quotas, caching, deterministic-first design |
| **CA adoption of AgentCloud** | Medium | High | Co-build with 3-5 pilot CA firms, free tier |
| **Tally API changes** | Low | High | Versioned connector, fallback to file import |
| **Team capacity** | High | Critical | Phase gates, clear scope, hire/contract |

---

## 7. Success Metrics (AgentCloud MVP)

| Metric | Target (6 mo) | Target (12 mo) |
|--------|---------------|----------------|
| **Connectors Available** | 3 (Tally, MitraBooks, CSV) | 8+ |
| **Built-in Agents** | 5 | 15+ |
| **Custom Agents Deployed** | 10 | 100+ |
| **Tenants on Platform** | 10 (pilot) | 100+ |
| **Agent Runs/Day** | 1,000 | 50,000 |
| **AI Cost/Run** | < $0.05 | < $0.02 |
| **P95 Agent Latency** | < 10s | < 5s |
| **Developer NPS** | > 30 | > 50 |

---

## 8. Verification Status

- ✅ Asset mapping based on comprehensive source inspection (all 132 capabilities)
- ✅ Gaps identified by comparing current architecture to AgentCloud pillars
- ✅ Migration strategy derived from modularization patterns already in codebase
- ✅ Phase sequencing respects dependencies (compute → connectors → runtime → AI → platform)
- ✅ Risk assessment informed by technical debt findings (doc 07)
- ⚠️ Resource estimates are rough — require team validation
- ⚠️ AgentCloud vision inferred — not from formal spec document