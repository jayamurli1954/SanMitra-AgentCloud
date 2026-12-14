# Revised Legal AI Workforce Plan — Strict Reuse-Only Policy

**Status:** Approved by Founder (14 December 2026) — Planning Record Only  
**Policy:** Strict **Reuse First — No New Domain Development**  
**Reference Repository (Read-Only):** `D:\sanmitra_unified-Next`  
**AgentCloud Baseline:** `main` @ `657536474628e7c921f73925e468d3a792da1cc4`  
**Additional Expenditure:** **₹0 / $0**

> **Strategic Principle:** *Discover existing capabilities. Verify existing workflows. Reuse existing services. Package them as commercial agents. Exclude anything requiring fresh domain development.*
>
> **Finance-First Roadmap Preserved:** This document records approved Legal AI reuse decisions without altering the active finance-first AgentCloud roadmap. **Phase 3B.2C — Identity Lifecycle Management** proceeds as the next authorized engineering phase.

---

## 1. Portfolio Summary (20 Evaluated Agents)

| Classification | Count | Agents |
|---|---:|---|
| **R1 — Reusable directly (existing functional workflow)** | **5** | #1 Legal Research, #2 Citation Checker, #3 Legal Drafting, #13 Case Diary & Deadline, #14 Legal Billing & Fee Management |
| **R2 — Reusable via config & common AgentCloud adapters** | **4** | #6 Case Strategy, #11 Legal Document Intelligence, **#16 Statutory Tax & Payroll Compliance Calendar**, #19 Tax Litigation & Notice Response |
| **Eligible Total (R1 + R2)** | **9** | Collapsed onto **5 shared engines** (4 LegalMitra + 1 shared OfficeMitra engine) |
| **R4 — Hold pending verification** | **1** | #7 Case Law Monitoring |
| **R3 — Excluded (new domain development required)** | **10** | #4 Client Updates, #5 Client Outreach, #8 Hearing Preparation, #9 Contract Review, #10 Contract Negotiation, #12 Evidence Analysis, #15 Client Intake & Conflict Check, #17 Legal Due Diligence, #18 DPDP Compliance, #20 Property Legal Verification |

---

## 2. Final 20-Agent Reuse Eligibility Matrix

| # | Agent | Class | Existing Foundation (`D:\sanmitra_unified-Next`) | Primary APIs (`/api/v1/...`) | Data Sources | Approval / Quality Gate | Tests (`tests/`) | Decision & Honest v1 Notes |
|---|---|---|---|---|---|---|---|---|
| **1** | **Legal Research** | **R1** | `legal_compat/service.py:675-975` (`build_hybrid_legal_response`); `code_crosswalk.py:74-192` | `POST /legal-research`, `/search-cases`, `/search-statute`, `GET /legalmitra/code-crosswalk*` | Mongo `rag_documents`/`rag_chunks`, 7 offline slices, SC index, Tavily/Anthropic/Gemini | `quality_gate.py:147-298` (8 checks, case redaction, statute mismatch refusal, `human_review_required: True`) | `test_legal_compat_hybrid` (19), `test_legal_statute_verification` (9), `test_legalmitra_case_citation_gate` (14), `test_legalmitra_rag_contract` (8) | **Include.** Full AI synthesis requires `ANTHROPIC_API_KEY` or `GEMINI_API_KEY`; otherwise degrades to extractive RAG / offline slices / refusal. |
| **2** | **Citation Checker** | **R1** | `legal_compat/citation_checker.py:453-576`; `sc_judgment_index.py:123-288` | `POST /legalmitra/citation-check`, `/citation-check/upload`, `GET /legalmitra/judgments/search` | 38,293 SC open-data records (1950–2026), constitutional & GST s.54 seeds, crosswalk, optional RAG | Deterministic offline verification; `human_review_required: True` + advisory | `test_legalmitra_citation_checker` (28), `test_legalmitra_sc_judgment_index` (17), `test_legalmitra_code_crosswalk` (17) | **Include.** Disclose: no OCR, no HC index, no SCC/AIR page nos., no overruling treatment check. |
| **3** | **Legal Drafting** | **R1** | `template_drafting.py:772-1032`; `template_catalog.py:13-254`; `official_form_bank.py:398-570` | `POST /draft-document`, `GET /v2/templates*`, `POST /v2/templates/render`, `render-pdf`, `/v2/official-forms/*` | 5 launch templates, legacy JSON (opt-in), uploaded PDFs | `draft_status` (`ready`/`needs_more_information`), placeholder & required-field checks, disclaimers | `test_legal_template_drafting` (4), `test_legalmitra_template_strategy` (2), `test_documents_pdf` (5) | **Include.** Deterministic template/PDF rendering (no DOCX export; no LLM customization in `/draft-document`). |
| **4** | **Client Updates** | **R3** | Internal timeline/alerts only (`practice_service.py:197-206,528-595,728-756`) | `POST/GET /legal/matters/{id}/timeline`, `GET /legal/practice/notifications` | Mongo `legal_matter_timeline`, `legal_practice_notifications` | Hardcoded `"sent": False` (`workflow_adapters.py:517-520`) | `test_legalmitra_stage3_practice` (9), `test_legalmitra_stage4_proactive` (7) | **Exclude.** Zero outbound email/WhatsApp/SMS in `legal/`; `core/email_delivery` is audit-log only. |
| **5** | **Client Outreach** | **R3** | None (client CRUD only at `practice_service.py:243-353`) | None | N/A | N/A | None | **Exclude.** No lead capture, campaigns, drip, or CRM exists. |
| **6** | **Case Strategy** | **R2** | `legal_compat/service.py:182-183,379-409` (`court_strategy`/`argument_note`) + `prepare_matter_response` (`workflow_definitions.py:84-104`) + `generate_matter_brief` (`practice_service.py:762-1016`) | `POST /legal-research`, `POST /legal/workflows/runs`, `POST /legal/matters/{id}/brief` | Matter metadata, approved extracts, timeline, RAG | Step human gates (`RESEARCH`, `DRAFT`, `HUMAN_REVIEW`), `ready_to_file` confirm, `human_review_required: True` | `test_legalmitra_stage5_workflows` (12), `test_legalmitra_stage5_http` (2), `test_legalmitra_stage3_practice` (9) | **Include (adapter).** Fix empty `rag_result` (`citations: []`) in `workflow_adapters.py:163-168` inside adapter wiring. |
| **7** | **Case Law Monitoring** | **R4** | `/major-cases`, `/legal-news` (`legal_compat/router.py:1123-1316`); reactive `sync_worker.py:309-482` | `GET /major-cases`, `/legal-news`, `/public-*`, `/legal-sync/queue`, `POST /legal-sync/run-once` | Google News RSS (6h cache, 15/30d window), `rag_documents`, `rag_sync_queue` | None | `test_legalmitra_live_intel_recency` (5), `test_legal_compat_defusedxml` (1) | **Hold.** Passive RSS feed + reactive sync only; no watchlists, docket scrapers, overruling checks, or alert push. |
| **8** | **Hearing Preparation** | **R3** | `"planned"` stub (`workflow_definitions.py:13-18`) | None runnable | `legal_matters`, `legal_matter_timeline` (unlinked to `legal_diary_entries`) | N/A | None dedicated | **Exclude.** Dedicated workflow unbuilt. Basic hearing reminders absorbed by **#13**. |
| **9** | **Contract Review** | **R3** | `"planned"` stub (`workflow_definitions.py:19-24`); static stub `POST /review-document` (`legal_compat/router.py:1649-1694`) | `POST /review-document` (stub only) | Disk upload + `legal_upload_records` | None (3 hardcoded generic bullets) | None for clause review | **Exclude.** No PDF/DOCX clause extraction, risk scoring, or LLM contract review exists. |
| **10** | **Contract Negotiation** | **R3** | Absent (0 hits for `negotiat`/`redline` in `app/`) | None | N/A | N/A | None | **Exclude.** Zero implementation. |
| **11** | **Legal Document Intelligence** | **R2** | `rag/service.py:380-833` + `extract_service.py:26-531` + `custody_service.py:21-231` | `POST /rag/documents`, `POST /rag/query`, `GET /rag/acts`, `POST /legal/matters/{id}/documents/{doc_id}/extracts*` | Mongo `rag_*`, `legal_matter_extracts`/`chunks`, `legal_practice_settings` | Explicit `approve_extract` + `apply_case_card_suggestions`; `chamber_lan` fail-closed gates; 3-gate RAG threshold | `test_rag_service` (8), `test_rag_fallback` (4), `test_legalmitra_doc_custody` (7), `test_legalmitra_doc_custody_p2` (10) | **Include (adapter).** Disclose: **no OCR engine or binary upload** in `legal/`; default embedding is `hash-v2`. |
| **12** | **Evidence Analysis** | **R3** | Filename/keyword checklist only (`workflow_adapters.py:266-352`) | Internal step in `prepare_matter_response` only | `legal_matter_documents`, approved chunks | Checklist output only | Incidental in `test_legalmitra_doc_custody_p2` | **Exclude.** Not chronology, contradiction, or evidentiary analysis. |
| **13** | **Case Diary & Deadline** | **R1** | `proactive_service.py:288-1056` + `practice_dashboard.py:35-80` + `/diary` (`legal_compat/router.py:2154-2226`) | `GET/POST /legal/practice/morning-brief`, `GET/PATCH /legal/practice/alerts*`, `GET/POST /legal/diary` | Mongo `legal_matters`, `legal_practice_alerts`, `legal_practice_notifications`, `legal_morning_briefs`, `legal_diary_entries` | `snoozed`/`resolved`/`dismissed` states; `human_review_required: True` on brief | `test_legalmitra_stage4_proactive` (7), `test_legalmitra_stage4_http` (3) | **Include.** Disclose: no limitation calculator, no background push cron, no court-calendar sync. |
| **14** | **Legal Billing & Fee Management** | **R1** | `billing_service.py:242-734` + `billing_accounting.py:24-149` | `GET /legal/practice/fees/summary`, `/invoices*`, `collections`, `gl-map`, `time-entries` | Mongo `legal_fee_*` + optional PG `accounts`/`journal_entries`/`journal_lines` | `confirm=True` on void; dual-gated MitraBooks GL posting (`false` default); idempotent collections | `test_legalmitra_stage6_billing` (7), `test_legalmitra_stage6_http` (2) | **Include.** Disclose: no trust/retainer accounting, no unbilled-time-to-invoice converter, flat tax % (no CGST/SGST/IGST split). |
| **15** | **Client Intake & Conflict Check** | **R3** | Client CRUD only (`practice_service.py:243-353`); conflict check absent repo-wide | `POST/GET/PATCH /legal/clients` | Mongo `legal_clients` (`opposite_party` unindexed plain string) | None | CRUD only | **Exclude.** Zero conflict-of-interest detection anywhere in the repo. |
| **16** | **Statutory Tax & Payroll Compliance Calendar** | **R2** | `office_ai/agents/compliance_calendar.py:1-139` (pure, zero I/O, zero DB) | None standalone yet (currently called inside `office_ai/agents/runtime.py:25-180`) | Declarative Python rule tables (`_MONTHLY_RULES`, `_QUARTERLY_RULES`, `_ANNUAL_RULES`) | Mandatory `EXTENSION_NOTE` on every returned item (`line 21`) | `test_office_ai_agents.py:206-247` | **Include (cross-product shared R2 — CA & Legal Advisors).** Wrap `upcoming_deadlines(...)` behind common AgentCloud adapter. Disclose v1 scope below. |
| **17** | **Legal Due Diligence** | **R3** | Absent (0 hits for `due_diligence`/`diligence` in `app/`) | None | N/A | N/A | None | **Exclude.** Zero implementation. |
| **18** | **DPDP Compliance** | **R3** | Prompt guardrail (`service.py:212-216`), act filter (`legal_act_registry.py:96-99`), template clauses | None dedicated | N/A | N/A | None dedicated | **Exclude.** Prompt/template mentions are not a DPDP compliance workflow. |
| **19** | **Tax Litigation & Notice Response** | **R2** | `prepare_matter_response` with `gst_notice` / `income_tax_notice` templates (`workflow_definitions.py:111-135`, `workflow_service.py:185-190`) + `offline_fallbacks.py:40-413` | `POST /legal/workflows/runs` (template param) | Matter docs, checklists, 2 offline slices (CGST s.54, IT s.139) | Stage 5 human gates + `ready_to_file` confirm | `test_legalmitra_stage5_workflows` (12), `test_legalmitra_rag_contract` (8) | **Include (adapter).** Reuse `prepare_matter_response` template packs; `gst_notice_reply`/`income_tax_notice` are `"planned"` labels. |
| **20** | **Property Legal Verification** | **R3** | Absent (0 title/encumbrance/deed verification in `app/`) | None | N/A | N/A | None | **Exclude.** Zero implementation. |

---

## 3. Shared Engine Architecture (5 Engines → 9 Commercial Agents)

```text
1. Research, Citation & Drafting Engine (app/modules/legal_compat/ + app/modules/rag/)
   ├── #1 Legal Research Agent (R1)
   ├── #2 Citation Checker Agent (R1)
   ├── #3 Legal Drafting Agent (R1)
   └── #11 Legal Document Intelligence Agent (R2 — shared with extract_service/custody_service)

2. Stage 5 Guided Workflow Engine (prepare_matter_response in app/modules/legal/workflow_*)
   ├── #6 Case Strategy Agent (R2 — plus court_strategy mode & matter brief)
   └── #19 Tax Litigation & Notice Response Agent (R2 — gst_notice / income_tax_notice templates)

3. Practice Proactive & Diary Engine (app/modules/legal/proactive_* + practice_dashboard.py)
   └── #13 Case Diary & Deadline Agent (R1)

4. Legal Billing & GL Engine (app/modules/legal/billing_*)
   └── #14 Legal Billing & Fee Management Agent (R1)

5. Statutory Tax & Payroll Calendar Engine (app/modules/office_ai/agents/compliance_calendar.py)
   └── #16 Statutory Tax & Payroll Compliance Calendar (R2 — shared CA + Legal Advisors)
```

---

## 4. Honest v1 Scope Boundaries — Agent #16 (`compliance_calendar.py`)

**Included out of the box (0 new domain logic):**
- **GST (Regular monthly):** `GSTR-1` (11th), `GSTR-3B` (20th)
- **GST (Composition):** `CMP-08` (quarterly), `GSTR-4` (Apr 30)
- **TDS/TCS:** Monthly deposit (7th; March override Apr 30), quarterly returns `24Q/26Q`
- **Payroll:** `PF (EPF)` & `ESI` payment/ECR (15th)
- **Income Tax:** `Advance tax` instalments (Jun 15, Sep 15, Dec 15, Mar 15)
- **Mandatory disclaimer:** Every item carries `EXTENSION_NOTE = "Standard due date; check for any government extension."`

**Explicitly excluded from v1 (would require new dev — do not claim):**
- QRMP / IFF GST schemes (not modelled in `compliance_calendar.py:8`)
- ITR / Tax Audit / ROC / MCA / Companies Act / SEBI / Labour Law / DPDP calendars
- Live government extension tracking or automated push alerts
- Per-client "filed vs. pending" compliance status tracking

---

## 5. Mandatory Security & Integration Gates (Before AgentCloud Exposure)

1. **Global retention cleanup bug** (`legal_compat/router.py:1509-1513`, `retention.py:289-312`): `POST /api/v1/legalmitra/retention/cleanup` lets `Role.tenant_admin` delete expired records across **all tenants**. Must restrict/tenant-scope before exposure.
2. **Missing module gate on `legal_compat`:** Add `require_enabled_module("legal")` enforcement (currently absent across `legal_compat` routers, allowing other-product JWTs to call them).
3. **`X-App-Key` validation divergence:** Lock `app_key` to `current_user["app_key"]` consistently (matching `/api/v1/rag/*`).
4. **Intra-tenant RBAC on approvals:** Restrict `approve_step`, `reject_step`, `ready_to_file`, and `approve_extract` so `viewer` roles cannot approve.
5. **Audit logging hardening:** Stop swallowing `log_audit_event` exceptions silently (`try/except Exception: pass`) and add missing audit log to `approve_extract` (`extract_service.py:375-415`).
6. **Workflow `RESEARCH` adapter wiring:** Connect `workflow_adapters.py:163-168` to real RAG + approved chunks instead of passing empty `citations: []`.
7. **Async safety & SSRF:** Move sync Tavily calls (`legal_web_search.py:149,233`) off the event loop; add SSRF/size caps to `jit_service.py:105` PDF fetch.
8. **MongoDB vs. PostgreSQL 16 boundary:** Keep clean API/adapter boundary between LegalMitra (MongoDB `legal_*`, `rag_*`) and AgentCloud (PostgreSQL 16 + RLS). `#16` has zero DB dependency and integrates cleanly as a pure stateless service.
9. **Live integration tests:** Stage 3–6 and RAG tests currently use in-memory `FakeCollection` mocks; require real integration tests before production claims.
10. **Cost/API disclosure:** `#1`/`#6` LLM synthesis needs `ANTHROPIC_API_KEY` or `GEMINI_API_KEY`; semantic RAG needs non-`hash` embeddings; Tavily needs `TAVILY_API_KEY`.
11. **Diary failure-handling defects:** Legacy `GET/POST /api/v1/legal/diary` (`legal_compat/router.py:2154-2226`) stores standalone `{entry_id, title, content, tags}` without `matter_id` linkage or structured error/retry handling; verify failure-handling paths before AgentCloud exposure.
12. **Statutory calendar rule accuracy & applicability:** `compliance_calendar.py` encodes standard due dates only (no QRMP/IFF, no live extension notifications, no client filing-status tracking). Professional verification of rule accuracy, statutory exceptions, and government extensions is mandatory; always surface `EXTENSION_NOTE`.

*Eligibility is not production readiness. An AgentCloud adapter alone does not resolve vulnerabilities inside existing LegalMitra endpoints.*

---

## 6. Founder Decision Register

| ID | Decision | Status | Date |
|---|---|---|---|
| **LDR-01** | Adopt strict **Reuse First — No New Domain Development** policy for all 20 Legal AI agents; zero obligation to reach 20. | Approved | 14 Dec 2026 |
| **LDR-02** | Retain **5 R1** (#1, #2, #3, #13, #14) and **3 LegalMitra R2** (#6, #11, #19) agents; hold **1 R4** (#7); exclude **10 R3** (#4, #5, #8, #9, #10, #12, #15, #17, #18, #20). | Approved | 14 Dec 2026 |
| **LDR-03** | Approve cross-product reuse of `app/modules/office_ai/agents/compliance_calendar.py` as **Agent #16 — Statutory Tax & Payroll Compliance Calendar Agent (R2 — Shared)** for Finance, CA, and Legal Advisor workforces with independent entitlements and zero duplication. | Approved | 14 Dec 2026 |
| **LDR-04** | Preserve the **finance-first AgentCloud roadmap**; Legal AI agent implementation remains deferred and separately gated. | Approved | 14 Dec 2026 |
| **LDR-05** | Keep `D:\sanmitra_unified-Next` strictly read-only; zero new domain engines or expenditure (**₹0 / $0**). | Approved | 14 Dec 2026 |

---

## 7. Future Legal Vertical Implementation Sequence (Deferred — Not Authorized Yet)

1. Complete AgentCloud core platform phases (**3B.2C → 3B.2D → 3B.2E → 3B.2F**) and **CFO Agent MVP** (finance-first priority).
2. Remediate mandatory LegalMitra security gates (§5 items 1–12) before exposing any endpoint.
3. Expose shared **#16 Statutory Tax & Payroll Compliance Calendar Agent** via a stateless common AgentCloud adapter (serves Finance, CA & Legal independently).
4. Expose **R1 agents** (#1, #2, #3, #13, #14) via common AgentCloud API adapters with per-agent entitlements.
5. Wire and verify **R2 agents** (#6, #11, #19) including `workflow_adapters.py` RAG connection and honest v1 disclosures.
6. Re-evaluate **R4 (#7 Case Law Monitoring)** only if verified watchlists/alerts exist without new domain development.

---

## 8. Test Evidence Summary (`D:\sanmitra_unified-Next\tests\`)

- **38** matching legal/RAG/doc test files totaling **295** `def test_` functions (in-memory mocks for Stage 3–6 and RAG; HTTP auth/tenancy tests in `test_legal_auth.py` [22]).
- `compliance_calendar.py` verified in `tests/test_office_ai_agents.py:206-247`.
- Reference repository `D:\sanmitra_unified-Next` remains strictly unmodified.
