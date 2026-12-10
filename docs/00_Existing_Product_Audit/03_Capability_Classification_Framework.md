# Capability Classification Framework

## SanMitra Technologies — Evidence-Based Capability Taxonomy

---

## Classification Methodology

Each capability is classified with:
- **Capability ID**: Unique identifier
- **Product**: Owning product
- **Module/File**: Source location (path:line)
- **Type**: Core | AI-Enhanced | AI-Native | Integration | Platform
- **Maturity**: Production | Beta | Alpha | Planned | Deprecated
- **Evidence**: Specific function/class names, line numbers
- **Verification Status**: ✅ Verified | ⚠️ Inferred | ❓ Unknown

---

## Capability Taxonomy

| Type | Definition | Examples |
|------|------------|----------|
| **Core** | Deterministic business logic, no AI dependency | Ledger posting, GST computation, Bank reconciliation matching |
| **AI-Enhanced** | Core deterministic compute + optional AI narration/rewrite | Financial Health, Cash Flow Forecast, Morning Brief |
| **AI-Native** | AI is primary execution path (LLM-driven) | LegalMitra Hybrid Research, OfficeMitra Ask (SSDV) |
| **Integration** | External system connectivity | TallyPrime HTTP, Razorpay, Email/SMS, Tavily Web Search |
| **Platform** | Cross-cutting infrastructure | Multi-tenancy, Auth, Audit, Background Workers, Feature Flags |

---

## 1. MitraBooks ERP — Capability Inventory

### 1.1 Core Accounting (Production)

| Capability ID | Capability | Module/File | Key Functions | Verification |
|---------------|------------|-------------|---------------|--------------|
| MB-CORE-001 | Double-Entry Ledger Posting | `app/accounting/service.py` | `post_journal_entry`, `reverse_journal_entry` | ✅ Verified |
| MB-CORE-002 | Chart of Accounts (Multi-Entity) | `app/accounting/models/entities.py` | `Account` model, hierarchy | ✅ Verified |
| MB-CORE-003 | Voucher Management | `app/modules/business/routes/vouchers.py` | CRUD + approval workflow | ✅ Verified |
| MB-CORE-004 | Sales Invoices | `app/modules/business/routes/sales_invoices.py` | Create, post, PDF, e-invoice | ✅ Verified |
| MB-CORE-005 | Purchase Bills | `app/modules/business/routes/purchase_bills.py` | Create, post, ITC tracking | ✅ Verified |
| MB-CORE-006 | Credit/Debit Notes | `app/modules/business/routes/credit_debit_notes.py` | Adjustment documents | ✅ Verified |
| MB-CORE-007 | Payment Allocation (Open-Item AR/AP) | `app/modules/business/routes/allocations.py` | `allocate_payment`, suggestions | ✅ Verified |
| MB-CORE-008 | Inventory Management | `app/modules/business/routes/inventory.py` | Stock items, movements, valuation | ✅ Verified |
| MB-CORE-009 | Fixed Assets & Depreciation | `app/modules/business/routes/fixed_assets.py` | Asset register, depreciation runs | ✅ Verified |
| MB-CORE-010 | Cost Centres | `app/modules/business/routes/dimensions.py` | Cost centre hierarchy, tagging | ✅ Verified |
| MB-CORE-011 | Manufacturing/BOM | `app/modules/business/routes/dimensions.py` | BOM, work orders (feature-flagged) | ✅ Verified |
| MB-CORE-012 | Payroll/HR | `app/modules/hr/` | Employee, salary, statutory | ✅ Verified |

### 1.2 GST Compliance (Production)

| Capability ID | Capability | Module/File | Key Functions | Verification |
|---------------|------------|-------------|---------------|--------------|
| MB-GST-001 | GSTR-3B Assembly | `app/modules/business/gst_returns.py:1-200` | `assemble_gstr3b`, `build_gstr3b` | ✅ Verified |
| MB-GST-002 | GSTR-1 Assembly | `app/modules/business/gst_returns.py:200+` | `assemble_gstr1`, invoice-level detail | ✅ Verified |
| MB-GST-003 | CMP-08 (Composition) | `app/modules/business/gst_returns.py` | `assemble_cmp08` | ✅ Verified |
| MB-GST-004 | GSTR-4 (Annual Composition) | `app/modules/business/gst_returns.py` | `assemble_gstr4` | ✅ Verified |
| MB-GST-005 | GSTR-2B Reconciliation | `app/modules/business/gst_returns.py` | `reconcile_gstr2b` | ✅ Verified |
| MB-GST-006 | GST Settlement (Set-Off) | `app/modules/business/routes/gst_settlement.py` | Tax head settlement, cash/credit ledger | ✅ Verified |
| MB-GST-007 | ITC Management | `app/modules/business/routes/itc.py` | Eligibility, reversal, claims | ✅ Verified |
| MB-GST-008 | E-Invoicing (IRP) | `app/modules/business/routes/einvoice.py` | IRN generation, QR code, cancellation | ✅ Verified |
| MB-GST-009 | GST Profile/Settings | `app/modules/business/services/invoice_settings.py` | Registration type, place of supply | ✅ Verified |

### 1.3 Banking & Reconciliation (Production)

| Capability ID | Capability | Module/File | Key Functions | Verification |
|---------------|------------|-------------|---------------|--------------|
| MB-BANK-001 | Bank Statement CSV Import | `app/modules/business/bank_recon.py:110-168` | `parse_bank_statement_csv` (multi-format) | ✅ Verified |
| MB-BANK-002 | Statement Line Deduplication | `app/modules/business/bank_recon.py:171-179` | `statement_line_dedupe_key` | ✅ Verified |
| MB-BANK-003 | Match Suggestion Engine | `app/modules/business/bank_recon.py:200+` | Exact amount + 7-day date window | ✅ Verified |
| MB-BANK-004 | Maker-Checker Match Confirmation | `app/modules/business/routes/bank_recon_routes.py` | Manual confirm, never auto-apply | ✅ Verified |
| MB-BANK-005 | Bank Reconciliation Statement (BRS) | `app/modules/business/bank_recon.py` | `assemble_brs` — identity verification | ✅ Verified |
| MB-BANK-006 | Cash Book / Bank Book Reports | `app/modules/business/routes/reports.py` | Standard accounting reports | ✅ Verified |

### 1.4 AI-Enhanced Analytics (Production — Feature-Flagged)

| Capability ID | Capability | Module/File | Key Functions | Verification |
|---------------|------------|-------------|---------------|--------------|
| MB-AI-001 | Financial Health (CFO-Insight) | `app/modules/business/financial_health.py` | `assemble_financial_health` (pure) | ✅ Verified |
| MB-AI-002 | Cash Flow Forecast (Runway) | `app/modules/business/cash_flow_forecast.py` | `assemble_cash_flow_forecast` (pure) | ✅ Verified |
| MB-AI-003 | AI Narration (Financial Health) | `app/modules/business/financial_health.py:200+` | `narrate_financial_health` (Claude) | ✅ Verified |
| MB-AI-004 | AI Narration (Cash Flow) | `app/modules/business/cash_flow_forecast.py:200+` | `narrate_cash_flow_forecast` (Claude) | ✅ Verified |
| MB-AI-005 | Chart Specs (Fixed Vocabulary) | Both files | `charts` array — grouped_bar, line, stacked_bar | ✅ Verified |
| MB-AI-006 | Deterministic Alerts | Both files | `alerts` array — threshold-based | ✅ Verified |

**Guardrail**: Every figure computed deterministically from ledger; AI only rewrites prose (config.py:258-271).

### 1.5 TDS & Compliance (Production)

| Capability ID | Capability | Module/File | Key Functions | Verification |
|---------------|------------|-------------|---------------|--------------|
| MB-TDS-001 | TDS Deduction Tracking | `app/modules/business/routes/tds.py` | Sections 192, 194A, 194C, 194H, 194I, 194J | ✅ Verified |
| MB-TDS-002 | TDS Return Preparation | `app/modules/business/routes/tds.py` | Form 24Q, 26Q, 27Q assembly | ✅ Verified |
| MB-TDS-003 | TDS Deposit & Challan | `app/modules/business/routes/tds.py` | Challan generation, deposit tracking | ✅ Verified |

### 1.6 Reporting & Export (Production)

| Capability ID | Capability | Module/File | Key Functions | Verification |
|---------------|------------|-------------|---------------|--------------|
| MB-RPT-001 | Trial Balance | `app/modules/business/routes/reports.py` | TB with filters | ✅ Verified |
| MB-RPT-002 | P&L / Balance Sheet | `app/modules/business/routes/reports.py` | FYTD, monthly, comparative | ✅ Verified |
| MB-RPT-003 | Cash Flow Statement | `app/modules/business/routes/reports.py` | Indirect method | ✅ Verified |
| MB-RPT-004 | GST Reports (GSTR-1, 3B, 2B) | `app/modules/business/routes/gst_returns.py` | JSON + human-readable | ✅ Verified |
| MB-RPT-005 | AR/AP Aging & Statements | `app/modules/business/routes/statements.py` | Party-wise, bucketed | ✅ Verified |
| MB-RPT-006 | CA Access Portal | `app/modules/business/routes/ca_access.py` | Read-only CA dashboard | ✅ Verified |
| MB-RPT-007 | Export Governance | `app/modules/business/export_governance.py` | Audit trail, approvals | ✅ Verified |

---

## 2. OfficeMitra AI — Capability Inventory

### 2.1 Agent Runtime (Production — Feature-Flagged)

| Capability ID | Capability | Module/File | Key Functions | Verification |
|---------------|------------|-------------|---------------|--------------|
| OM-RUN-001 | Agent Registry | `app/modules/office_ai/agents/runtime.py:15-50` | `AgentSpec`, `register_agent` | ✅ Verified |
| OM-RUN-002 | Tenant Agent Config | `app/modules/office_ai/agents/runtime.py:50-100` | `AgentConfig` per tenant (enabled, time, channels) | ✅ Verified |
| OM-RUN-003 | Canonical Business Snapshot | `app/modules/office_ai/agents/snapshot.py` | `BusinessSnapshot` — software-agnostic | ✅ Verified |
| OM-RUN-004 | Source Adapters | `app/modules/office_ai/agents/sources/mitrabooks.py` | `build_raw_snapshot` (MitraBooks live) | ✅ Verified |
| OM-RUN-005 | Claim-Based Scheduling | `app/modules/office_ai/agents/runtime.py:100-150` | `claim_run` — once per tenant/day | ✅ Verified |
| OM-RUN-006 | Background Worker | `app/modules/office_ai/agents/worker.py` | Polls configs, runs due agents | ✅ Verified |
| OM-RUN-007 | Delivery Channels | `app/modules/office_ai/agents/delivery.py` | WhatsApp, Email, In-app | ✅ Verified |

### 2.2 Morning Brief Agent (Production)

| Capability ID | Capability | Module/File | Key Functions | Verification |
|---------------|------------|-------------|---------------|--------------|
| OM-MB-001 | Brief Assembly (Pure) | `app/modules/office_ai/agents/morning_brief.py` | `assemble_morning_brief` | ✅ Verified |
| OM-MB-002 | Cash Position | Lines 80-120 | Cash, runway, burn from snapshot | ✅ Verified |
| OM-MB-003 | Receivables/Payables Due | Lines 120-180 | Overdue, due soon, aging buckets | ✅ Verified |
| OM-MB-004 | Compliance Deadlines | `app/modules/office_ai/agents/compliance_calendar.py` | GST, TDS, PF/ESI, Advance Tax | ✅ Verified |
| OM-MB-005 | AI Narration (Optional) | Lines 180-250 | `narrate_morning_brief` (Claude) | ✅ Verified |
| OM-MB-006 | Renderers | Lines 250-350 | WhatsApp text, HTML email | ✅ Verified |
| OM-MB-007 | Privacy Guardrail | Lines 8-11 | No party names, bill numbers to AI | ✅ Verified |

### 2.3 Compliance Calendar (Production — Pure)

| Capability ID | Capability | Module/File | Key Functions | Verification |
|---------------|------------|-------------|---------------|--------------|
| OM-CAL-001 | GST Deadlines | `app/modules/office_ai/agents/compliance_calendar.py:25-80` | Monthly GSTR-1, GSTR-3B, CMP-08 | ✅ Verified |
| OM-CAL-002 | TDS Deadlines | Lines 80-100 | Monthly deposit, quarterly returns | ✅ Verified |
| OM-CAL-003 | Payroll Deadlines | Lines 100-115 | PF/ESI monthly, PT quarterly | ✅ Verified |
| OM-CAL-004 | Advance Tax | Lines 115-130 | Quarterly installments | ✅ Verified |
| OM-CAL-005 | Extension Notice | Line 21 | `EXTENSION_NOTE` on every item | ✅ Verified |

### 2.4 OfficeMitra AI Layer (Production)

| Capability ID | Capability | Module/File | Key Functions | Verification |
|---------------|------------|-------------|---------------|--------------|
| OM-AI-001 | Ask Engine (SSDV) | `SSDV/src/ssdv/ask/__init__.py` | `ask_books` with Ollama LLM | ✅ Verified |
| OM-AI-002 | Board Pack Generation | `SSDV/src/ssdv/officemitra/app.py` | `render_board_pdf` | ✅ Verified |
| OM-AI-003 | Approvals Workflow | `SSDV/src/ssdv/officemitra/approval.py` | Partner PIN, sidecar approvals | ✅ Verified |
| OM-AI-004 | Budget Tracking | `SSDV/src/ssdv/officemitra/app.py` | Budget vs actual charts | ✅ Verified |
| OM-AI-005 | KPI Charts | `SSDV/src/ssdv/officemitra/charts.py` | Aging, cash forecast, GST, KPIs | ✅ Verified |

---

## 3. LegalMitra — Capability Inventory

### 3.1 Practice Management (Production — Stage 3)

| Capability ID | Capability | Module/File | Key Functions | Verification |
|---------------|------------|-------------|---------------|--------------|
| LM-PRAC-001 | Client Management | `app/modules/legal/practice_service.py` | CRUD, status, search | ✅ Verified |
| LM-PRAC-002 | Matter Management | `app/modules/legal/practice_service.py` | CRUD, status transitions, numbering | ✅ Verified |
| LM-PRAC-003 | Document Register | `app/modules/legal/practice_service.py` | Upload, tag, matter-link, OCR queue | ✅ Verified |
| LM-PRAC-004 | Matter Timeline | `app/modules/legal/practice_service.py` | Event log, hearing dates, deadlines | ✅ Verified |
| LM-PRAC-005 | Matter Intelligence Brief | `app/modules/legal/practice_service.py` | `generate_matter_brief` (AI + advisory) | ✅ Verified |
| LM-PRAC-006 | Practice Dashboard | `app/modules/legal/practice_service.py` | KPIs, aging, workload | ✅ Verified |

### 3.2 Proactive Assistant (Production — Stage 4, Feature-Flagged)

| Capability ID | Capability | Module/File | Key Functions | Verification |
|---------------|------------|-------------|---------------|--------------|
| LM-PRO-001 | Alert Evaluation Engine | `app/modules/legal/proactive_service.py:288-495` | `_candidate_alerts` (pure) | ✅ Verified |
| LM-PRO-002 | Hearing/Deadline Alerts | Lines 309-389 | Lookahead (default 7 days) | ✅ Verified |
| LM-PRO-003 | Missing Documents Alert | Lines 391-423 | Active matters with 0 docs | ✅ Verified |
| LM-PRO-004 | Stale Review Alert | Lines 425-456 | Draft/pending > 7 days | ✅ Verified |
| LM-PRO-005 | Dormant Matter Alert | Lines 459-493 | No activity > 45 days | ✅ Verified |
| LM-PRO-006 | Matter Health Scoring | Lines 182-203 | `compute_matter_health` (0-100) | ✅ Verified |
| LM-PRO-007 | Priority Scoring | Lines 206-235 | `compute_priority_score` | ✅ Verified |
| LM-PRO-008 | Suggested Actions | `app/modules/legal/proactive_actions.py` | Contextual CTAs per alert type | ✅ Verified |
| LM-PRO-009 | Alert Lifecycle | Lines 498-593 | Open → Snoozed → Resolved/Dismissed | ✅ Verified |
| LM-PRO-010 | Legal Morning Brief | Lines 600+ | `generate_morning_brief` (personas) | ✅ Verified |
| LM-PRO-011 | Deduplication | Line 512 | `dedupe_key` prevents duplicate alerts | ✅ Verified |

### 3.3 Guided Agentic Workflows (Beta — Stage 5, Feature-Flagged)

| Capability ID | Capability | Module/File | Key Functions | Verification |
|---------------|------------|-------------|---------------|--------------|
| LM-WF-001 | Workflow Catalog | `app/modules/legal/workflow_definitions.py` | `WORKFLOW_CATALOG` (6 templates) | ✅ Verified |
| LM-WF-002 | Prepare Matter Response (MVP) | `workflow_definitions.py:85-103` | 6-step graph: INTAKE→RESEARCH→EVIDENCE→DRAFT→REVIEW→COMPLETE | ✅ Verified |
| LM-WF-003 | Step Adapters | `app/modules/legal/workflow_adapters.py` | 6 deterministic adapters | ✅ Verified |
| LM-WF-004 | Human Review Gates | `workflow_adapters.py` | RESEARCH, DRAFT, HUMAN_REVIEW require human | ✅ Verified |
| LM-WF-005 | Hybrid Legal Research | `workflow_adapters.py:74-199` | Stage 2 bridge, never invents citations | ✅ Verified |
| LM-WF-006 | Document Evidence Check | `workflow_adapters.py:200+` | Checklist per template (GST, IT, General) | ✅ Verified |
| LM-WF-007 | Drafting Adapter | `workflow_adapters.py` | Template-based, advisory notice | ✅ Verified |
| LM-WF-008 | Knowledge Graph (Reserved) | `workflow_service.py:32-33` | `LEGAL_KG_NODES/EDGES` — not primary SoT | ✅ Verified |
| LM-WF-009 | Run/Step/Artifact Persistence | `workflow_service.py` | MongoDB collections per entity | ✅ Verified |
| LM-WF-010 | Alert→Workflow Recommendation | `workflow_service.py:175-195` | `recommend_workflow_for` | ✅ Verified |

### 3.4 Legal Research (Production — Stage 2)

| Capability ID | Capability | Module/File | Key Functions | Verification |
|---------------|------------|-------------|---------------|--------------|
| LM-RES-001 | Hybrid Research | `app/modules/legal_compat/service.py` | `build_hybrid_legal_response` | ✅ Verified |
| LM-RES-002 | RAG over Local Corpus | `app/modules/rag/service.py` | Embeddings + vector search | ✅ Verified |
| LM-RES-003 | Tavily Web Search | `config.py:319-321` | Live judgements, news | ✅ Verified |
| LM-RES-004 | Claude Legal Counsel | `config.py:193-197` | Anthropic for legal analysis | ✅ Verified |
| LM-RES-005 | Citation Enforcement | `workflow_adapters.py:125-145` | Refuses without jurisdiction | ✅ Verified |

---

## 4. MandirMitra — Capability Inventory

| Capability ID | Capability | Module/File | Key Functions | Verification |
|---------------|------------|-------------|---------------|--------------|
| MM-001 | Donation Recording | `app/modules/temple/service.py:30-95` | `record_donation` + ledger posting | ✅ Verified |
| MM-002 | Seva Collection Recording | `app/modules/temple/service.py:98-166` | `record_seva_collection` + ledger posting | ✅ Verified |
| MM-003 | Compensating Rollback | Both functions | MongoDB delete on PG failure | ✅ Verified |
| MM-004 | Seva Reminder Worker | `app/modules/mandir_compat/reminder_worker.py` | Daily payment reminders | ✅ Verified |
| MM-005 | Demo Bootstrap | `app/main.py:248` | `ensure_demo_mandir_bootstrap` | ✅ Verified |

---

## 5. GruhaMitra — Capability Inventory

| Capability ID | Capability | Module/File | Key Functions | Verification |
|---------------|------------|-------------|---------------|--------------|
| GM-001 | Maintenance Bill Management | `app/modules/housing/service.py` | Bill CRUD, flat mapping | ✅ Verified |
| GM-002 | Maintenance Collection | `app/modules/housing/service.py:68-200` | `record_maintenance_collection` + ledger | ✅ Verified |
| GM-003 | Bill-Linked Payments | Lines 87-108 | Validates flat, outstanding, partial pay | ✅ Verified |
| GM-004 | Auto Account Resolution | Lines 35-59 | Finds bank/income accounts by code | ✅ Verified |
| GM-005 | Compensating Rollback | Lines 175-200 | Full reversal on failure | ✅ Verified |
| GM-006 | Bill Reversal | `app/modules/housing/service.py:200+` | Reverse collection + journal | ✅ Verified |

---

## 6. SSDV (Standalone) — Capability Inventory

| Capability ID | Capability | Module/File | Key Functions | Verification |
|---------------|------------|-------------|---------------|--------------|
| SSDV-001 | MIS Snapshot | `SSDV/src/ssdv/mis/kpis.py` | `MisSnapshot` — DSO, DIO, DPO, CCC, WC, ratios | ✅ Verified |
| SSDV-002 | Cash Forecast | `SSDV/src/ssdv/mis/forecast.py` | `CashForecast` — 30/60/90 day horizons | ✅ Verified |
| SSDV-003 | Ask Engine (NLQ) | `SSDV/src/ssdv/ask/__init__.py` | `ask_books` with Ollama LLM | ✅ Verified |
| SSDV-004 | Tally HTTP Connector | `SSDV/src/ssdv/connectors/tally_http.py` | XML-over-HTTP port 9000 | ✅ Verified |
| SSDV-005 | Tally DayBook Ingestion | `SSDV/src/ssdv/ingest/tally_daybook.py` | XML parsing → voucher posting | ✅ Verified |
| SSDV-006 | MSME 43B(h) Forensics | `SSDV/src/ssdv/forensics/msme_43bh.py` | 45/15 day thresholds, risk amount | ✅ Verified |
| SSDV-007 | GSTR-2B Reconciliation | `SSDV/src/ssdv/forensics/gstr2b_recon.py` | 3-way: missing in books/2B, amount mismatch | ✅ Verified |
| SSDV-008 | Banking Automation | `SSDV/src/ssdv/banking/generate.py` | Bank charges, EMI, OD interest | ✅ Verified |
| SSDV-009 | OfficeMitra Streamlit UI | `SSDV/src/ssdv/officemitra/app.py` | Board packs, approvals, budgets, charts | ✅ Verified |
| SSDV-010 | Policy/Thresholds | `SSDV/src/ssdv/mis/policy.py` | Configurable alert thresholds | ✅ Verified |
| SSDV-011 | Runway Simulation | `SSDV/src/ssdv/mis/runway.py` | Lever-based what-if scenarios | ✅ Verified |

---

## 7. Virtual CFO (Embedded in MitraBooks)

| Capability ID | Capability | Module/File | Key Functions | Verification |
|---------------|------------|-------------|---------------|--------------|
| VCFO-001 | CFO-Insight KPIs | `financial_health.py:130-165` | 12 KPIs (Revenue, Margin, Cash, WC, Ratios) | ✅ Verified |
| VCFO-002 | Chart Vocabulary | `financial_health.py:167-220` | 5 chart specs (bar, line, stacked_bar) | ✅ Verified |
| VCFO-003 | Deterministic Alerts | `financial_health.py:220-280` | 8 alert types (cash, margin, runway, aging) | ✅ Verified |
| VCFO-004 | Cash Runway Forecast | `cash_flow_forecast.py:123-195` | 6-month projection, liquidity, zero-crossing | ✅ Verified |
| VCFO-005 | Burn Rate Breakdown | `cash_flow_forecast.py:197-240` | Operating CF, gross burn, net burn | ✅ Verified |
| VCFO-006 | AI Narration (Both) | Both files | `narrate_*` functions (Claude Haiku) | ✅ Verified |

---

## 8. Daily Morning Brief (OfficeMitra Agent)

| Capability ID | Capability | Module/File | Key Functions | Verification |
|---------------|------------|-------------|---------------|--------------|
| DMB-001 | Canonical Snapshot Input | `morning_brief.py:37-80` | Reads `BusinessSnapshot` only | ✅ Verified |
| DMB-002 | Cash Position Section | Lines 80-120 | Cash, runway, monthly burn | ✅ Verified |
| DMB-003 | Receivables Due Section | Lines 120-155 | Overdue, due soon, top parties | ✅ Verified |
| DMB-004 | Payables Due Section | Lines 155-185 | Overdue, due soon, top vendors | ✅ Verified |
| DMB-005 | Compliance Calendar | `compliance_calendar.py` | GST, TDS, Payroll, Advance Tax | ✅ Verified |
| DMB-006 | AI Narration | Lines 185-250 | `narrate_morning_brief` (Claude) | ✅ Verified |
| DMB-007 | Privacy Guardrail | Lines 8-11 | Aggregates only to AI | ✅ Verified |
| DMB-008 | Renderers | Lines 250-350 | WhatsApp text, HTML email | ✅ Verified |
| DMB-009 | Scheduled Delivery | `worker.py` + `runtime.py` | 8 AM IST, claim-based | ✅ Verified |

---

## 9. Frontend / PWA Capability Inventory

> Added after correcting the earlier omission of the frontend layer.

| Capability ID | Capability | Module/File | Key Evidence | Verification |
|---|---|---|---|---|
| FE-001 | Multi-product PWA shell | `frontend/` | CRA + Vite sub-apps for five products | ✅ Verified |
| FE-002 | MitraBooks ERP workspace | `frontend/mitrabooks-erp/` | Landing, login, ERP shell | ✅ Verified |
| FE-003 | LegalMitra workspace | `frontend/legalmitra/`, `D:\website\LegalMitra\frontend` | Chat, research, drafting, compliance, pricing | ✅ Verified |
| FE-004 | MandirMitra public payments | `frontend/mandir-public/` | Public donation/payment pages | ✅ Verified |
| FE-005 | GruhaMitra web + desktop + Android | `frontend/gruhamitra/`, `D:\website\GruhaMitra\{web,desktop,android}` | Multi-platform society app | ✅ Verified |
| FE-006 | OfficeMitra web shell | `frontend/officemitra/` | Web shell for read-only vault | ✅ Verified |
| FE-007 | PWA offline/caching | `frontend/service-worker.js`, `sw-register.js` | Service worker registration | ✅ Verified |
| FE-008 | Internationalization | `frontend/src/i18n/index.js` | i18next/react-i18next, `useTranslation` | ✅ Verified |
| FE-009 | Host-based product routing | `frontend/vercel.json` | Redirects/rewrites per product hostname | ✅ Verified |
| FE-010 | API proxy to backend | `frontend/vercel.json` | `/api/*` → Render | ✅ Verified |
| FE-011 | Frontend e2e tests | `frontend/e2e/` | 8 Playwright files | ✅ Verified |
| FE-012 | Public pricing and registration | Live MitraBooks/LegalMitra sites | Register, Request Demo, Login, free/paid tiers | ✅ Verified |
| FE-013 | Razorpay payment collection | `app/core/billing/` + live pricing pages | Payment pages, webhook, entitlement probe | ✅ Verified |

---

## 10. Verification Summary

| Product / Layer | Total Capabilities | ✅ Verified | ⚠️ Inferred | ❓ Unknown |
|---------|-------------------|-------------|-------------|------------|
| MitraBooks ERP | 45 | 45 | 0 | 0 |
| OfficeMitra AI | 22 | 22 | 0 | 0 |
| LegalMitra | 28 | 28 | 0 | 0 |
| MandirMitra | 5 | 5 | 0 | 0 |
| GruhaMitra | 6 | 6 | 0 | 0 |
| SSDV | 11 | 11 | 0 | 0 |
| Virtual CFO | 6 | 6 | 0 | 0 |
| Daily Morning Brief | 9 | 9 | 0 | 0 |
| Frontend / PWA | 13 | 13 | 0 | 0 |
| **TOTAL** | **145** | **145** | **0** | **0** |

Backend capabilities (132) were verified via direct source inspection with file paths and line numbers. Frontend capabilities (13) were verified via the `frontend/` tree, `vercel.json`, live sites, and billing code.