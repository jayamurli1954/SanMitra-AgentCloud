# Phase 3F.1 — Browser and Customer Journey Acceptance Plan (`Phase 3F.3`)

**Gates Covered:** `FE-P01`, `FE-P02`, `FE-P03`, `FE-R07`, `FE-R08`, `DI-P03`.  
**Status:** Planning only — awaiting Phase 3F.3 authorization.

## 1. Required Browser Acceptance Matrix (`FE-P03`)
1. **Workbook negative/edge cases:** Rejected workbook (`HTTP 422` persisted summary), duplicate retry (`HTTP 200`), oversized workbook (`HTTP 413` > 5 MiB), malformed response failing closed.
2. **Cross-workspace & async isolation:** Select Company A file → switch to Company B (file cleared); switch workspace during pending upload; logout during pending requests; delayed callbacks dropped; authorized multi-workspace switching.
3. **Revocation & lifecycle (`FE-P01`):** Periodic revalidation timer while report remains visible; immediate UI cleanup on membership/entitlement revocation; session expiry (`401`); network interruption safe handling; max remote-revocation detection interval documented.
4. **Role restrictions:** Viewer cannot see/trigger Upload Workbook; Viewer retains read-only access to reports; pending entitlement shows `Activation pending` (never `Access revoked`).
5. **Exports & print:** Copy Plain Text, Download UTF-8 `.md` (verify `₹`, filename sanitization, Blob URL revocation, `onBeforeExport` revalidation), and Print / Save-as-PDF preview (`@media print`).
6. **Responsive & Accessibility:** Verify layout and navigation at `360px`, `768px`, `1024px`, and `1440px`; keyboard focus order, visible focus rings, `role="alert"`/`role="status"`, accessible SVG table fallbacks, WCAG AA contrast.
7. **Production build auth lockout:** Build `npm run build` with default env (no `VITE_ENABLE_DEV_TOKEN_AUTH`) and verify in browser that the developer Bearer token input is **absent** and fail-closed.

## 2. Tooling Decision (Zero Unapproved Dependencies)
- **Preferred path:** Existing built-in browser automation (reproducible script/checklist against real FastAPI + PostgreSQL `agentcloud_test`) + Node 24 built-in `node --test`.
- **Optional upgrade:** If automated headless Playwright CI regression is desired, submit a separate dependency approval request detailing package size, Chromium binary download, license, and security posture. **Do not install without explicit Founder approval.**
