# Phase 3E.1 — Reuse Assessment & Customer Experience Contract

**Status:** Design Package — **STOP** before Phase 3E.2 implementation  
**Branch:** `phase3e/customer-dashboard-reports`  
**Merged Phase 3D Baseline (`main`):** `28ee8c211b5d33a8c6746c187b80bc5d30ec99c7` (PR #29; CI run `49309878977` passed)  
**Database Revision:** `20261214_0009` (**9 `FORCE RLS` tables**)  
**Date:** 14 December 2026  
**Additional Expenditure:** **₹0 / $0**

---

## 1. Frontend Reuse Assessment (Read-Only)

| Asset | Decision | Notes |
|---|---|---|
| `frontend/package.json` (`react@19.3.1`, `react-dom@19.3.1`, `vite@8.4.2`, `typescript@7.0.2`) | **REUSE** | Zero new npm dependencies required for MVP if Founder approves Option A (`FE-01`, `FE-02`). |
| `frontend/src/style.css` (brand tokens: `#102b3f`, `#173247`, `#438c7a`, `#168065`, `#f4f7f7`, `#d7e3e1`, `#b68a36`, `#bc5c52`) | **REUSE / EXTEND** | Existing clean enterprise palette and Inter system font stack; extend into semantic CFO design tokens. |
| `frontend/public/sanmitra-logo.png` | **REUSE** | Brand mark for sidebar header & print report header. |
| `frontend/src/App.tsx` | **ADAPT** | Currently health-check shell; replace with authenticated multi-module CFO workspace shell. |
| `D:\sanmitra_unified-Next\frontend` & `D:\SSDV` | **REFERENCE ONLY** | Strictly read-only; do not import coupled ERP/Streamlit UI or unverified financial calculations. |

---

## 2. Backend-Authoritative Financial Presentation Contract (`DI-P03`)

- **Backend APIs are the sole source of financial truth.** JavaScript **never** recalculates overdue totals, aging buckets, concentration percentages, liquidity coverage, funding gaps, or risk severities.
- Exact `Decimal` strings from API JSON are preserved verbatim; display formatting applies Indian digit grouping and clean UTF-8 `₹` without altering risk classifications.
- Distinct visual states required for: **`Zero` (`₹0.00`)**, **`Missing` (`Not provided`)**, **`Unknown` (`Due Date Unknown`)**, **`Not applicable` (`N/A — zero denominator`)**, and **`Not independently reconciled` (`C-02` badge)**.
- Availability labels explicitly distinguish:
  - Financial workbook ingestion: **Available**
  - Deterministic CFO reporting & Business Brief: **Available**
  - Autonomous CFO agent execution: **Not yet available** (never advertised as implemented).
- **Synthetic demo notice:** All design mockups use fictional synthetic figures only.
