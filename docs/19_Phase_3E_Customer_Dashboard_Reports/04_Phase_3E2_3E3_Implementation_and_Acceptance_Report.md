# Phase 3E.2 & 3E.3 — Customer Dashboard & Reports: Implementation and Acceptance Report

**Branch:** `phase3e/customer-dashboard-reports`  
**Draft PR:** `#30` (open, draft, **unmerged**)  
**Base (`main`):** `28ee8c211b5d33a8c6746c187b80bc5d30ec99c7` (PR #29, Phase 3D)  
**Database Revision:** `20261214_0009` (`9` `FORCE RLS` tables, `0` new migrations/tables/roles)  
**New Dependencies:** `0` npm, `0` Python  
**Additional Expenditure:** **₹0 / $0**

---

## 1. Independent Review Corrections Matrix (`FE-F01`–`FE-F08`)

| Finding | Status | Resolution Summary |
|---|---|---|
| **FE-F01 — Cross-workspace upload isolation** | **Resolved** | `UploadWizard` is keyed by `buildUploadContextKey(sessionId, workspaceId, role, entitled)` AND resets `file`, `result`, `err`, `uploading`, and native `<input type="file">` ref on context change/unmount. In-flight upload/template requests are aborted via `AbortController`; stale callbacks are dropped using `{ contextKey, reqId }` refs. Browser abort disclaimer notes server may complete an already-received request. |
| **FE-F02 — Authorization lifecycle & cleanup** | **Resolved** | Layered `sessionGeneration`, `generation`, and per-domain request IDs (`metaRequestId`, `uploadsRequestId`, `reportRequestId`) discard stale **success and error** callbacks across session changes, logout, workspace switches, and concurrent requests. Bounded `focus`/navigation revalidation (`15s` cooldown) calls `/api/v1/onboarding/status` and clears financial state if workspace/entitlement is revoked. `classifyAuthFailure()` distinguishes `401` (session expired), `403`/workspace-`404` (access revoked), report-`404` (missing upload only), and `502`/`503`/`504` (service unavailable). Remote-revocation detection window and `DI-P01` backend gate remain documented. |
| **FE-F03 — Role & entitlement experience** | **Resolved** | Explicit `deriveCustomerState()` covers all 7 states (`unauthenticated`, `workspace_required`, `pending_entitlement`, `entitled_ready`, `access_revoked`, `session_expired`, `service_unavailable`). Fixed post-browser-review bug where never-entitled workspaces (`entitlement_status: null`) showed `Access revoked` instead of `Activation pending`. Metadata (`members`, `agents`) and uploads are fetched independently; uploads/CFO routes are skipped when unentitled. `Upload Workbook` nav & dashboard CTA hidden for viewers/unentitled workspaces. Hardcoded Settings availability badges replaced with authoritative backend flags. |
| **FE-F04 — Authentication boundary** | **Resolved (pilot-only)** | Bearer JWT paste UI is strictly fail-closed behind `import.meta.env.DEV || import.meta.env.VITE_ENABLE_DEV_TOKEN_AUTH === "true"`. Default production builds do **not** render the token-entry login. Live Supabase Auth, SMTP, and production login remain open Phase 3F/launch gates. |
| **FE-F05 — API contract & runtime validation** | **Resolved** | Audited frontend against actual backend Pydantic schemas and **fixed 4 real mismatches**: `POST /api/v1/auth/session` nested `session` object; `GET /api/v1/onboarding/status` (`id`, `my_role`, `agents[]`); `GET /api/v1/workspaces/{id}/members` (`items`, `total`); `GET /api/v1/workspaces/{id}/agents` (`items`). Added zero-dependency runtime validators in `frontend/src/lib/validators.ts` that fail closed (`ContractValidationError`). Added real `limit=25&offset=N` pagination and `"Showing X–Y of Z snapshot(s)"` to Snapshot History. |
| **FE-F06 — Business Brief & financial presentation** | **Resolved** | All 12 sections rendered via safe React JSX text nodes (zero `dangerouslySetInnerHTML`, zero custom Markdown parser). Added **Largest customer/supplier exposure** lines, evaluation mode, **future-dated snapshot warning**, complete lineage, and `onBeforeExport` revalidation hook before Copy, Download UTF-8 `.md`, or Print. Verified `sanitizeExportFilename()` strips traversal and unsafe chars. |
| **FE-F07 — Frontend acceptance & CI** | **Resolved** | Added dedicated `frontend-checks` job to `.github/workflows/ci.yml` (Node 24, `npm ci`, `npx tsc --noEmit`, `npm run build`, `node --test tests/frontend.test.mjs`). Expanded Node built-in test suite from 3 → **8 comprehensive tests**. Completed real-browser synthetic customer journey against live FastAPI + PostgreSQL `agentcloud_test`. |
| **FE-F08 — Visual acceptance & approved branding** | **Resolved** | Integrated founder-approved **SanMitra AgentCloud** logo (`frontend/public/sanmitra-agentcloud-logo.jpg`, Concept A) with tagline kept separate in UI text hierarchy across Sign-In, Sidebar, Favicon, Business Brief header, and Print report. Captured **6 real-browser screenshots** under `docs/19_Phase_3E_Customer_Dashboard_Reports/screenshots/`. |

---

## 2. API Contract Audit Findings (Fixed in PR #30)

1. `POST /api/v1/auth/session` — aligned to `{ user, session: { session_id, provider_session_id, status, authenticated_at, expires_at } }`.
2. `GET /api/v1/onboarding/status` — aligned to `workspaces[].id`, `my_role`, `agents[]`.
3. `GET /api/v1/workspaces/{workspace_id}/members` — aligned to `{ items, total }`.
4. `GET /api/v1/workspaces/{workspace_id}/agents` — aligned to `{ workspace_id, my_role, items }`.
5. `GET /api/v1/workspaces/{workspace_id}/financial-ingestion/uploads` — confirmed `{ uploads, total }` with `limit`/`offset` pagination wired.
6. `GET /api/v1/workspaces/{workspace_id}/cfo/uploads/{upload_id}/{intelligence,business-brief}` — confirmed exact Decimal-string contract and runtime validators.

---

## 3. Real-Browser Synthetic Acceptance Evidence (`1440×900`, live FastAPI + PostgreSQL `agentcloud_test`)

- **Console / Network Errors:** **0 console errors**, **0 failed HTTP requests** across the full journey.
- **Logo Verification:** `/sanmitra-agentcloud-logo.jpg` loaded HTTP 200 on Sign-In (`180×180`), Sidebar (`42×42`), and Business Brief (`72×72`).
- **6 Captured Screenshots:**
  - `screenshots/01_executive_dashboard.png` — Cash `₹3,50,000.00`, AR `₹5,80,000.00` (overdue `₹3,60,000.00`), AP `₹4,20,000.00` (overdue `₹2,00,000.00`), Net Trade Exposure `₹1,60,000.00`, 7d Obligations `₹4,00,000.00`, Coverage `87.50%`, Gap `₹50,000.00`, AR/AP Due Date Unknown (`₹70,000.00` / `₹20,000.00`).
  - `screenshots/02_upload_wizard.png` — Values-only `.xlsx` instructions, template download, scoped file input.
  - `screenshots/03_receivables_intelligence.png` — KPIs, Aging & Concentration SVG charts, Top Confirmed Overdue table.
  - `screenshots/04_cash_and_liquidity.png` — Non-double-counted 7d/14d/30d obligations stacked SVG chart & legend.
  - `screenshots/05_business_brief.png` — Logo, all 12 numbered sections, largest customer (`Bharat Infra Ltd`, `₹2,40,000.00`, `41.38%`) & supplier (`Metro Steel`, `₹2,00,000.00`, `47.62%`), full SHA-256 lineage.
  - `screenshots/06_snapshot_history.png` — `v1`, `accepted`, `Reconciled / Reconciled`, `"Showing 1–1 of 1 snapshot(s)"`.
- **Workspace Switch (`Beta Services LLP`, pending entitlement):** Confirmed `Upload Workbook` nav hidden, Acme financial data cleared, Settings showed `Pending entitlement` & `Autonomous CFO Agent Execution: Not yet available`. Banner wording defect (`Access revoked` vs `Activation pending` for `entitlement_status: null`) was caught and **fixed** in `frontend/src/lib/state.ts` with a regression test.
- **Sign Out:** Cleared memory-only auth/financial state, reset hash route to `#/dashboard`, returned to Sign-In screen.

*Honest distinction:* Automated Playwright E2E regression tests, multi-width (`360px`/`768px`/`1024px`) automated screenshot sweeps, rejected-workbook upload UI clicks, and live Supabase login remain **Phase 3F** acceptance items.

---

## 4. Fresh Local Verification Counts

| Check | Result |
|---|---|
| `npx tsc --noEmit` | **Passed** |
| `npm run build` (`tsc -b && vite build`) | **Passed** (`built in 324ms`, JS `290.31 kB`, CSS `7.51 kB`) |
| `node --test tests/frontend.test.mjs` | **8 passed, 0 failed** |
| `npm audit --audit-level=moderate` | **0 vulnerabilities** |
| Local backend suite (`agentcloud_test`) | **139 passed, 3 skipped, 1 warning in 45.66s** (3 operator tests run live in Linux CI) |
| Phase 2 synthetic PoC regression | **21 passed in 3.09s** |
| `pip check` | **No broken requirements found** |
| `pip-audit` (`requirements.lock`) | **No known vulnerabilities found** |

---

## 5. Phase 3E Residual Acceptance Gates (`FE-P01`–`FE-P03`) & Preserved Open Gates (Carried Forward to Phase 3F)

### Phase 3E Conditional Merge Residual Gates (Mandatory before Real Customers)

| Gate | Requirement | Status |
|---|---|---|
| **FE-P01 — Authorization lifecycle hardening** | Bounded periodic access revalidation while sensitive financial reports remain visible (current `15s` cooldown limits focus/nav checks only); immediate cleanup on revocation; session expiry & network interruption safety; stale callback protection; export authorization/context revalidation; documented max remote-revocation detection interval. Never claim instantaneous remote revocation detection. | **Open — Phase 3F mandatory** |
| **FE-P02 — Complete financial contract validation** | Expand `frontend/src/lib/validators.ts` to cover every nested structure consumed by the frontend: monetary precision, required vs optional fields, enums, missing vs zero, aging buckets, concentration, risks, management actions, liquidity horizons, workspace/snapshot identity, Business Brief outer vs nested lineage equality, requested vs returned `upload_id`, and post-revalidation export context consistency. Fail closed on mismatch. | **Open — Phase 3F mandatory** |
| **FE-P03 — Complete browser & visual acceptance** | Complete remaining browser matrix: rejected/duplicate/oversized workbook uploads, workspace switch during pending upload, logout during pending requests, delayed callbacks, membership/entitlement revocation, viewer restrictions, Copy/Markdown/Print verification, responsive layouts (`360px`/`768px`/`1024px`/`1440px`), keyboard/a11y, and explicit verification that dev token login cannot be enabled in customer production builds. Preserves `DI-P03` until complete. | **Open — Phase 3F mandatory** |

### Prior Open Gates Preserved for Phase 3F

- `DI-P01`–`DI-P03`: Unified final authz snapshot, mandatory `session_ref`, extreme-value traceability, full automated browser E2E security suite.
- `FI-P01`–`FI-P03`: Hard process timeout for workbook parsing, full `0008↔0009` security catalogue equality, production financial validation.
- `PI-R01`–`PI-R02`, `WD-07`, `WD-08`, `WR-B03`, `WR-D01`, `WR-D02`, `ED-F01`, `IS-03`–`IS-05`, `SR-07`, `C-06`, `FE-R07`, `FE-R08`.
- Live Supabase Auth, SMTP, production deployment, retention/deletion policy, and commercial readiness acceptance.

**Phase 3E Disposition:** Conditionally accepted for merge under Founder Authorization (14 December 2026) with `FE-P01`–`FE-P03` carried forward as mandatory Phase 3F gates.
