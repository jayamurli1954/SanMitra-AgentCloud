# Phase 3F.3 — Authorization Lifecycle and Export Evidence (`FE-P01`, `FE-P02`)

## 1. Automated Evidence (`frontend/tests/frontend.test.mjs` — `9/9`)
- Request-generation & per-domain request ID guards discard stale success and error callbacks across session, workspace, snapshot, and concurrent requests.
- `UPDATE_ONBOARDING` revocation clears financial state immediately.
- `deriveCustomerState()` distinguishes `pending_entitlement` (`entitlement_status: null`) from `access_revoked`.
- Exhaustive nested financial validators enforce Decimal strings, enums, outer vs nested Business Brief lineage equality, and requested vs returned `upload_id` equality (`ContractValidationError` fail-closed).
- `sanitizeExportFilename()` strips traversal (`..`, `\`, `/`) and unsafe characters.

## 2. Live Browser Verification
- Confirmed workspace switch from entitled `Horizon Manufacturing Pvt. Ltd.` to unentitled `Pending Pilot LLP` immediately cleared financial state, hid `Upload Workbook`, and displayed `"Activation pending"`.
- Confirmed `Sign Out` returned cleanly to Sign-In at `#/dashboard`.
- Confirmed default production build (`vite preview` on `4173`) does **not** render `#jwt-input`.

## 3. Operating Assumptions for `FE-P01` Periodic Revalidation
- Interval: `60s` while sensitive financial reports remain visible and tab is active (`document.visibilityState === "visible"`).
- Triggered immediately on `focus`, `visibilitychange`, navigation, workspace switch, and prior to Copy/Markdown/Print export.
- Worst-case remote revocation detection window = `60s` interval + request timeout + up to 2 consecutive network failures (or longer while browser throttles background tabs). **Do not claim instantaneous remote revocation detection.**


---

## Final `BA-F03` / `BA-F04` / `BA-F05` Live Browser Addendum

- **Live `BA-F03` (`FE-P01`) post-revocation concealment:** PostgreSQL session `c8c8f597-e2e1-44ce-a0c6-e98ec9ead70a` (`reval_owner`) was revoked out-of-band at `2026-12-14T17:45:49.242Z`. Without refreshing or navigating, automatic `GET /api/v1/onboarding/status → 401` concealed all figures by `2026-12-14T17:46:44.212Z` (**`~46s–54.97s`**, within the configured `60s` interval), displaying `"Your session has expired. Please sign in again."` with **zero** `₹` figures remaining in DOM (`16_ba_f03_revoked_concealed_1440.png`).
- **Live `BA-F04` (`FE-P02`) Business Brief exports:** `Copy Plain Text` succeeded (`"Plain-text brief copied. Note: copied data leaves AgentCloud's memory-only boundary."`); `Download Markdown` triggered `sanmitra_cfo_brief_BAF-461FEE90_2026-12-14_v7.md` with memory-only boundary warning; `Print / Save PDF` present and enabled.
- **Live `BA-F05` roles:** `viewer` hides `Upload Workbook`, `#/upload` shows read-only notice, backend `POST /uploads` returns `403`. `analyst` sees `Upload Workbook` and reports. `Pending Pilot LLP` clears Horizon data and hides upload. `Archived Test Co` excluded from workspace switcher. Signed-out `owner` token returns `401`.
