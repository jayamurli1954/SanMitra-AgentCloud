# Phase 3F.1 — Decision Register and Execution Sequence

## 1. Founder Decisions Required Before Subsequent Sub-Phases

| ID | Decision Needed | Options | Recommendation |
|---|---|---|---|
| **FD-3F-01** | Browser E2E regression tooling | A) Built-in browser + Node tests (₹0, 0 deps) · B) Install Playwright in CI | **A** for MVP acceptance; defer B unless regressions warrant it |
| **FD-3F-02** | Production Auth & hosting budget | A) Free-tier Supabase dev/pilot test · B) Paid region-locked hosting/SMTP | **Founder approval required** before creating any external account or incurring cost |
| **FD-3F-03** | Representative financial validation dataset (`FI-P03` / `C-06`) | Founder-supplied anonymized/synthetic edge-case pack | Required before **Commercial Launch** (not required for synthetic MVP acceptance) |
| **FD-3F-04** | Periodic revalidation interval (`FE-P01`) | A) `60s` while report visible & tab active · B) `30s` | **A (`60s`)** — balances revocation latency vs DB load |
| **FD-3F-05** | Retention & deletion window | e.g., 90d/1yr/7yr post-archive policy | Required before **Controlled Pilot** |

## 2. Recommended Execution Sequence

1. **Phase 3F.1 (Current — Complete on submission):** Consolidated acceptance register, plans, decision register, and Post-MVP Regulatory Intelligence docs.
2. **Phase 3F.2 (3–5 days, ₹0):** `DI-P01`, `DI-P02`, `FI-P01`, `FI-P02`, `PI-R01`, `PI-R02`, `WR-D01`, `WR-D02`, `FE-P01`, `FE-P02`, `RI-MVP-01`.
3. **Phase 3F.3 (2–3 days, ₹0):** Full `FE-P03` browser matrix (negative uploads, async races, revocation, exports, `360/768/1024/1440px`, a11y, prod auth lockout) closing `DI-P03`, `FE-R07`, `FE-R08`.
4. **Phase 3F.4 (2–4 days, gated on FD-3F-02/05):** Live Supabase Auth, SMTP, secrets, residency, backup/restore, monitoring, deployment/rollback, `WD-08`, `IS-03`–`IS-05`, `SR-07`.
5. **Phase 3F.5 (1–2 days):** Consolidated MVP Acceptance Report, commercial limitations, controlled pilot readiness & Founder Go/No-Go decision.

*Target milestones preserved:* Official MVP target **10 January 2027**, Controlled Pilot **20 January 2027**, Proposed Commercial Launch **1 February 2027**.

> **Stop Gate:** Phase 3F.2 has **not** commenced. Awaiting independent review and explicit Founder authorization.
