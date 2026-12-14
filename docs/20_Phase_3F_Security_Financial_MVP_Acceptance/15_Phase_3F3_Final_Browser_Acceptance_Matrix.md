# Phase 3F.3 — Final Browser & Customer Acceptance Matrix (`BA-F01`–`BA-F10`)

- **Branch:** `phase3f/browser-customer-acceptance` (draft **PR #32**, unmerged)
- **Database Revision:** `20261214_0010` (`agentcloud_test`, `9` `FORCE RLS` tables, `13` finite monetary `CHECK` constraints)
- **Additional Expenditure:** `₹0 / $0`
- **Allowed Status Labels:** `Verified`, `Partially verified`, `Failed`, `Not tested`, `Deferred with explicit justification`

> This matrix strictly separates **actual real-browser execution** from **live HTTP/TCP tests**, **automated backend/frontend tests**, **source inspection**, and **untested assumptions**. No application code or database migrations were changed in this documentation/acceptance verification pass.

---

## 1. Consolidated `BA-F01`–`BA-F10` Acceptance Matrix

| Gate | Requirement | Evidence Layer | Observed Result | Status |
|---|---|---|---|---|
| **BA-F01** | New synthetic user sign-in → workspace creation → pending entitlement | Real browser (`127.0.0.1:5173`, `1440×900`) | `baf-new_user-461fee90@synthetic.test` authenticated (`POST /api/v1/auth/session 200`), rendered `ONBOARDING / Create your business workspace`, created `New Pilot Traders` (`baf-new-pilot-461fee90`, `201`), displayed `Activation pending` (not `Access revoked`), hid `Upload Workbook` (`count=0`), signed out. | **Verified** |
| **BA-F01** | Snapshot History & all 9 customer modules (`Dashboard`, `Upload`, `History`, `Receivables`, `Payables`, `Liquidity`, `Risks`, `Brief`, `Settings`) | Real browser (`127.0.0.1:5173`, `1440×900`) | All modules rendered real DB-persisted snapshots on `Horizon Manufacturing Pvt. Ltd.` with `0` unexpected JS/console errors. Selecting `v7` (`horizon_v1.xlsx`) from `1–10 of 10` switched Dashboard & Brief figures (`₹8,00,000.00` cash, `₹9,50,000.00` AR, `₹50,00,000.00` AP). Screenshots `02`–`04`, `10`–`13`. | **Verified** |
| **BA-F01** | Complete upload-to-report journey solely via browser file chooser (incl. template download) | Real browser + live HTTP API | Browser file-chooser executed `invalid_zip.xlsx` (`422`) and `oversized.xlsx` (`ERR_CONNECTION_RESET`). Valid fixtures (`horizon_v1.xlsx`, replay, `no_control_totals.xlsx`, `horizon_v2.xlsx`) were uploaded via live HTTP `POST` to `127.0.0.1:8000` due to webview sandbox `Buffer`/`read_file` limits; template download was not clicked in browser. | **Partially verified** |
| **BA-F02** | `invalid_zip.xlsx` rejection in browser UI | Real browser (`setInputFiles`) | Returned HTTP `422`, UI displayed `Validation Result: REJECTED`, `INVALID_FILE_SIGNATURE`, `Report eligible: No`. Screenshot `09_upload_invalid_signature_422_1440.png`. | **Verified** |
| **BA-F02** | `mismatch.xlsx` (`CONTROL_TOTAL_MISMATCH`), `credit_note.xlsx` (`UNSUPPORTED_TRANSACTION_TYPE`), duplicate replay (`horizon_v1.xlsx` → `200`), `no_control_totals.xlsx` (`201` disclosed) | Live HTTP API (`127.0.0.1:8000` on `agentcloud_test`) | `mismatch.xlsx` → `422` (`reconciliation_failed`, `report_eligible: false`); `credit_note.xlsx` → `422` (`UNSUPPORTED_TRANSACTION_TYPE`, `report_eligible: false`); `horizon_v1.xlsx` initial → `201`, replay → `200` (same `upload_id`); `no_control_totals.xlsx` → `201` (`Not independently reconciled`). | **Verified** |
| **BA-F02** | `oversized.xlsx` (`5,308,416` bytes, `>5 MiB`) rejection UX | Real browser + live HTTP API | Backend correctly returned `413` `{"detail": "Uploaded workbook exceeds the 5 MiB limit."}` over direct HTTP, but Uvicorn closed the socket before draining the 5+ MiB body (`WinError 10054` / browser `net::ERR_CONNECTION_RESET`). Because `UploadWizard` has no client-side `5 MiB` guard, browser displayed generic `Failed to fetch`. See **`BA-GAP-01`**. | **Partially verified** |
| **BA-F02** | Parser timeout (`408`) & overload (`503`) | Backend automated tests (`test_phase_3f2_acceptance.py`) | Verified in `test_sf_f05_parser_timeout_recovery_and_no_orphans` (`408`, 0 orphan children, semaphore recovered) and `test_sf_f05_bounded_concurrency_overload_rejection` (`503`). Not triggered through production UI hooks. | **Deferred with explicit justification** |
| **BA-F03** | `FE-P01` live periodic revalidation concealment after out-of-band DB session revocation | Real browser + out-of-band PostgreSQL update | `reval_owner` session `c8c8f597-e2e1-44ce-a0c6-e98ec9ead70a` revoked at `2026-12-14T17:45:49.242Z`. Without refreshing or navigating, automatic `GET /api/v1/onboarding/status` returned `401`, concealing all figures by `2026-12-14T17:46:44.212Z` (**`~46s–54.97s`**, within `60s` interval). Message: `"Your session has expired. Please sign in again."` Zero `₹` figures remained in DOM. Screenshot `16_ba_f03_revoked_concealed_1440.png`. | **Verified** |
| **BA-F03** | Network-failure 2-strike fail-closed concealment, recovery, background/foreground tab switch, and in-flight logout race | Frontend unit tests + source inspection | Covered in `frontend/tests/frontend.test.mjs` and `App.tsx` (`MAX_CONSECUTIVE_REVALIDATE_FAILURES = 2`, `visibilitychange`, `sessionGeneration` guards). Not individually induced with live network fault injection in browser. | **Partially verified** |
| **BA-F04** | `FE-P02` Business Brief exports (`Copy Plain Text`, `Download Markdown`, `Print / Save PDF`) | Real browser (`1440×900`) | Clicked `Copy Plain Text` → `"Plain-text brief copied. Note: copied data leaves AgentCloud's memory-only boundary."`; clicked `Download Markdown` → triggered `sanmitra_cfo_brief_BAF-461FEE90_2026-12-14_v7.md` with memory-only boundary disclosure; `Print / Save PDF` present and enabled (`disabled=false`). | **Verified** |
| **BA-F04** | Downloaded `.md` byte-level UTF-8 `₹` inspection & revoked-state export blocking | Source inspection / automated checks | Webview sandbox does not expose host download bytes to inspect the saved `.md` file directly after click; print dialog not blocked on OS modal. | **Partially verified** |
| **BA-F05** | Customer states: unauthenticated, prod auth lockout, workspace required, pending entitlement, owner, analyst, viewer read-only UI + backend `403`, archived hidden in UI, post-logout `401` | Real browser + live HTTP API | Prod lockout (`01_prod_auth_lockout_1440.png`), `viewer` hides `Upload Workbook` + `#/upload` shows read-only text + backend `POST /uploads` returns `403`, `analyst` sees `Upload Workbook` + reports, `Pending Pilot LLP` clears Horizon data and hides upload, `Archived Test Co` excluded from workspace switcher, signed-out token returns `401`. | **Verified** |
| **BA-F05** | Direct backend rejection for `archived` workspace using an active session | Not separately re-run after sign-out | Owner session was already signed out when `ARCHIVED_LIST`/`ARCHIVED_UPLOAD` executed (`401`). Covered in backend workspace security tests (`test_workspace_security_acceptance_3b3c.py`). | **Partially verified** |
| **BA-F06** | Mobile `Menu` open/close, keyboard focus ring, WCAG 2.1 contrast ratios | Real browser (`360×800` & `1440×900`) | `Tab` x3 focuses `Risk Indicators` with visible `2px solid #2f6e5f` outline (`15_keyboard_focus_ring_1440.png`). Live CSS custom property WCAG 2.1 contrast ratios all pass AA/AAA: body `12.31:1`, heading `14.59:1` (on white), primary button `5.97:1`, muted `6.77:1`, caption `4.80:1`. Mobile menu opens/closes and navigates (`14_mobile_menu_open_360.png`). Two real gaps logged: **`BA-GAP-02`** (missing `aria-expanded`) and **`BA-GAP-03`** (`#/receivables` `670px` width on `360px` viewport). | **Partially verified** |
| **BA-F07** | `WR-D02` live TCP socket disconnects (mid-stream upload abort, mid-GET disconnect, close after full send) | Live TCP sockets (`127.0.0.1:8000`) + backend ASGI tests | Mid-stream abort: `delta=0` rows, `/api/health=200`. Mid-GET disconnect: `/api/health=200`, subsequent `GET .../intelligence=200`. Close after full send: `delta=0` rows, `/api/health=200`, zero partial/corrupt rows. Reverse-proxy/OS buffering behavior remains environment-dependent. | **Verified** |
| **BA-F08** | `RI-MVP-01` aged-creditors UI & advisory safety (`Horizon Manufacturing Pvt. Ltd.`, `v7`) | Real browser + backend tests | Total AP `₹50,00,000.00` (`₹20,00,000.00` `1200d`, `₹15,00,000.00` `400d`, `₹15,00,000.00` not yet due). Brief renders all 12 sections; `8. Statutory Exposure` shows `Reported GST Payable: Not provided` & `GST Registration Type: Not provided`. Zero forbidden phrases (`delmos`, `write back`, `section 41`, `taxable income`, `you must claim`). | **Verified** |
| **BA-F09** | Synthetic environment cleanup | Host + PostgreSQL `agentcloud_test` | Both temporary daemons (`5173`, `8000`) stopped; `CLEANED_SYNTHETIC ws=5 users=5 sessions=5 memberships=7 entitlements=3 uploads=11 items=20 audit=40`; all temp scripts/tokens/fixtures deleted from scratch and browser sandbox directories. Zero tokens/secrets in committed files or screenshots. Reference repos untouched. | **Verified** |
| **BA-F10** | Fresh local regression, security audits, docs update, draft PR #32 Linux CI 3/3 | Local CLI + GitHub Actions | See Section 3 and PR #32 latest CI check. | **Verified** |

---

## 2. Newly Discovered Findings (Logged Honestly — No Unrequested Feature Changes)

| ID | Severity | Area | Finding | Recommended Remediation (Post-3F.3 / Pre-Pilot) |
|---|---|---|---|---|
| **BA-GAP-01** | Low–Medium (UX) | `frontend/src/components/Modules.tsx` (`UploadWizard`) | `oversized.xlsx` (`>5 MiB`) correctly triggers FastAPI `HTTP 413`, but Uvicorn closes the socket before draining the 5+ MiB body (`WinError 10054` / `net::ERR_CONNECTION_RESET`), causing the browser to render generic `Failed to fetch` instead of the 5 MiB limit message. | Add a client-side `file.size > 5 * 1024 * 1024` pre-flight guard in `UploadWizard` (keeping backend `413` enforcement authoritative). |
| **BA-GAP-02** | Low (A11y) | `frontend/src/App.tsx` (mobile `Menu` button) | The mobile navigation toggle button does not set `aria-expanded={mobileMenuOpen}` (`getAttribute('aria-expanded')` returned `null` closed and open). | Add `aria-expanded={mobileMenuOpen}` and `aria-controls` on the toggle button. |
| **BA-GAP-03** | Low–Medium (Mobile CSS) | `frontend/src/style.css` (`#/receivables` at `360×800`) | On `#/receivables` at `360×800`, `.two-col` / `.fin-table` expands `main`/`body`/`html` to `670px` wide (`firstCardBoxMobile.width: 642px`), creating horizontal overflow on narrow phones. | Use `minmax(0, 1fr)` on `.two-col` and `min-width: 0` + `overflow-x: auto` table wrapper on cards. |

---

## 3. Screenshot Evidence Index (`screenshots_3f3/`)

| File | Description |
|---|---|
| `01_prod_auth_lockout_1440.png` | Production build auth lockout (`#jwt-input` absent, fail-closed) |
| `02_dashboard_1440.png` | Executive Dashboard (`Horizon Manufacturing Pvt. Ltd.`) |
| `03_payables_aged_creditors_1440.png` | Payables aged creditors (`91+` bucket, `1200d` & `400d`) |
| `04_business_brief_ri_mvp_01_1440.png` | Business Brief 12 sections (`RI-MVP-01`, missing GST `"Not provided"`) |
| `05_pending_entitlement_banner_1440.png` | Pending entitlement isolation (`Pending Pilot LLP`, `"Activation pending"`) |
| `06_responsive_1024.png` | Dashboard at `1024×768` |
| `07_responsive_768.png` | Dashboard at `768×1024` |
| `08_responsive_360.png` | Dashboard at `360×800` |
| `09_upload_invalid_signature_422_1440.png` | Real-browser `invalid_zip.xlsx` rejection (`422 INVALID_FILE_SIGNATURE`) |
| `10_snapshot_history_10_versions_1440.png` | Snapshot History (`1–10 of 10`, `v7` selected) |
| `11_receivables_intelligence_1440.png` | Receivables Intelligence (`₹9.5L` total, `₹1.2L` Due Date Unknown) |
| `12_cash_liquidity_1440.png` | Cash & Liquidity (`₹8L` cash, 7/14/30d gaps) |
| `13_risk_indicators_1440.png` | Risk Indicators (`HIGH`/`MEDIUM` deterministic flags) |
| `14_mobile_menu_open_360.png` | Mobile navigation drawer opened at `360×800` |
| `15_keyboard_focus_ring_1440.png` | Keyboard `Tab` focus outline (`2px solid #2f6e5f`) |
| `16_ba_f03_revoked_concealed_1440.png` | `BA-F03` live post-revocation concealment (`~46s–54.97s`, zero `₹` in DOM) |

---

## 4. Open / Residual Production Gates (Unchanged)

All previously preserved production gates remain open for Phase 3F.4 / Phase 3F.5: `SF-P01`–`SF-P04`, `FI-P03`/`C-06`, `PI-R01`/`PI-R02` residuals, `WR-B03`, `WD-07`, `WD-08`, `ED-F01` (multi-operator), `IS-03`–`IS-05`, `SR-07`, `OPS-01`–`OPS-07`, plus the three newly logged minor Phase 3F.3 browser findings (`BA-GAP-01`, `BA-GAP-02`, `BA-GAP-03`).


---

## 5. `BA-GAP-01`–`BA-GAP-03` Corrections & Verification (14 December 2026)

All three real-browser findings identified during initial Phase 3F.3 acceptance have been corrected with zero new dependencies, zero DB migrations, and zero additional expenditure:

| ID | Fix Summary | Evidence | Status |
|---|---|---|---|
| **BA-GAP-01** | Added `MAX_WORKBOOK_UPLOAD_BYTES = 5 * 1024 * 1024` and `validateWorkbookFileSize()` in `frontend/src/lib/validators.ts`, enforced pre-flight on selection and submission in `UploadWizard` (`frontend/src/components/Modules.tsx`). Backend `HTTP 413` remains authoritative. | Unit test `BA-GAP-01` (`10/10` frontend tests passed). Real browser (`17_ba_gap_01_oversized_client_guard.png`): `oversized_plus_1.xlsx` (`5,242,881` bytes) immediately displayed `"The selected workbook exceeds the 5 MiB upload limit. Please reduce the file size and try again."`, disabled submit button, fired **`0`** `POST .../uploads` requests, and recovered cleanly on follow-up valid file. | **Verified** |
| **BA-GAP-02** | Added `aria-expanded={mobileMenuOpen}`, `aria-controls="primary-sidebar-nav"`, `Escape` dismiss returning focus to `Menu` toggle (`frontend/src/App.tsx`), and `visibility: hidden` on closed mobile drawer (`frontend/src/style.css`). | Real browser (`360×800`, `18_ba_gap_02_mobile_menu_aria.png`): closed `aria-expanded="false"`, open `aria-expanded="true"`, `Escape` closed drawer and returned focus to `Menu` (`menuHasFocusCount=1`), selecting `Receivables` closed drawer and navigated. | **Verified** |
| **BA-GAP-03** | Updated `.two-col` to `minmax(0, 1fr)` at `<=1023px`, added `min-width: 0` on `.card`/`.kpi-card`/`.content`/`.brief-doc`/`.topbar-context`, contained `.table-wrap` scrolling, and wrapped `.brief-header` (`frontend/src/style.css`). | Real browser (`19_ba_gap_03_receivables_360_fixed.png`): at `360×800`, `#/receivables` (`344.67px`), `#/payables` (`344.67px`), `#/liquidity` (`344.67px`), `#/history` (`360px`), and `#/brief` (`344.67px`) all fit `<= 360px`. Spot-checks at `768×1024`, `1024×768`, and `1440×900` all `<= viewport`. | **Verified** |

---

## 6. Explicitly Preserved Residual Browser Acceptance Gates (`BA-P01`–`BA-P05`)

| Residual Gate | Cross-Ref | Preserved Requirements (Not Claimed Fully Verified) |
|---|---|---|
| **BA-P01** | `BA-F01`, `BA-F02` | Successful workbook upload solely through the actual browser file chooser (sandbox lacked `Buffer`/`read_file` mount for large fixtures), actual template download click, negative upload recovery, timeout (`408`) and overload (`503`) customer-facing UI messages, and browser verification of missing due dates / missing control totals. |
| **BA-P02** | `BA-F03`, `FE-P01` | Live entitlement revocation, live membership revocation, network failure and two-failure fail-closed concealment, authorized recovery, background/foreground tab transitions, and delayed response / in-flight context switching. The observed `54.97s` session revocation result is a single measured experiment, not a guaranteed maximum. |
| **BA-P03** | `BA-F04`, `BA-F08`, `FE-P02` | Actual clipboard content inspection, downloaded Markdown byte-level inspection, actual print / print-preview verification, financial & lineage consistency across exports, export blocking following session/entitlement revocation or workspace/snapshot changes, and `RI-MVP-01` advisory safety in actual exported file contents. |
| **BA-P04** | `BA-F07`, `WR-D02` | Deterministic disconnect during isolated parsing, disconnect before persistence, disconnect during an active database transaction, disconnect after confirmed commit, child process lifecycle, transaction & audit outcomes, semaphore recovery, and deployment-specific reverse-proxy behavior. The close-after-send TCP test does **not** prove mid-transaction cancellation. |
| **BA-P05** | `BA-F05`, `BA-F06` | Snapshot History pagination beyond one page (`>25`), full keyboard navigation & focus order, accessible status announcements, actual print layout, active-session archived workspace rejection, and comprehensive accessibility review before commercial release. |

### Updated Screenshot Additions (`screenshots_3f3/`, total `19` PNGs)
- `17_ba_gap_01_oversized_client_guard.png` — `BA-GAP-01` client-side `5 MiB` guard (`0` network POSTs)
- `18_ba_gap_02_mobile_menu_aria.png` — `BA-GAP-02` mobile drawer (`aria-expanded="true"`, `aria-controls="primary-sidebar-nav"`)
- `19_ba_gap_03_receivables_360_fixed.png` — `BA-GAP-03` `#/receivables` at `360×800` (`344.67px <= 360px`, contained table scroll)
