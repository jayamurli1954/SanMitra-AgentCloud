# Phase 3F.3 — Browser & Customer Acceptance Report

**Branch:** `phase3f/browser-customer-acceptance`  
**Phase 3F.2 Baseline (`main`):** `147953623eecd043a8dc883f3931a72b9bf86a1b` (PR #31 merged, CI `49346720801` passed 3/3)  
**Database Revision:** `20261214_0010` (`9` `FORCE RLS` tables, `13` finite monetary `CHECK` constraints)  
**New Dependencies / Migrations:** **0 / 0**  
**Additional Expenditure:** **₹0 / $0**  
**Status:** Submitted as draft PR (**unmerged**). Phase 3F.4 has **not** commenced.

## 1. Execution Method Distinction
- **Automated unit/integration tests:** Node 24 built-in `frontend/tests/frontend.test.mjs` (`9/9`), backend PostgreSQL suite (`158` CI / `153` local), Phase 2 PoC (`21/21`).
- **Live browser verification (manual-style built-in Chromium subagent):** Executed against real running FastAPI + PostgreSQL `agentcloud_test` (`20261214_0010`) + Vite dev server (`5173`) and default production preview build (`4173`).

## 2. Verified Scenarios
| Scenario | Server | Outcome | Evidence |
|---|---|---|---|
| **Production build auth lockout (`FE-P03.F`)** | `127.0.0.1:4173` (default `vite build`) | **PASS** — `#jwt-input` absent (`count === 0`), fail-closed message displayed | `screenshots_3f3/01_prod_auth_lockout_1440.png` |
| **Synthetic sign-in & Executive Dashboard** | `127.0.0.1:5173` + API `8000` | **PASS** — Cash `₹8,00,000.00`, AR `₹9,50,000.00`, AP `₹50,00,000.00` | `screenshots_3f3/02_dashboard_1440.png` |
| **Payables aged >1y / >3y (`RI-MVP-01`)** | `127.0.0.1:5173` | **PASS** — `91+`: `2` items, `₹35,00,000.00`; `Old Vendor 3Y` (`1200d`, `₹20L`) & `Old Vendor 1Y` (`400d`, `₹15L`) | `screenshots_3f3/03_payables_aged_creditors_1440.png` |
| **Business Brief 12 sections (`RI-MVP-01`)** | `127.0.0.1:5173` | **PASS** — GST `"Not provided"`, 0 forbidden legal/tax phrases | `screenshots_3f3/04_business_brief_ri_mvp_01_1440.png` |
| **Pending entitlement workspace switch** | `127.0.0.1:5173` | **PASS** — Banner reads **`Activation pending`** (NOT `Access revoked`), `Upload Workbook` hidden, prior data cleared | `screenshots_3f3/05_pending_entitlement_banner_1440.png` |
| **Sign Out** | `127.0.0.1:5173` | **PASS** — Returned to Sign-In at `#/dashboard`, zero state retained | Browser log |
| **Console errors** | Both origins | **PASS** — `0` console errors across all steps | Browser log |

## 3. Remaining Open / Deferred Scenarios
Automated Playwright CI sweeps, live negative-upload click-throughs (`HTTP 422`/`413`/`408`/`503` via file chooser), live Supabase Auth/SMTP, and `SF-P01`–`SF-P04` remain explicitly open before live customer pilot / Phase 3F.4.
