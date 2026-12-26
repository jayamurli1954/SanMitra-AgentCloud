# MitraCFO — Unified Integration Blueprint (`SanMitra-AgentCloud` → `sanmitra_unified-Next`)

**Date:** 26 December 2026  
**Status:** Founder-approved strategic & commercial blueprint (ready for `sanmitra_unified-Next` implementation)  
**Baseline:** `SanMitra-AgentCloud` `main` (`ea49e2c`) · `sanmitra_unified-Next` (`1c51317`) · `SSDV` (`b488475`)

---

## 1. Strategic Decision & Portfolio Split

To eliminate cross-repo duplication and achieve **₹0 extra infrastructure cost** on Render/PostgreSQL/Vercel, **`SanMitra-AgentCloud`**’s Virtual CFO engine (`CFO-01`–`CFO-18`) and React 19 UI will be integrated as a **read-only, modular product (`MitraCFO`)** inside **`sanmitra_unified-Next`**.

| Product | Role & Positioning | Delivery Model |
| :--- | :--- | :--- |
| **`MitraBooks` / `GruhaMitra` / `MandirMitra` / `LegalMitra`** | System of record (transactional accounting, GST, billing, donations, legal) | Existing `sanmitra_unified-Next` Render backend + Vercel frontends |
| **`MitraCFO`** *(this blueprint)* | **Single cloud Virtual CFO & Board Pack** (`CFO-01`–`CFO-18`, Brief, What-If, Actions) | Read-only module inside `sanmitra_unified-Next` + **5th Vercel frontend** at `mitracfo.sanmitratech.in` |
| **`OfficeMitra` (`SSDV`)** | Offline desktop ERP vault for local-only SMEs & CAs (Tally XML/HTTP, GSTR-2B, MSME 43B(h)) | One-time Windows/Mac desktop license + AMC |
| **`Finance Toolkit`** | Free DIY 25-playbook + Excel lead magnet | Static download on `www.sanmitratech.in` |

> **Deduplication rule:** Freeze/retire overlapping partial MIS/forecast/brief code in `sanmitra_unified-Next` (`office_ai` / `frontend/officemitra/`) once `MitraCFO` is live on staging.

---

## 2. Brand Identity & Domain

- **Product Name:** **`MitraCFO`**
- **Tagline:** **`FROM BOOKS TO BOARDROOM.`**
- **Primary Domain:** `mitracfo.sanmitratech.in` *(with `www.mitracfo.sanmitratech.in` optional redirect)*
- **`X-App-Key`:** `mitracfo` *(added to `ALLOWED_APP_KEYS` in `sanmitra_unified-Next`)*
- **Staged Brand Assets (in `frontend/public/`):**
  - [`mitracfo-logo-stacked.png`](../../frontend/public/mitracfo-logo-stacked.png) — Login screen, landing page, Board Pack PDF cover
  - [`mitracfo-logo-sidebar.jpg`](../../frontend/public/mitracfo-logo-sidebar.jpg) — In-app sidebar/header lockup (no tagline for small sizes)
  - [`mitracfo-favicon.jpg`](../../frontend/public/mitracfo-favicon.jpg) — Browser favicon & square app icon

---

## 3. Approved Pricing & Razorpay Subsidy (`app/core/billing/`)

Aligned with `sanmitra_unified-Next`'s existing `app/core/billing/pricing.py` ladder:

| Plan | Standalone *(New/External Users)* | Subsidized Add-On *(Active paid `MitraBooks` / `GruhaMitra` / `MandirMitra` / `LegalMitra`)* | Scope & Limits |
| :--- | :---: | :---: | :--- |
| **Free / Trial** | ₹0 | ₹0 | 1 snapshot / sample view (no Board Pack export) |
| **Starter** *(1 Entity)* | ₹499 / mo · ₹4,999 / yr | **₹249 / mo · ₹2,499 / yr** *(50% off)* | Full `CFO-01`–`CFO-18`, Business Brief, Board Pack, What-If |
| **Growth** *(5 Entities)* | ₹999 / mo · ₹9,999 / yr | **₹499 / mo · ₹4,999 / yr** *(50% off)* | Up to 5 companies/entities, RBAC, Compliance & Action tracker |
| **CA Practice** *(20 Clients)* | ₹2,499 / mo · ₹24,999 / yr | **₹1,499 / mo · ₹14,999 / yr** *(40% off)* | Up to 20 client companies, CA team seats, client advisory packs |

- **Optional top-tier perk:** Include `MitraCFO Starter` (1 entity) at ₹0 for top-tier subscribers (`MitraBooks Growth` ₹14,999/yr, `MitraBooks CA Practice` ₹29,999/yr, `MandirMitra Professional`, `GruhaMitra Professional`).
- **Checkout:** Reuse existing Razorpay Orders / Payment Pages flow with **Annual prepay** emphasized; on payment verification, grant `mitra_cfo` in `enabled_modules` plus `cfo_plan` and `cfo_company_limit`.

---

## 4. Day-1 Scope vs. Phase-2 Scope

- **Day-1 Data Inputs:**
  1. **1-Click Read-Only ERP Sync:** Adapter reading `mitrabooks_connector` (`get_business_dashboard`, `ar_ap_aging`, Trial Balance) into [`SnapshotSchemaV1`](../../backend/app/ingestion/schemas.py) (`source_type="api_sync"`). Never writes to ERP ledgers.
  2. **Hardened `.xlsx` Upload:** Isolated subprocess parser (`openpyxl` + `defusedxml`, 5 MiB cap, concurrency capped at `1` for Render Starter RAM).
- **AI Mode:** **Deterministic-only** at launch (**₹0 LLM token cost**, zero hallucination risk). Optional `office_ai` Q&A deferred to Phase 2.
- **Exports:** Launch with Browser **Print / Save-as-PDF**, **Markdown**, and **Copy Plain Text**; add native 1-click PDF/XLSX via `weasyprint`/`openpyxl` next.
- **Phase-2 Additions (post-launch):** Port `SSDV` TallyPrime XML/CSV Day-Book parser, `GSTR-2B` reconciliation, and `MSME 43B(h)` overdue checks into the same `SnapshotSchemaV1` / `CFO-12` pipeline.
- **Pre-Paid-Launch Gate:** Complete CA/Founder formula & disclaimer sign-offs (`SF-P04`, `FI-P03`, `C-06`).

---

## 5. Technical Integration & Render Safety Plan

### 5.1 Module Mapping (`SanMitra-AgentCloud` → `sanmitra_unified-Next`)
1. **Pure Compute (`~75%`, copy with zero/minimal edits):**
   - `backend/app/cfo/{financial_statements,diagnostics_accounting,treasury_wc,planning_performance,cost_strategy,capex_corpfina,risk_growth,transform_partnering,brief,formatting}.py` → `app/modules/mitra_cfo/engine/`
   - `backend/app/ingestion/{workbook_security,parser,isolated_parser,schemas}.py` → `app/modules/mitra_cfo/ingestion/`
2. **Async & Auth Port (`~25%`):**
   - Port `service.py`, `actions.py`, `compliance.py`, `board_pack.py` from sync `psycopg` to `unified-Next`'s `AsyncSession` (`asyncpg`).
   - Replace `AgentCloud` `RequestContext` / `workspaces` / `entitlements` with `unified-Next` JWT/OAuth + `tenant_id` + `enabled_modules` (`mitra_cfo`).
   - Mount routers under `/api/v1/cfo/*` with `X-App-Key: mitracfo`.
3. **5th Vercel Frontend:**
   - Deploy `SanMitra-AgentCloud/frontend` to Vercel (`mitracfo.sanmitratech.in`) with `/api/*` rewrite to Render (zero CORS issues) and `MitraCFO` brand assets.

### 5.2 Render Starter & Zero-Disruption Guardrails
- **Additive-only DB migration (7 tables in `virtual_cfo` schema):**
  - `financial_uploads`, `financial_snapshot_items`, `financial_validation_issues`, `cfo_warning_signals`, `cfo_management_actions`, `cfo_action_history`, `cfo_compliance_obligations`.
  - **Zero `ALTER TABLE`** on any existing `MitraBooks`, `GruhaMitra`, `MandirMitra`, or `LegalMitra` table.
- **PostgreSQL `RLS` on the 7 new tables:** Keep DB-level tenant isolation on `virtual_cfo.*` tables (`SET LOCAL app.current_tenant_id = ...`) without modifying existing apps' tables.
- **Connection pool & RAM safety (`render.yaml`: 512 MB RAM, `PG_POOL_SIZE=8`):**
  - Reuse `unified-Next`'s existing `asyncpg` pool (`app/db/postgres.py`) — do **not** create a second pool.
  - Cap `.xlsx` isolated subprocess concurrency to **`1`**.
- **Rollout:** Verify on Render **staging** (`accounting-stability-gate.yml` + `pytest` green) before manual production release via `backend-v*` tag.
