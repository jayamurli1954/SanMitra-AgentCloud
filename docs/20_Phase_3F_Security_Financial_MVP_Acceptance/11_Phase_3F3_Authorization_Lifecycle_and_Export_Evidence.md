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
