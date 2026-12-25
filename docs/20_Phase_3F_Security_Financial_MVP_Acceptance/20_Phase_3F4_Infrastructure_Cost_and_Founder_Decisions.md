# Phase 3F.4.1 — Infrastructure Cost Estimate & Founder Decision Register

- **Status:** `proposed` / `open` (planning only — **no purchases or subscriptions authorized**)
- **Pricing Verification Date:** 14 December 2026
- **Assumed FX Reference:** `1 USD ≈ ₹85–₹88` (indicative planning band only; verify billing FX at checkout)
- **Additional Expenditure to Date:** `₹0 / $0`

---

## 1. Monthly Operating Cost Scenarios (Indicative Estimates)

> **Taxes & Contingency:** US SaaS subscriptions (Supabase, Render, Resend) typically bill in USD (+ applicable forex card markup ~1–3.5% and **18% GST** reverse charge / OIDAR where applicable for Indian businesses). Hostinger India explicitly adds **18% GST** at checkout. All totals below show **pre-tax base** plus a separate **18% GST + ~15% contingency** line.

### Scenario A — Internal Staging (Synthetic Data Only)
| Line Item | Provider / Tier | Est. Monthly Cost | Notes |
|---|---|---|---|
| Frontend | Existing static host / Render static | `$0` | Commercial-compliant static host (no Vercel Hobby for commercial use) |
| FastAPI Backend | Render Free (`$0`, sleeps 15m) or Starter (`$7`) | `$0 – $7` | Starter avoids cold-start timeouts during tests |
| Auth + Postgres | Supabase Free (`ap-south-1`, separate org) | `$0` | Auto-pauses after 7d inactivity; **no backups** |
| Email (SMTP) | Resend Free (`100/day`, `3,000/mo`) | `$0` | Sufficient for synthetic testing |
| Backups & Monitoring | Manual local dumps + free uptime ping | `$0` | Synthetic data only |
| **Subtotal (pre-tax)** | | **`$0 – $7` (~₹0 – ₹620)** | |

### Scenario B — Controlled Customer Pilot (Up to 5 Businesses)
| Line Item | Provider / Tier | Est. Monthly Cost | Notes |
|---|---|---|---|
| Frontend | Existing static host / Render static | `$0` | HTTPS SPA |
| FastAPI Backend | Render Standard (`2 GB` RAM, 1 CPU) | `$25` | Alt: Hostinger India KVM 2 (`₹779` promo / `₹1,199` renewal + GST) |
| Auth + Postgres | Supabase Pro (`ap-south-1`, 8 GB DB, 7d daily backups, no pause) | `$25` | Includes `$10` compute credit (covers 1 `Micro` instance) |
| Email (SMTP) | Resend Free (`100/day`) | `$0` | Watch daily cap during onboarding bursts |
| Backups (off-host) | Encrypted weekly archive (small `<1 GB`) | `$0 – $2` | S3/R2-class minimal storage |
| Monitoring | Basic uptime + error alerts (free tier) | `$0` | Redacted JSON logs only |
| **Subtotal (pre-tax)** | | **`$50 – $52` (~₹4,300 – ₹4,600)** | **`~$33–$36` (~₹2,900–₹3,200) if using Hostinger KVM 2** |
| Est. GST (18%) + FX + 15% buffer | | `~$17` (~₹1,500) | |
| **Total Planning Ceiling** | | **`~$67 – $70/mo` (~₹5,800 – ₹6,200/mo)** | ~₹1,200/business/mo at 5 pilot businesses |

### Scenario C — 25 Paying Businesses
| Line Item | Provider / Tier | Est. Monthly Cost | Notes |
|---|---|---|---|
| Frontend | Static CDN / host | `$0 – $20` | `$20` only if Vercel Pro seat used |
| FastAPI Backend | Render Standard (`2 GB`) or 2× instances / KVM 4 | `$25 – $50` | Supports higher concurrent uploads |
| Auth + Postgres | Supabase Pro + compute bump (Small `2 GB` / PITR eval) | `$40 – $140` | PITR add-on adds ~$100/mo on Supabase; confirm exact quote |
| Email (SMTP) | Resend Pro (`50,000/mo`) | `$20` | Removes 100/day cap |
| Backups & Monitoring | Encrypted off-host + managed alerts | `$5 – $25` | Retention & alert routing |
| **Subtotal (pre-tax)** | | **`$90 – $255` (~₹7,800 – ₹22,400)** | Depends on PITR vs daily+off-host choice |
| Est. GST (18%) + FX + 15% buffer | | `~$30 – $85` | |
| **Total Planning Ceiling** | | **`~$120 – $340/mo` (~₹10,500 – ₹30,000/mo)** | |

### Scenario D — 100 Paying Businesses
| Line Item | Provider / Tier | Est. Monthly Cost | Notes |
|---|---|---|---|
| Frontend | Static CDN / Pro | `$0 – $40` | 1–2 seats if Vercel Pro |
| FastAPI Backend | 2× Render Standard (`$50`) or Pro (`$85–$170`) | `$50 – $170` | Size for `workers × MAX_CONCURRENT_PARSES` |
| Auth + Postgres | Supabase Pro + Medium compute + PITR | `$175 – $250` | Evaluate Team tier (`$599/mo`) only if SOC2/14d backups required |
| Email (SMTP) | Resend Pro | `$20` | 50k/mo covers 100 businesses comfortably |
| Backups & Monitoring | Off-host encrypted + centralized alerts/APM | `$25 – $50` | Zero financial payloads in logs |
| **Subtotal (pre-tax)** | | **`$270 – $530` (~₹23,800 – ₹46,600)** | |
| Est. GST (18%) + FX + 15% buffer | | `~$90 – $175` | |
| **Total Planning Ceiling** | | **`~$360 – $705/mo` (~₹31,700 – ₹62,000/mo)** | ~₹320–₹620/business/mo at 100 businesses |

---

## 2. Official Pricing Source URLs (Verified 14 December 2026)

- Supabase Pricing & Regions: https://supabase.com/pricing · https://supabase.com/docs/guides/platform/regions · https://supabase.com/docs/guides/platform/backups
- Render Pricing: https://render.com/pricing
- Vercel Pricing & Commercial Use Limits: https://vercel.com/pricing · https://vercel.com/docs/plans/hobby
- Hostinger India KVM VPS: https://www.hostinger.in/vps-hosting
- Resend Pricing: https://resend.com/pricing
- Brevo Pricing: https://www.brevo.com/pricing/

> **Free-tier trap warnings:** Supabase Free **auto-pauses after 7 days** and has **no automated backups**; Render Free web services **sleep after 15 minutes** and Render Free Postgres **deletes after 30 days**; Vercel Hobby **prohibits commercial SaaS use**; Brevo Free adds `"Sent with Brevo"` footer. Never run external customer pilots on these free tiers.

---

## 3. Founder Decision Register (`open` — Required Before Provisioning)

| Decision ID | Topic | Options | Recommended Option |
|---|---|---|---|
| **OPS-D01** | **Hosting Provider (FastAPI)** | A) Render Standard (`$25/mo` managed) · B) Hostinger India KVM 2 (self-managed, lower cash cost) · C) Reuse existing SanMitra VPS (audit capacity first) | Verify existing SanMitra VPS first; otherwise **Render Standard** for low ops overhead during pilot |
| **OPS-D02** | **Database & Auth Region** | A) Supabase `ap-south-1` (Mumbai) · B) Other region | **A — `ap-south-1` (Mumbai)** for Indian SME latency & residency |
| **OPS-D03** | **Auth Provider Tier** | A) Supabase Free (staging only) → Supabase Pro (`$25/mo`, pilot/prod) | **A** (strictly separate orgs) |
| **OPS-D04** | **SMTP Provider** | A) Resend Free → Pro · B) Brevo Free → Starter | **A — Resend** (no footer branding, clean API/SMTP) |
| **OPS-D05** | **Monthly Expenditure Ceiling** | A) `$0` until staging approved · B) `₹6,500/mo` (~`$70`) ceiling for pilot | **B — `₹6,500/mo` hard ceiling** once Founder authorizes pilot |
| **OPS-D06** | **Retention Policy** | A) Lean MVP (30d post-delete purge, 90d rejected, 12m audit) · B) Extended 12–24m · C) Configurable | **A — Lean MVP** (review with legal counsel) |
| **OPS-D07** | **Backup & RPO/RTO** | A) Daily + weekly off-host (`RPO ≤24h`, `RTO ≤4h`) for pilot; evaluate PITR at 25+ customers | **A** |
| **OPS-D08** | **Browser Automation Dep** | A) Keep zero Playwright dependency · B) Add Playwright in devDependencies for CI E2E | **A** for now (defer Playwright until post-MVP regression growth warrants it) |


---

## `OP-R09` Upfront Outlay, Renewal Pricing & Scaling Triggers Addendum (14 December 2026)

### Side-by-Side Pilot Comparison (Up to 5 Businesses — Corrected)

| Item | Option A: Existing SanMitra Infra Reuse | Option B: Render Standard + Supabase Pro | Option C: Hostinger India KVM 2 + Supabase Pro |
|---|---|---|---|
| **Backend Monthly Recurring (Promo / Standard)** | `₹0` incremental (verify spare RAM/CPU & India region first!) | **`$25/mo`** (no long-term promo jump) | `₹779/mo` (24-mo promo) → **`₹1,199/mo` standard renewal** |
| **Backend Upfront Cash Outlay** | `₹0` (existing contract) | **`$25` (1 month)** | **`₹18,696` + 18% GST = `₹22,061`** upfront (24-mo promo term required!) |
| **Supabase Pro (Auth + PG `ap-south-1`)** | `$25/mo` (if reusing backend only) | `$25/mo` | `$25/mo` (`~₹2,125–₹2,200/mo` @ ₹85–₹88/USD) |
| **SMTP (Resend Free)** | `$0` (100/day cap) | `$0` (100/day cap) | `$0` (100/day cap) |
| **Independent Off-Host Backup + Monitoring** | `$0–$2/mo` (small `<1 GB` encrypted archive) | `$0–$2/mo` | `$0–$2/mo` |
| **Est. Monthly Taxes (18% GST) + FX (~3%) + Buffer (15%)** | Verify existing plan billing | `~$17/mo` | `~$11/mo` on Supabase + 18% GST already in Hostinger invoice |
| **True Monthly Equivalent (incl. GST/FX/buffer)** | TBD after hPanel audit | **`~$67–$70/mo` (~₹5,800–₹6,200/mo)** | **`~₹4,600–₹5,000/mo`** (amortized promo) / **`~₹5,200–₹5,600/mo`** (renewal) |
| **Server Admin Burden** | Shared w/ existing site | **Low** (managed PaaS) | **High** (self-managed Linux, TLS, patching, firewall, backups) |
| **India Processing Residency** | Verify existing DC region | **No** (Render `singapore`) | **Yes** (Hostinger Mumbai DC) |

### Measurable Scaling Triggers (Not Customer Count Alone)
Scale compute/database tiers **only** when observed metrics cross thresholds:
- **DB size:** `>70%` of included `8 GB` quota (`~5.6 GB`).
- **RAM / OOM risk:** sustained container memory `>75%` or any OOM kill during XLSX uploads.
- **CPU / latency:** p95 API latency `>2.5s` (non-upload) or sustained `>70%` CPU over 15 minutes.
- **Upload contention:** repeated `HTTP 503` parser semaphore rejections during business hours.
- **Email volume:** `>70/day` transactional emails (upgrade Resend Free → Pro `$20/mo`).
- **RPO requirement:** customer SLA requires `<24h` RPO (enable Supabase PITR `~$100/mo`).

> **Provisional Founder Decision Status:** `OPS-D01`–`OPS-D08` remain **proposed** awaiting explicit Founder confirmation after checking the existing Hostinger hPanel subscription. Current authorized expenditure remains **`₹0`**.


---

## Updated Founder Decision Recommendations (`OPS-D01`, `OPS-D02`, `OPS-D03`, `OPS-D05`)

- **`OPS-D01` (Hosting):** **Same-service Render reuse (`Option A`) is blocked** by `512 MB` Starter RAM, `fastapi 0.109.1`/`SQLAlchemy 2.0.25` conflicts, and `HS256` auth mismatch (`26`). Recommended sequence: **(1) Separate AgentCloud service in existing Render account (`Option B`, `$25/mo` Standard `2 GB`)**, **(2) Existing Hostinger KVM if Founder hPanel confirms spare India-region VPS (`Option D`)**, **(3) Separate Render/Supabase account only if needed (`Option C`)**.
- **`OPS-D02` (Region):** Supabase `ap-south-1` (Mumbai) for DB & Auth; explicitly note Render backend runs in `singapore` (processing outside India) vs Hostinger Mumbai.
- **`OPS-D03` (Auth & DB):** **Cannot reuse `sanmitra_unified-Next` symmetric `HS256` JWTs.** Retain Supabase Free (synthetic staging only) → Pro (`$25/mo`, pilot/prod).
- **`OPS-D05` (Expenditure Ceiling):** Current authorized expenditure remains **`₹0`**; proposed pilot ceiling **`₹6,500/mo`** (or lower if existing PG/hosting confirmed reusable). Confirm Vercel plan (Hobby prohibits commercial SaaS!). See `27_Phase_3F4_Unified_Deployment_Options_and_Cost_Comparison.md`.


---

## Verified `$0` Staging / `~$25/mo` Pilot Update (15 December 2026)

| Layer | Staging (Synthetic Data) | Pilot (≤5 Paying Businesses) |
|---|---|---|
| **Frontend (`agentcloud.sanmitratech.in`)** | Caddy on OCI VM or Cloudflare Pages (**`$0`**, commercial allowed — **replaces Vercel Hobby**) | Same (**`$0`**) |
| **Backend (FastAPI + `spawn` parser)** | **OCI `instance-20260729-1637` Mumbai** (`VM.Standard.E2.1.Micro`, `1 GB`, **`$0`**) | Same (**`$0`**); fallback: **AWS Lightsail Mumbai (`$12/mo`, `2 GB`/`2 vCPU`)**, **Fly.io `bom` (`~$7–$9/mo`, `1 GB`)**, or **Railway Hobby (`~$5–$10/mo`, Singapore)** |
| **Database + Auth** | Supabase Free (`ap-south-1`, **`$0`**, synthetic only) | **Supabase Pro** (`ap-south-1`, **`$25/mo`**, 7d daily backups, no auto-pause) |
| **SMTP** | Resend Free (`$0`, 100/day) | Resend Free (`$0`) |
| **Total (pre-tax)** | **`₹0 / $0`** | **`~$25/mo` (~₹2,150–₹2,200/mo)** *(vs ~$50–$70/mo on Render/Vercel)* |
| **Est. Total incl. 18% GST + FX + 15% buffer** | **`₹0 / $0`** | **`~$34/mo` (~₹2,900–₹3,000/mo)** |

- **Confirmed Vercel Hobby status:** Commercial SaaS use is prohibited; do **not** run paying customers on Vercel Hobby.
- **Updated `OPS-D01` recommendation:** Evaluate **existing OCI Mumbai `instance-20260729-1637` (`$0/mo`, `1 GB`, `ap-mumbai-1`)** first for AgentCloud alone; **AWS Lightsail Mumbai (`$12/mo`, `2 GB`)** or **Render Standard (`$25/mo`, `singapore`)** as paid fallbacks.
- **Updated `OPS-D05` note:** Current authorized expenditure remains **`₹0`**. Proposed pilot ceiling can drop from `₹6,500/mo` to **`₹3,500/mo`** if OCI Mumbai meets staging RAM/latency/availability checks.


---

## Confirmed `OPS-D01` & Extended Register (`OPS-D09`–`OPS-D10`) (15 December 2026)

- **`OPS-D01` (Confirmed by Founder):** **OCI Mumbai (`ap-mumbai-1`, `instance-20260729-1637`)** — replaces earlier Render Standard proposal (`$70/mo` Render baseline retained historically only).
- **`OPS-D09` (Proposed):** **Caddy on OCI VM** serving both React static SPA and `/api/v1/*` reverse proxy (same-origin); Cloudflare Pages fallback.
- **`OPS-D10` (Proposed):** Evaluate **OCI Ampere A1 Flex (`ARM64`, up to `2 OCPU / 12 GB` Always Free)** + Docker when load/multi-agent growth requires it (do **not** delete existing Micro VM).
- **Revised Pilot Cost:** `~$25–$27/mo` pre-tax (`~$34–$36/mo` incl. est. GST/FX/buffer); staging target `₹0/mo`. See `32_Phase_3F4_OCI_Cost_Quota_and_Operational_Risk_Assessment.md`.
