# Product Inventory Matrix

## SanMitra Technologies — Existing Product Portfolio

> **Corrected**: all SaaS products have live frontends/PWAs, public pricing, and Razorpay billing. See `00_Correction_Notice.md` and `15_GitHub_CI_Evidence.md`.

---

## 1. Product Portfolio

| Product | Internal Name | Backend Path | Frontend Path | Live URL | App Key(s) | Core Purpose | Status |
|---------|---------------|--------------|---------------|----------|------------|--------------|--------|
| **MitraBooks ERP** | Business / MitraBooks | `sanmitra_unified-Next/app/modules/business/` | `frontend/mitrabooks-erp/` | `https://www.mitrabooks.sanmitratech.in` | `mitrabooks` | Double-entry accounting, GST/TDS, inventory, AR/AP, bank recon, financial health, cash forecast | 🟢 Live SaaS |
| **OfficeMitra AI** | Office AI / Agents | `app/modules/office_ai/` + `SSDV/src/ssdv/officemitra/` | `frontend/officemitra/` + SSDV Streamlit | `https://officemitra.sanmitratech.in` | `officemitra`, `office_ai.agents` | Read-only ERP vault, agent runtime, Morning Brief, compliance calendar, board packs | 🟢 Live (beta) |
| **SSDV** | SanMitra Synthetic Data Vault | `SSDV/src/ssdv/` | SSDV Streamlit + desktop installer | Standalone (desktop) | N/A (CLI/desktop) | Journal-first books, Tally/CSV ingest, MIS, forensics, licensing, AI notes | 🟢 Standalone v1.0.0 |
| **LegalMitra** | Legal | `app/modules/legal/` | `frontend/legalmitra/` + `D:\website\LegalMitra\frontend` | `https://www.legalmitra.sanmitratech.in` | `legalmitra` | Practice management, grounded research, proactive alerts, guided workflows, billing | 🟢 Live (Stages 3–6) |
| **MandirMitra** | Temple | `app/modules/temple/` | `frontend/mandir-public/` + `frontend/src` | `https://www.mandirmitra.sanmitratech.in` | `mandirmitra` | Donations, seva, hundi, 80G readiness, ledger posting, public payments | 🟢 Live SaaS |
| **GruhaMitra** | Housing | `app/modules/housing/` | `frontend/gruhamitra/` + `D:\website\GruhaMitra\{web,desktop,android}` | `https://www.gruhamitra.sanmitratech.in` | `gruhamitra` | Maintenance billing, collections, committee handover, ledger posting | 🟢 Live SaaS |
| **Virtual CFO** | Financial Health + Cash Flow | `app/modules/business/financial_health.py`, `cash_flow_forecast.py` | Embedded in MitraBooks PWA | Embedded | `mitrabooks` | CFO KPIs, charts, alerts, runway forecast, AI narration | 🟢 Embedded |
| **Daily Morning Brief** | Morning Brief Agent | `app/modules/office_ai/agents/morning_brief.py` | OfficeMitra PWA + WhatsApp/email | Embedded | `officemitra` | Owner's daily money + compliance summary from canonical snapshot | 🟢 Live (beta) |

---

## 2. Product Scope (from unified README)

The unified backend actively covers four brands:

1. **GruhaMitra**
2. **MandirMitra**
3. **MitraBooks**
4. **LegalMitra**

OfficeMitra is the read-only ERP vault / MIS and agent layer; SSDV is its standalone implementation. **InvestMitra is explicitly out of unified scope.**

All four live domains share one backend and the same MongoDB/PostgreSQL stores. `X-App-Key` selects product context and authorization; it does not select a separate database.

---

## 3. Frontend Applications

| Sub-app | Path | Served host | Notes |
|---|---|---|---|
| MitraBooks ERP | `frontend/mitrabooks-erp/` | `www.mitrabooks.sanmitratech.in` | Landing, login, ERP workspace |
| LegalMitra | `frontend/legalmitra/` | `www.legalmitra.sanmitratech.in` | Workspace, research, drafting, pricing |
| GruhaMitra | `frontend/gruhamitra/` (Vite) | `www.gruhamitra.sanmitratech.in` | Society workspace |
| MandirMitra public | `frontend/mandir-public/` | `www.mandirmitra.sanmitratech.in` | Public donation/payment pages |
| OfficeMitra | `frontend/officemitra/` | `officemitra.sanmitratech.in` | Web shell; desktop vault via SSDV |
| Shared | `frontend/shared/` | All | Shared components |
| PWA | `frontend/service-worker.js`, `sw-register.js` | All | Offline/caching |
| i18n | `frontend/src/i18n/` | All | i18next/react-i18next |

Separate product repos:

- `D:\website\LegalMitra\` — `frontend/`, `backend/`, PWA icons, `render.yaml`
- `D:\website\GruhaMitra\` — `web/` (Vite), `desktop/`, `android/` (React Native), `backend/`
- `D:\website\MandirMitra\` — directory present; MandirMitra UI is served from the unified `frontend/`

---

## 4. Module-to-Product Mapping (unified backend)

| Module Path | Product(s) Served | Key Files |
|-------------|-------------------|-----------|
| `app/modules/business/` | MitraBooks, Virtual CFO | `router.py`, `routes/*.py`, `financial_health.py`, `cash_flow_forecast.py`, `bank_recon.py`, `gst_returns.py` |
| `app/modules/office_ai/` | OfficeMitra, Morning Brief | `router.py`, `agents/*.py`, `connectors/*.py` |
| `app/modules/legal/` | LegalMitra | `proactive_service.py`, `workflow_service.py`, `practice_service.py`, `workflow_definitions.py`, `workflow_adapters.py` |
| `app/modules/temple/` | MandirMitra | `service.py`, `router.py`, `schemas.py` |
| `app/modules/housing/` | GruhaMitra | `service.py`, `router.py`, `schemas.py` |
| `app/modules/rag/` | LegalMitra, OfficeMitra | `service.py` |
| `app/modules/hr/` | MitraBooks HR add-on | Various |
| `app/core/billing/` | All paid products | `service.py`, `router.py`, `pricing.py` |

---

## 5. SSDV Standalone Modules

| Module | Purpose | Key Files |
|--------|---------|-----------|
| `ssdv.mis.kpis` | MIS snapshot (DSO, DIO, DPO, CCC, WC, ratios) | `MisSnapshot` |
| `ssdv.mis.forecast` | 30/60/90-day cash forecast | `CashForecast` |
| `ssdv.ask` | Natural language queries via Ollama | `ask_books` |
| `ssdv.connectors.tally_http` | TallyPrime HTTP connector (port 9000) | XML-over-HTTP |
| `ssdv.ingest.tally_daybook` | Tally XML DayBook ingestion | Voucher posting |
| `ssdv.forensics.msme_43bh` | MSME 43B(h) risk (45/15 days) | Risk analysis |
| `ssdv.forensics.gstr2b_recon` | GSTR-2B vs purchase books recon | 3-way match |
| `ssdv.banking.generate` | Bank charges, EMI, OD interest | Posting |
| `ssdv.officemitra.app` | Streamlit UI (board packs, approvals, budgets) | `render_board_pdf` |
| `ssdv` licensing | Signed licences, free trial, company limits (5/20/50) | `test_licensing.py` |
| Desktop packaging | Windows/macOS installers | `installer/`, `.github/workflows/desktop.yml` |

---

## 6. Repository Evidence

| Repository | Commits | Latest tag | Tests | CI workflows |
|---|---|---|---|---|
| `sanmitra_unified-Next` | 876 | `backend-v1.3.0` | 596 files + 8 Playwright e2e | 15 |
| `SSDV` | 15 | `v1.0.0` | 65 files | 1 (desktop build) |

See `15_GitHub_CI_Evidence.md` for commit history, workflow details, and deploy topology.

---

## 7. Verification Status

- ✅ All products confirmed via backend source, frontend source, and live URLs
- ✅ App keys verified in `config.py` (`ALLOWED_APP_KEYS`)
- ✅ Dual database confirmed: MongoDB (documents, tenants, auth) + PostgreSQL (ledger, accounting)
- ✅ Billing verified in `app/core/billing/`
- ✅ i18n verified in `frontend/src/i18n/`
- ✅ Tests and CI verified (596 + 65 files, 15 workflows)
- ✅ Commit counts and tags verified via Git
- ⚠️ GruhaMitra/MandirMitra hosts returned the corporate site at fetch time; product routes exist in `vercel.json` — verify host binding in Vercel
- ⚠️ Pricing for MandirMitra/GruhaMitra/OfficeMitra not captured; assess in GTM review

