# Phase 3F.4.1 — Production Deployment Architecture & Hosting Assessment

- **Status:** `proposed` (planning only — **no external accounts, infrastructure, or subscriptions provisioned**)
- **Baseline:** `main` @ `cb776407dc5de0f6f726fe210751a46aa031235a` (PR #32 merged; DB revision `20261214_0010`, `9` `FORCE RLS` tables, `13` finite monetary checks)
- **Pricing Verification Date:** 14 December 2026
- **Additional Expenditure:** `₹0 / $0`

---

## 1. Component Requirements

| Component | Current Implementation | Operational Requirements |
|---|---|---|
| **React Frontend** | Vite static SPA (`dist/` ~300 kB JS, zero runtime deps, `DEV_TOKEN_AUTH_ENABLED=false` in prod build) | HTTPS CDN/static host, SPA fallback to `index.html`, strict CSP/security headers, `VITE_ENABLE_DEV_TOKEN_AUTH` unset/false |
| **FastAPI Backend** | Python 3.11 + Uvicorn, isolated `spawn` XLSX parser (`BoundedSemaphore(2)` per worker, `5 MiB` body cap) | Always-on Linux container/process, private TLS DB connection, graceful shutdown, `AGENTCLOUD_ENV=production`, `AUTH_PROVIDER=supabase` |
| **PostgreSQL Database** | PostgreSQL 16, `9` `FORCE RLS` tables, `13` finite monetary checks, 5 least-privilege roles | Managed PostgreSQL 16+ in **`ap-south-1` (Mumbai)** preferred for Indian SME latency & residency; automated daily backups + PITR |
| **Authentication** | Server-side JWT verification (RS256/ES256 JWKS) + `auth_sessions` revocation tombstones | Live Supabase Auth (email verification, password recovery, JWKS rotation, `ap-south-1` project) |
| **Transactional Email** | Not yet provisioned | Custom-domain SMTP (`SPF`/`DKIM`/`DMARC`) for verification, recovery, and security alerts |
| **Backup Storage** | Local drill verified `FORCE RLS` blocks plain `pg_dump` as migrator | Managed physical/WAL backups + encrypted off-host dumps (separate bucket/region policy per Founder decision) |
| **Monitoring** | Safe JSON structured logs (route template + error class only) | Uptime check on `/api/health`, error-rate & 4xx/5xx alerting, log redaction, zero financial payloads in telemetry |

---

## 2. Provider Evaluation (Verified 14 December 2026)

| Option | Capabilities & Limits | Key Risks / Trade-offs | Commercial Fit |
|---|---|---|---|
| **Supabase Free (`$0/mo`)** | 500 MB DB, 50k MAU, 1 GB storage, 5 GB egress, **2 active free projects**, `ap-south-1` Mumbai available | **Auto-pauses after 7 days of low activity**; **no automated backups**. | Internal staging only (never pilot/production) |
| **Supabase Pro (`$25/mo` + usage)** | 8 GB DB/project, 100k MAU, 250 GB egress, `$10/mo` compute credit (covers 1 `Micro` 1 GB RAM instance), **no auto-pause**, **daily backups (7d)**, `ap-south-1` Mumbai | PITR is an extra add-on; org-level billing (cannot mix free & paid in 1 org). | **Recommended** for pilot & commercial Postgres + Auth |
| **Render Web Service (`$7/mo` Starter / `$25/mo` Standard)** | Starter: 512 MB RAM (<1 CPU); Standard: 2 GB RAM (1 CPU); always-on, free private network to Render Postgres in same region | Starter 512 MB RAM may be tight with `multiprocessing` `spawn` XLSX parser (`BoundedSemaphore(2)`); Render Free sleeps after 15 min & Free PG deletes after 30 days. | Good managed FastAPI option (**Standard 2 GB** recommended for prod parser headroom) |
| **Vercel Hobby (`$0`) vs Pro (`$20/seat/mo`)** | Fast global CDN, static SPA hosting | **Hobby strictly prohibits commercial use** (personal only; deployments may be paused). Pro is `$20/seat/mo` with metered overages. | Use Pro only if multi-engineer Vercel DX justifies cost; otherwise static hosting on existing infrastructure / Render static / Hostinger |
| **Hostinger KVM VPS — India (Mumbai)** | KVM 1: 1 vCPU / 4 GB RAM / 50 GB NVMe (`₹599/mo` 24-mo promo, `₹999/mo` renewal); KVM 2: 2 vCPU / 8 GB RAM / 100 GB NVMe (`₹779/mo` promo, `₹1,199/mo` renewal) + **18% GST** | Unmanaged Linux server — Founder/ops owns OS patching, TLS renewal, firewalling, PostgreSQL hardening, monitoring, and off-host encrypted backups. | Strong low-cost option for **FastAPI backend** (especially KVM 2 `8 GB` for parser workers) if SanMitra already operates a VPS; **not** recommended over managed Supabase for Auth/DB unless ops capacity exists |
| **Resend (`$0` Free / `$20/mo` Pro)** | Free: 3,000/mo, **100/day**, 3 domains, no branding; Pro: 50,000/mo, no daily cap | 100/day cap can throttle burst signups. | **Recommended** clean transactional SMTP for pilot |
| **Brevo (`$0` Free / `$9/mo` Starter)** | Free: **300/day** (~9,000/mo), Brevo branding footer; Starter: `$9/mo` for 5,000/mo | Free plan carries `"Sent with Brevo"` footer. | Viable backup/alternative |

> **Existing Infrastructure Reuse Note (`open`):** Confirm whether SanMitra Tech Solutions already holds active Hostinger VPS/static hosting or domain DNS (`SPF`/`DKIM`/`DMARC`) accounts and verify exact remaining capacity, region, and SLA before assuming reuse covers AgentCloud requirements.

---

## 3. Recommended Phased Deployment Architecture

| Environment | Frontend | FastAPI Backend | Auth & Database | Email | Monitoring & Backups |
|---|---|---|---|---|---|
| **Internal Staging** | Existing static host or Render static (HTTPS) | Render Starter (`512 MB`, `MAX_CONCURRENT_PARSES=1` if constrained) or existing KVM | Separate Supabase Free org (`ap-south-1`, synthetic data only) | Resend Free (`100/day`) | `/api/health` uptime ping; manual dumps before migrations |
| **Controlled Customer Pilot (≤5 businesses)** | Static HTTPS host (commercial-compliant; **not** Vercel Hobby) | Render Standard (`2 GB` RAM, `1` worker) **or** dedicated Hostinger India KVM 2 (`8 GB` RAM) behind TLS reverse proxy | **Supabase Pro (`ap-south-1` Mumbai)** — Auth + Postgres 16 (no pausing, 7d daily backups) | Resend Free (`100/day`, verified SanMitra domain) | Managed uptime + error alerting + weekly restore test |
| **Initial Commercial (25–100 businesses)** | Same CDN/static host | 2× always-on FastAPI containers (or KVM 4) with reverse-proxy rate limiting & upload timeouts | **Supabase Pro** (scaled compute + PITR add-on evaluated at 25+ paying customers) | Resend Pro (`$20/mo`) | Centralized safe-redacted logs, alerting, automated encrypted off-host backup verification |

```mermaid
flowchart LR
  User["Customer Browser (HTTPS)"] --> FE["Static React SPA (CDN / Commercial Host)"]
  User --> API["FastAPI Backend (TLS, 5 MiB limit, Spawn Parser)"]
  API --> SupaAuth["Supabase Auth (ap-south-1, JWKS / Email Verify)"]
  API --> DB["PostgreSQL 16 (ap-south-1, 9 FORCE RLS, 13 Finite Checks)"]
  SupaAuth --> SMTP["Transactional SMTP (Resend, SPF/DKIM/DMARC)"]
  DB --> Bkp["Automated Daily Backups (+ PITR Evaluate)"]
  API --> Mon["Health / Error Alerts (Redacted JSON Logs Only)"]
```

---

## 4. Environment Boundary Enforcement

- Production build **must** leave `VITE_ENABLE_DEV_TOKEN_AUTH` unset (`false`), enforced in `frontend/src/App.tsx`.
- Backend production config **must** set `AGENTCLOUD_ENV=production` and `AUTH_PROVIDER=supabase`; startup rejects `local_test` in production.
- No staging/dev database credentials may be shared with production.


---

## `OP-R04` & `OP-R06` Corrections Addendum (14 December 2026)

- **`OP-R04` — Processing vs Storage Residency:** Official Render documentation confirms **Render has NO India region** (supported regions: `singapore`, `frankfurt`, `oregon`, `ohio`, `virginia`). Deploying FastAPI on Render `singapore` with Supabase in `ap-south-1` (Mumbai) means **financial data is processed in Singapore even when stored in Mumbai**. If strict India processing residency is required, FastAPI must be hosted on an India-region server (e.g., Hostinger India KVM Mumbai or an India-region cloud container).
- **`OP-R06` — `MAX_CONCURRENT_PARSES` Hardcoded:** `MAX_CONCURRENT_PARSES = 2` is hardcoded in `backend/app/ingestion/isolated_parser.py:20` (not env-configurable). Do **not** assume it can be lowered to `1` via env var on Render Starter `512 MB`. See `24_Phase_3F4_Parser_Resource_and_Hosting_Capacity_Report.md` for measured `~304 MB` Python RSS floor (`2 GB+` pilot floor recommended).


---

## Unified SanMitra Ecosystem Reuse Addendum (15 December 2026)

Read-only audit of `D:\sanmitra_unified-Next` (`render.yaml`, `requirements.txt`, `STAGING_SETUP_COMPLETE.md`) confirmed:
- Existing Render service `sanmitra-unified-next-staging-sg` is **`plan: starter` (`512 MB`), `region: singapore`**, pinned to **`fastapi==0.109.1`**, **`SQLAlchemy==2.0.25`**, and symmetric **`HS256`** JWTs — **incompatible** with AgentCloud's `fastapi==0.165.2`, `SQLAlchemy==2.1.10`, asymmetric JWKS auth, and `~304 MB` parser RSS floor.
- **Updated recommendation:** **`Option B` — Separate AgentCloud service inside the existing SanMitra Render account** (reusing account, DNS `agentcloud.sanmitratech.in`, and operational runbooks while protecting MitraBooks, LegalMitra, GruhaMitra, and MandirMitra). See `26`–`28`.


---

## Verified OCI Mumbai & Vercel Hobby Addendum (15 December 2026)

Founder screenshots confirmed two existing infrastructure facts:
1. **OCI Tenancy (`jayamurli1954`, `India West (Mumbai)` / `ap-mumbai-1`):**
   - Existing VM `instance-20260729-1637` (**`Always Free`**, currently `Stopped`), **`VM.Standard.E2.1.Micro`** (`1 OCPU`, **`1 GB` RAM**, `0.48 Gbps`, `x86_64`, non-resizable), OS **`Canonical Ubuntu 22.04`** (`2026.07.17-0`), VCN **`nextrade-vcn`** (confirmed free to reuse).
   - Dedicated to AgentCloud alone: `~304 MB` measured peak vs `1,024 MB` total (**double** Render Starter's `512 MB`), **true India processing residency (`OP-R04`)**, **`$0/mo`**. Do **not** co-host `sanmitra_unified-Next` on this 1 GB VM.
   - Caveats: OCI Always Free idle-reclamation policy (`<20%` CPU+network over 7d; PAYG tenancy reduces abrupt termination risk) and self-managed Linux ops (SSH key-only, `ufw`/OCI Security List, OS patching, Caddy TLS).
2. **Existing Vercel Account is `Hobby` (`$0/mo`):**
   - **Prohibits commercial SaaS use** under Vercel Terms of Service — staging only, never paying customers.
   - Commercial-compliant **`$0/mo`** replacements: **Cloudflare Pages** or **Caddy serving `frontend/dist/` directly on the OCI Mumbai VM** (same-origin, simplest CORS).

**Updated Recommended Architecture (`$0` Staging / `~$25/mo` Pre-Tax Pilot):**
- **Frontend:** Caddy on OCI VM or Cloudflare Pages (`$0/mo`, commercial allowed)
- **Backend:** OCI Mumbai `instance-20260729-1637` (`$0/mo`, `1 GB`, x86_64) — Linux RSS re-verification required in staging
- **Database & Auth:** Supabase `ap-south-1` (Mumbai) — Free (`$0`, synthetic staging only) → **Pro (`$25/mo`, pilot/prod)**
- **SMTP:** Resend Free (`$0/mo`, 100/day)


---

## Confirmed Founder Decision — OCI Mumbai Selected (15 December 2026)

- **`OPS-D01` Confirmed:** **OCI Mumbai (`ap-mumbai-1`, existing `VM.Standard.E2.1.Micro`)** is selected as the primary hosting platform for SanMitra AgentCloud, **superseding** the earlier Render Standard proposal (retained above as historical decision context).
- **Preferred Stack:** Python 3.11 `venv` + `systemd` + single FastAPI worker (`127.0.0.1:8000`) + **Caddy** (same-origin HTTPS + React static SPA). Docker deferred to future Ampere A1 multi-agent expansion.
- See **`29`–`32`** for complete decision record, secure runbook, staging capacity plan, and risk assessment.
