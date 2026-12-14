# Phase 3E — Frontend Acceptance Test Plan

**Status:** Proposed acceptance matrix (to execute in Phase 3E.3)  
**Date:** 14 December 2026

| Test ID | Scenario | Expected Outcome |
|---|---|---|
| `T-3E-01` | TypeScript strict build (`npm run build` / `tsc -b && vite build`) | Clean zero-error production bundle. |
| `T-3E-02` | Auth flow & session expiry (`401`) | Clears all in-memory financial state and redirects to sign-in. |
| `T-3E-03` | Workspace switching & stale async response race | `AbortController` cancels prior workspace fetch; zero cross-tenant state leakage. |
| `T-3E-04` | Role matrix (`owner`/`admin`/`analyst`/`viewer`) | `viewer` sees read-only reports; upload CTA hidden/disabled; backend remains authoritative. |
| `T-3E-05` | Upload wizard (`201` created, `200` duplicate, `422` rejected) | Shows clear status, structured validation issues, `C-02` recon status, and template download. |
| `T-3E-06` | Rejected / non-eligible snapshot | Marked ineligible in Snapshot History; cannot open Executive Dashboard or Business Brief. |
| `T-3E-07` | Exact `Decimal` display & distinct null/zero/unknown states | Zero vs Missing vs Unknown vs N/A vs Not Reconciled visually distinct; no JS recalculation. |
| `T-3E-08` | Aging & liquidity charts | No double counting on 7/14/30d bars; accessible labels + table fallback; not color-only. |
| `T-3E-09` | 12-section Business Brief & exports | Clean UTF-8 `₹`, copy plain text, download `.md`, print stylesheet; historical vs current staleness clearly separated. |
| `T-3E-10` | Untrusted workbook strings (`<script>`, Markdown links, multiline) | Rendered strictly as literal escaped text via React JSX (`DI-P03`). |
| `T-3E-11` | Logout & entitlement revocation cleanup | Zero financial payloads remain in memory, `localStorage`, or `sessionStorage`. |
| `T-3E-12` | Responsive layout & keyboard navigation | Usable across desktop/tablet/mobile; visible focus rings & semantic landmarks. |

*Synthetic demo figures only; no real customer financial data.*
