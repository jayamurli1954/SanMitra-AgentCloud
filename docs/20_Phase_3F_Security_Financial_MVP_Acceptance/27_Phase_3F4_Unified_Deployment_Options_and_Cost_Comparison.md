# Phase 3F.4.1 — Unified Deployment Options & Cost Comparison

- **Status:** `proposed` (planning only — **no purchases, DNS changes, or service modifications**)
- **Date:** 15 December 2026
- **Additional Expenditure:** `₹0 / $0`

---

## 1. Side-by-Side Comparison of Deployment Options

| Criterion | Option A: Same Existing Render Service (`sanmitra-unified-next-staging-sg`) | Option B: Separate AgentCloud Service in Existing Render Account (**Recommended**) | Option C: Independent Infrastructure (Render Standard + Supabase Pro) | Option D: Hostinger India KVM 2 + Supabase Pro |
|---|---|---|---|---|
| **Technical Compatibility** | **Blocked / Incompatible** (`fastapi 0.109.1` vs `0.165.2`, `SQLAlchemy 2.0.25` vs `2.1.10`, `HS256` vs asymmetric JWKS) | **Compatible** (isolated Python `3.11.9` runtime) | **Compatible** | **Compatible** (self-managed Linux) |
| **Memory & Failure Isolation** | **Poor / High Risk** (`512 MB` Starter shared w/ `weasyprint`, RAG sync, 4 products + `~304 MB` AgentCloud floor) | **High** (dedicated `2 GB` Standard recommended; zero impact on existing products) | **High** | **High** (`8 GB` RAM) |
| **Database & Tenant Boundary** | High risk of credential/migration coupling | Dedicated AgentCloud DB + 5-role `FORCE RLS` (reusing existing PG only if compatibility verified!) | Dedicated Supabase Pro (`ap-south-1`, 7d daily backups) | Dedicated Supabase Pro (`ap-south-1`) |
| **Processing Residency (`OP-R04`)** | Singapore (`region: singapore`) | Singapore (unless Render account offers another option; Render has no India region) | Singapore (backend) / Mumbai (DB) | **Mumbai, India** (both backend & DB) |
| **Incremental Backend Cost** | `$0` (if feasible — **not recommended**; upgrading unified service to Standard `2 GB` still costs `+$18/mo`!) | **`$25/mo`** (Render Standard `2 GB`, no long-term promo lock-in) | **`$25/mo`** (Render Standard `2 GB`) | `₹779/mo` (24-mo promo) → **`₹1,199/mo`** renewal |
| **Initial Cash Outlay** | `$0` | **`$25` (1 mo)** (+ Supabase Pro `$25` if new DB needed) | **`$50` (1 mo)** | **`₹22,061`** (24-mo Hostinger upfront incl. 18% GST) + `$25` Supabase |
| **Auth Cost** | Incompatible `HS256` (no reuse without weakening AgentCloud) | `$0` (Free staging) / **`$25/mo`** (Supabase Pro pilot) | `$25/mo` (Supabase Pro) | `$25/mo` (Supabase Pro) |
| **Frontend Cost (`agentcloud.sanmitratech.in`)** | `$0` if existing commercial-compliant host reused (note: **Vercel Hobby prohibits commercial SaaS!**) | Same (`$0` or `$20/seat` if Vercel Pro) | `$0–$20/mo` | `$0–$20/mo` |
| **SMTP / Backup / Monitoring** | Shared if verified | Reuse Resend Free (`$0`) + existing domain DNS & monitoring | Resend Free (`$0`) + `$0–$2/mo` off-host backup | Resend Free (`$0`) + `$0–$2/mo` off-host backup |
| **Total Monthly Est. (Pilot ≤5 businesses, incl. GST/FX/buffer)** | N/A (not safe as-is) | **`~$35–$70/mo` (`~₹3,000–₹6,200/mo`)** depending on PG reuse | **`~$67–$70/mo` (`~₹5,800–₹6,200/mo`)** | **`~₹4,600–₹5,600/mo`** (amortized promo→renewal) |
| **Maintenance Burden** | Very High (coupled upgrades/rollbacks) | **Low** (independent PaaS deploy) | **Low** | **High** (self-managed Linux, TLS, patches) |

---

## 2. Scaling Triggers (All Options)
- RAM sustained `>75%` or any OOM kill during XLSX uploads
- DB size `>70%` of allocated disk (`~5.6 GB` on `8 GB` plan)
- p95 non-upload API latency `>2.5s` or sustained CPU `>70%` over 15 min
- Repeated `HTTP 503` parser semaphore rejections during business hours
- Daily SMTP volume `>70/day` (move Resend Free → Pro `$20/mo`)
- Customer SLA requires `<24h` RPO (add Supabase PITR `~$100/mo`)

## 3. Proposed Domain & Route Structure (No DNS Changes Authorized)
- Frontend domain: **`agentcloud.sanmitratech.in`** (independent AgentCloud React SPA, approved Concept A logo, separate tagline).
- Backend API: **`https://api-agentcloud.sanmitratech.in`** (or existing Render service URL) keeping AgentCloud's exact tested `/api/v1/*` routes intact with zero unnecessary route rewrites.


---

## Updated Cost Comparison — OCI Mumbai & Non-Render Alternatives (Verified 15 December 2026)

| Option | Backend Specs & Region | Monthly Backend Cost | Frontend (`agentcloud.sanmitratech.in`) | India Processing Residency? | Notes / Caveats |
|---|---|---:|---|---|---|
| **OCI `instance-20260729-1637` (Existing, `Always Free`)** | `1 OCPU`, **`1 GB` RAM**, `x86_64`, `Ubuntu 22.04`, **`ap-mumbai-1`** | **`$0/mo`** | Caddy on VM or Cloudflare Pages (`$0`) | **Yes (Mumbai)** | Idle reclamation risk (`<20%` 7d); self-managed Linux; AgentCloud **alone** (not shared w/ `unified-Next`). |
| **Railway Hobby** | Usage-based (`$10/GB RAM`, `$20/vCPU`), `Singapore` | `~$5–$10/mo` | Cloudflare Pages (`$0`) | No (Singapore) | No `512 MB → 2 GB` cliff; `$5/mo` min credit. |
| **Fly.io** | `1 GB` shared CPU, **`bom` Mumbai** | `~$7–$9/mo` | Cloudflare Pages (`$0`) | **Yes (Mumbai)** | Per-second billing; India egress `$0.12/GB`. |
| **AWS Lightsail** | `2 GB` RAM / `2 vCPU` / `60 GB` SSD, **`ap-south-1` Mumbai** | **`$12/mo`** | Cloudflare Pages (`$0`) | **Yes (Mumbai)** | Fixed bill, INR + GST invoicing, 1.5 TB transfer. |
| **DigitalOcean Droplet** | `2 GiB` RAM / `1 vCPU` / `50 GB` SSD, **Mumbai** | `$12/mo` | Cloudflare Pages (`$0`) | **Yes (Mumbai)** | Fixed bill, USD billing. |
| **Render Standard** | `2 GB` RAM / `1 CPU`, `singapore` | `$25/mo` | Cloudflare Pages (`$0`) | No (Singapore) | Managed PaaS fallback; easiest ops. |

> **Vercel Hobby warning:** Existing Vercel account is confirmed **`Hobby`** — personal/non-commercial use only. Switch paying frontends to **Cloudflare Pages (`$0`)** or **same-VM Caddy (`$0`)** rather than paying `$20/seat/mo` for Vercel Pro.

- **Superseded Notice (15 December 2026):** Render Standard (`$25/mo`) is retained above as historical baseline. Active selected platform is **OCI Mumbai (`29`–`32`)**: `$0/mo` staging, `~$25–$27/mo` pre-tax (`~$34–$36/mo` w/ GST/FX/buffer) pilot.
