# Phase 3E.1 — Information Architecture & Design System

**Status:** Design Package — **STOP** before Phase 3E.2 implementation  
**Date:** 14 December 2026

---

## 1. Navigation Hierarchy (9 Customer-Facing Modules)

Desktop-first left sidebar (`240px`) + top context bar (Workspace selector, Company / Reporting Date / Snapshot Version badge, Staleness pill, User/Role menu) + main content canvas:

1. **Executive Dashboard** — Cash & Bank, Total AR/AP, Net Trade Exposure, Confirmed Overdue AR/AP, Unknown Due Dates, 7d Obligations & Funding Gap, Top Risks, Prioritized Actions, quick link to Business Brief.
2. **Financial Upload Wizard** — Workspace check → Download values-only `.xlsx` template → Contract checklist (`INR`, ordinary invoices/bills only, no formulas) → Streamed upload with progress → Accepted / Rejected status → Structured validation issues & `C-02` reconciliation panel → Link to CFO Intelligence.
3. **Snapshot History** — Table of uploads (`version_number`, `company_name`, `as_of_date`, `status`, `report_eligible`, `AR/AP recon`). Rejected/ineligible snapshots clearly marked and blocked from report view.
4. **Receivables Intelligence** — Confirmed overdue, Due today, Not yet due, Due Date Unknown (`C-01`), Aging bar chart (`1–30`, `31–60`, `61–90`, `91+ days`), Top-5 overdue table, Customer concentration (`Top-1/3/5`).
5. **Payables Intelligence** — Symmetric view for supplier liabilities, aging, upcoming obligations, supplier concentration.
6. **Cash & Liquidity** — Non-double-counted `7d` / `14d` / `30d` horizon comparison bars (explicitly distinguishing overdue + due today + strictly future horizon), cash coverage ratio, indicative funding gap, and scheduled receivables caveat.
7. **Financial Risk Indicators** — Explainable rule table (`code`, `severity`, `observed_value`, `threshold`, `explanation`, heuristic disclaimer — **no** unexplained composite score).
8. **CFO Business Brief** — Professional 12-section report viewer with Copy Plain Text, Download `.md`, and browser Print / Print-to-PDF (`@media print` stylesheet — **₹0** cost).
9. **Workspace & Account Settings** — Members & roles (`owner`/`admin`/`analyst`/`viewer`), commercial entitlement status, availability flags, logout.

---

## 2. Design System Tokens (Extending `frontend/src/style.css`)

- **Surfaces:** Canvas `#f4f7f7`, Card `#ffffff`, Subtle `#eef3f2`, Border `#d7e3e1`.
- **Ink:** Primary `#102b3f`, Body `#173247`, Muted `#5c6e78`, Caption `#829198`.
- **Semantic (accessible — always paired with icon/text badge, never color alone!):**
  - Positive / Reconciled: `#168065` (bg `#e8f4f0`)
  - Accent / Primary Action: `#438c7a`
  - Warning / Medium / Unreconciled: `#b68a36` (bg `#f9f3e6`)
  - High / Critical / Failed: `#bc5c52` (bg `#faeae8`)
  - Info / Unknown / Historical Override: `#3b6998` (bg `#eaf0f6`)
- **Typography:** Inter system stack; `font-variant-numeric: tabular-nums` on **every** financial figure and table column.
- **Responsive breakpoints:** Desktop `≥1024px` (fixed sidebar), Tablet `768–1023px` (collapsible rail), Mobile `<768px` (drawer menu, stacked KPI grid, horizontal-scroll tables).
- **Accessibility:** WCAG AA contrast, semantic landmarks (`nav`, `main`, `section`, `table`), keyboard focus rings, `aria-live="polite"` for upload & status changes, chart `<title>`/`<desc>` + accessible data table fallback.
