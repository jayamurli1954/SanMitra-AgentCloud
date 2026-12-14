# Phase 3E.1 — Frontend Architecture & Founder Decision Register

**Status:** Decision Gate — **STOP** before Phase 3E.2 implementation  
**Date:** 14 December 2026

---

## 1. Frontend Security Architecture (`DI-P03`)

- **In-memory auth & financial state only:** Zero `localStorage` / `sessionStorage` / IndexedDB storage of JWTs or financial report payloads. Zero service-worker caching.
- **Strict workspace & upload scoping:** Every in-memory request/state key is `(workspaceId, uploadId, evaluationDate)` with `AbortController` cancellation on switch/unmount to eliminate stale async response races and cross-tenant leakage.
- **Aggressive cleanup:** Clear **all** workspace, upload, intelligence, and Business Brief state immediately on logout, `401` session expiry, `403` entitlement revocation, or workspace switch.
- **Untrusted text rendering:** Render every workbook-derived string (`company_name`, `party`, `bill_no`, validation messages) strictly as React JSX text nodes (**zero** `dangerouslySetInnerHTML`, **zero** raw HTML/Markdown injection).
- **Role-aware UI (supplementary only):** Hide upload controls from `viewer`; backend remains sole security boundary.
- **Zero third-party telemetry:** No external analytics, tracking scripts, or error reporters receiving financial values.

---

## 2. Founder Decision Register (`FE-01`–`FE-08`)

| ID | Topic | Recommended Default (₹0 / $0) | Alternatives | Status |
|---|---|---|---|---|
| `FE-01` | **UI framework & component strategy** | **Pure React 19 + TypeScript + semantic CSS tokens** (extends existing `frontend/src/style.css`; zero new npm dependencies). | Add Tailwind/MUI (new dep review required). | **OPEN** |
| `FE-02` | **Charting library** | **Accessible hand-crafted inline SVG charts** (stacked aging bars, horizontal concentration bars, 7/14/30d liquidity bars) with table fallbacks — zero new npm dependencies, crisp print/PDF output. | Add Recharts/Chart.js (new dep + bundle size). | **OPEN** |
| `FE-03` | **Client routing** | Lightweight History API / hash router in pure TypeScript (zero extra deps; handles all 9 modules cleanly). | Add `react-router-dom`. | **OPEN** |
| `FE-04` | **State & data fetching** | Typed `apiClient.ts` wrapper over `fetch` + `AbortController` + workspace-scoped React Context/Reducer cache (memory-only, zero persistent storage). | Add TanStack Query. | **OPEN** |
| `FE-05` | **Financial caching policy** | **Memory-only, cleared immediately** on logout, `401`/`403`, or workspace switch. Respect backend `Cache-Control: private, no-store`. | None recommended. | **OPEN** |
| `FE-06` | **Business Brief export scope** | **Copy Plain Text**, **Download `.md`** (UTF-8 Blob), and **Browser Print / Print-to-PDF** (`@media print`). No paid PDF server, no email/WhatsApp delivery. | Server-side PDF service (paid/new deps). | **OPEN** |
| `FE-07` | **Responsive scope** | Desktop-first (`≥1024px`) with clean tablet (`768–1023px`) and mobile (`<768px`) adaptation. | Desktop-only. | **OPEN** |
| `FE-08` | **Safe Business Brief rendering** | Render structured 12-section view directly from deterministic JSON via React JSX text nodes (**no** raw Markdown-to-HTML parser → eliminates XSS class entirely!). | Add `marked` + `DOMPurify`. | **OPEN** |
