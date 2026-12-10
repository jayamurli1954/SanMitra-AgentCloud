# Architecture & Data Model Audit

## SanMitra Technologies — System Architecture Overview

---

## 1. High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        SanMitra Unified Backend                             │
│                         (sanmitra_unified-Next)                            │
├─────────────────────────────────────────────────────────────────────────────┤
│  FastAPI Application (app/main.py)                                          │
│  ├── Tenant Context Middleware (app/core/tenants/context.py)               │
│  ├── CORS + Security Headers Middleware                                    │
│  ├── Rate Limiting (slowapi)                                               │
│  └── Module Router Registration                                            │
├─────────────────────────────────────────────────────────────────────────────┤
│  Data Layer                                                                 │
│  ├── MongoDB (AsyncMotor) — Documents, Tenants, Auth, Alerts,              │
│  │   Practice Data, Workflows, RAG, Audit Logs                             │
│  │   Collections: tenants, users, legal_*, temple_*, housing_*,            │
│  │   business_*, office_ai_*, rag_*, audit_logs, onboarding_*              │
│  └── PostgreSQL (AsyncPG/SQLAlchemy) — Immutable Ledger                    │
│      Tables: accounts, journal_entries, journal_lines,                     │
│      parties, allocations, gst_*, tds_*, inventory_*,                      │
│      fixed_assets, payroll_*, cost_centres, manufacturing_*                │
├─────────────────────────────────────────────────────────────────────────────┤
│  Background Workers (started in app/main.py on_startup)                    │
│  ├── Legal Sync Worker (RAG document ingestion)                            │
│  ├── Seva Reminder Worker (MandirMitra)                                    │
│  ├── Ledger Reconciliation Worker (Mongo↔Postgres)                         │
│  └── OfficeMitra Agents Worker (Morning Brief, Compliance Calendar)        │
└─────────────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         SSDV (Standalone CLI/Streamlit)                    │
│                         (SSDV/src/ssdv/)                                   │
├─────────────────────────────────────────────────────────────────────────────┤
│  Single-tenant PostgreSQL + Local File Storage                             │
│  ├── MIS Engine (kpis.py, forecast.py)                                     │
│  ├── Tally Integration (connectors/tally_http.py, ingest/tally_daybook.py)│
│  ├── Forensics (forensics/msme_43bh.py, gstr2b_recon.py)                  │
│  ├── Banking Automation (banking/generate.py)                              │
│  ├── Ask Engine (ask/__init__.py — Ollama LLM)                            │
│  └── OfficeMitra Streamlit UI (officemitra/app.py)                         │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Frontend & Deployment Topology

> **Correction**: the earlier version omitted the frontend layer. The unified repo contains a multi-product React/Vite PWA at `frontend/`, and separate product repos exist under `D:\website\`.

```
┌──────────────────────────────────────────────────────────────────────┐
│                    Vercel (frontend, per-host routing)              │
│  www.mitrabooks...   www.legalmitra...   www.gruhamitra...          │
│  www.mandirmitra...  officemitra...                                 │
├──────────────────────────────────────────────────────────────────────┤
│  React CRA shell + Vite sub-apps                                    │
│  ├── mitrabooks-erp/     ├── legalmitra/     ├── gruhamitra/        │
│  ├── mandir-public/      ├── officemitra/    └── shared/            │
│  ├── service-worker.js + sw-register.js (PWA)                       │
│  └── src/i18n/ (i18next)                                            │
├──────────────────────────────────────────────────────────────────────┤
│  Vercel rewrite: /api/* → Render backend /api/*                     │
└──────────────────────────────┬───────────────────────────────────────┘
                               ▼
┌──────────────────────────────────────────────────────────────────────┐
│                    Render (backend, FastAPI)                        │
│  Existing monolithic app: tenants, modules, ledger, agents          │
└──────────────────────────────────────────────────────────────────────┘
```

| Layer | Path / config | Notes |
|---|---|---|
| Unified PWA | `D:\sanmitra_unified-Next\frontend\` | CRA + Vite sub-apps, service worker, i18next, Playwright e2e |
| Host routing | `frontend/vercel.json` | Maps each product hostname to its sub-app; proxies `/api` to Render |
| LegalMitra separate | `D:\website\LegalMitra\` | `frontend/`, `backend/`, PWA icons, `render.yaml` |
| GruhaMitra separate | `D:\website\GruhaMitra\` | `web/`, `desktop/`, `android/`, `backend/` |
| MandirMitra | `frontend/mandir-public/` + `frontend/src` | Public payment pages and temple workspace |
| Backend deploy | `render.yaml`, `.github/workflows/render-deploy.yml` | Staging + production |
| Frontend deploy | `frontend/.vercel`, `vercel-staging-deploy.yml` | Vercel |

---

## 3. Multi-Tenant Architecture

### Tenant Resolution (app/core/tenants/context.py)
- **Tenant Context Middleware** extracts `X-Tenant-ID` and `X-App-Key` headers
- Validates against `ALLOWED_APP_KEYS` (config.py:161-169):
  - `mandirmitra`, `gruhamitra`, `mitrabooks`, `legalmitra`, `officemitra`
- Supports multiple accounting entities per tenant (`accounting_entity_id`)
- Default app key: `mandirmitra` (config.py:161)

### Module Enablement (app/core/modules/registry.py)
- Per-tenant module flags stored in MongoDB `tenants` collection
- Core modules: `business`, `legal`, `temple`, `housing`, `office_ai`, `rag`, `hr`
- OfficeMitra agents sub-module: `office_ai.agents` (config.py:233-237)
- Feature flags control AI capabilities per product

---

## 3. Database Schema Summary

### MongoDB Collections (Multi-Tenant)

| Collection | Product | Purpose |
|------------|---------|---------|
| `tenants` | Platform | Tenant registry, module flags, settings |
| `users` | Platform | Authentication, roles, profiles |
| `audit_logs` | Platform | Immutable audit trail |
| `business_bank_statement_lines` | MitraBooks | Bank statement CSV imports |
| `business_bank_recon_matches` | MitraBooks | Bank reconciliation matches |
| `legal_clients` | LegalMitra | Client master data |
| `legal_matters` | LegalMitra | Matter master data |
| `legal_matter_documents` | LegalMitra | Document attachments |
| `legal_matter_timeline` | LegalMitra | Matter event timeline |
| `legal_matter_briefs` | LegalMitra | AI-generated matter briefs |
| `legal_practice_alerts` | LegalMitra | Proactive alerts (Stage 4) |
| `legal_practice_notifications` | LegalMitra | User notifications |
| `legal_morning_briefs` | LegalMitra | Legal morning briefs |
| `legal_workflow_runs` | LegalMitra | Workflow executions (Stage 5) |
| `legal_workflow_steps` | LegalMitra | Workflow step instances |
| `legal_workflow_artifacts` | LegalMitra | Workflow step outputs |
| `legal_workflow_timeline` | LegalMitra | Workflow event log |
| `legal_kg_nodes/edges` | LegalMitra | Knowledge graph (reserved) |
| `temple_donations` | MandirMitra | Donation records |
| `temple_seva_collections` | MandirMitra | Seva collection records |
| `housing_maintenance_collections` | GruhaMitra | Maintenance payments |
| `housing_maintenance_bills` | GruhaMitra | Maintenance bills |
| `office_ai_agent_configs` | OfficeMitra | Agent schedules, channels, recipients |
| `office_ai_agent_runs` | OfficeMitra | Agent execution history |
| `rag_*` | LegalMitra/OfficeMitra | RAG embeddings, documents, chunks |

### PostgreSQL Tables (Immutable Ledger — MitraBooks Core)

| Table | Purpose |
|-------|---------|
| `accounts` | Chart of accounts (multi-entity) |
| `journal_entries` | Journal entry headers |
| `journal_lines` | Journal entry lines (party_id, cost_center_id) |
| `parties` | Customers/vendors with open-item tracking |
| `allocations` | Payment allocations (AR/AP) |
| `sales_invoices` | Sales invoice documents |
| `purchase_bills` | Purchase bill documents |
| `credit_notes` / `debit_notes` | Adjustment documents |
| `vouchers` | Manual journal vouchers |
| `gst_returns` | GST return filings (GSTR-1, 3B, etc.) |
| `gst_settlement` | GST tax head settlement |
| `tds_entries` | TDS deduction records |
| `inventory_*` | Stock items, movements, valuation |
| `fixed_assets` | Asset register, depreciation |
| `payroll_*` | Employee, salary, statutory deductions |
| `cost_centres` | Cost centre hierarchy |
| `manufacturing_*` | BOM, work orders, production |

---

## 4. Cross-Database Transaction Pattern

**Critical Design**: MongoDB (documents) + PostgreSQL (ledger) writes are coordinated with compensating rollbacks.

Example from `temple/service.py:57-86` (Donation Recording):
```python
# 1. Write to MongoDB first
await donations.insert_one(donation_doc)

# 2. Post to PostgreSQL ledger
journal_entry, created = await post_journal_entry(...)

# 3. On PostgreSQL failure: delete MongoDB document (compensating rollback)
except Exception:
    await donations.delete_one({"donation_id": donation_id, "tenant_id": tenant_id})
    raise
```

Same pattern in:
- `temple/service.py:124-157` (Seva Collection)
- `housing/service.py:142-178` (Maintenance Collection)
- `bank_recon.py` (matching is metadata-only, no ledger writes)

---

## 5. Background Workers (app/main.py:322-334)

| Worker | Trigger | Purpose |
|--------|---------|---------|
| `legal_sync_worker` | Continuous (poll 60s) | RAG document ingestion from official sources |
| `seva_reminder_worker` | Daily | MandirMitra seva payment reminders |
| `ledger_reconciliation_worker` | Configurable (default 24h) | Mongo↔Postgres ledger consistency check |
| `agents_worker` | Poll-based (configurable) | OfficeMitra scheduled agents (Morning Brief) |

All workers:
- Started on `app.on_event("startup")`
- Stopped on `app.on_event("shutdown")`
- Best-effort: failures logged but don't block API startup
- Claim-based scheduling prevents duplicate runs

---

## 6. Configuration & Feature Flags (app/config.py)

### Product-Level Flags
```python
# LegalMitra Stages
LEGALMITRA_PROACTIVE_ENABLED           # Stage 4: Alerts + Morning Brief
LEGALMITRA_MORNING_BRIEF_ENABLED
LEGALMITRA_AGENTIC_ENABLED             # Stage 5: Guided Workflows
LEGALMITRA_BILLING_ENABLED             # Stage 6: Practice Billing
LEGALMITRA_MITRABOOKS_POSTING_ENABLED  # Ledger posting from Legal

# MitraBooks AI
FINANCIAL_HEALTH_AI_ENABLED            # CFO-Insight narration
CASH_FLOW_AI_ENABLED                   # Cash forecast narration

# OfficeMitra AI
AGENTS_WORKER_ENABLED                  # Scheduler on/off
AGENTS_AI_ENABLED                      # AI narration for agents
OFFICEMITRA_AI_ENABLED                 # OfficeMitra AI layer

# RAG / AI Providers
RAG_EMBEDDING_PROVIDER                 # hash | gemini | openai
CLAUDE_LEGAL_COUNSEL_ENABLED           # Anthropic for legal
ANTHROPIC_API_KEY / ANTHROPIC_API_BASE
TAVILY_API_KEY / ENABLE_WEB_SEARCH     # Live legal search
```

---

## 7. Verification Status

- ✅ Architecture confirmed via `app/main.py` startup/shutdown sequences
- ✅ Multi-tenant middleware verified in `app/core/tenants/context.py`
- ✅ MongoDB collections enumerated from service files (index creation calls)
- ✅ PostgreSQL tables inferred from SQLAlchemy models (`app/accounting/models/`)
- ✅ Cross-DB compensating transaction pattern verified in temple/housing services
- ✅ Background workers confirmed in `app/main.py:267-334`
- ✅ Feature flags mapped from `app/config.py:199-290`
- ✅ SSDV standalone architecture confirmed separate from unified backend
- ✅ Frontend layer verified: multi-product PWA in `frontend/`, per-host routing in `frontend/vercel.json`, i18n, service worker
- ✅ Deployment verified: Render (backend) + Vercel (frontend), with `/api` proxy
- ✅ Tests/CI verified: 596 unified + 65 SSDV test files, 15 CI workflows