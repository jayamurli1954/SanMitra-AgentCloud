# Phase 3F.4.1 — OCI Mumbai Deployment Architecture & Decision Record

- **Status:** `approved` (platform selection **only**: OCI Mumbai is confirmed as the primary hosting platform; remaining operational choices `OPS-D02`–`OPS-D10` are `proposed` pending confirmation)
- **Supersedes:** Earlier recommendation to deploy a separate paid Render Standard (`$25/mo`, `singapore`) service (**preserved historically** in `16`, `26`, `27`)
- **Date:** 15 December 2026
- **Additional Expenditure:** `₹0 / $0` (**no instance started, no OCI/DNS/Supabase changes made**)

---

## 1. Confirmed OCI Infrastructure Specification (Subject to Console Verification)

| Parameter | Verified / Reported Value | Notes / Caveats |
|---|---|---|
| **Tenancy** | `jayamurli1954` (root compartment) | Free Tier vs **PAYG** status **still requires Founder confirmation** |
| **Region** | `India West (Mumbai)` (`ap-mumbai-1`) | True India backend compute region |
| **Instance** | `instance-20260729-1637` (**`Stopped`**) | Exclusive AgentCloud availability **still requires Founder confirmation** |
| **Shape** | `VM.Standard.E2.1.Micro` (non-resizable, `x86_64`) | **1/8 OCPU baseline (burstable, 1 AMD vCPU thread — NOT a continuously dedicated full OCPU!)**, `1 GB` RAM, `0.48 Gbps` network |
| **Operating System** | `Canonical Ubuntu 22.04` (`2026.07.17-0`) | Standard Linux target; native `x86_64` Python wheels |
| **VCN** | `nextrade-vcn` | Reported free to reuse for testing; verify security lists & route tables before start |
| **Eligibility** | `Always Free` badge visible in OCI console | Up to `2× E2.1.Micro`, `200 GB` block pool (`47 GB` min boot volume), `10 TB/mo` egress |

---

## 2. Target Architecture (Native Python `venv` + `systemd` + `Caddy`)

> **Deployment method choice:** On the `1 GB` Micro VM, use **Python 3.11 `venv` + `systemd` + `Caddy`** (lowest memory overhead, zero Docker daemon overhead). Reserve **Docker** for future multi-agent expansion on an **Ampere A1 Flex** VM (not mandated without measurements & approval).

```mermaid
flowchart LR
  User["Customer Browser (HTTPS / 443)"] --> Caddy["Caddy (Auto-TLS, Security Headers, Same-Origin)"]
  Caddy --> SPA["React Static SPA (frontend/dist/)"]
  Caddy -->|"/api/v1/*"| API["FastAPI (127.0.0.1:8000, 1 worker, venv + systemd)"]
  API --> Parser["Isolated Spawn XLSX Parser (MAX_CONCURRENT_PARSES=2)"]
  API --> Supa["Supabase Mumbai ap-south-1 (Auth JWKS + PG 16, 9 FORCE RLS)"]
  Supa --> SMTP["Resend Free SMTP (SPF/DKIM/DMARC)"]
```

### Key Architectural Properties
- **Frontend:** Built Vite static bundle (`frontend/dist/`, `DEV_TOKEN_AUTH_ENABLED=false`) served directly by **Caddy** on `agentcloud.sanmitratech.in`. **Same-origin** frontend and `/api/v1/*` API eliminates cross-origin credential friction and avoids **Vercel Hobby** (which prohibits commercial SaaS). Cloudflare Pages (`$0`, commercial allowed) remains a documented alternative.
- **Backend:** Bound strictly to loopback **`127.0.0.1:8000`**, single Uvicorn worker, dedicated unprivileged Linux service user (`agentcloud`), managed via `systemd`, keeping exact existing `/api/v1/*` contracts.
- **Database & Auth:** Supabase `ap-south-1` (Mumbai) — Free for synthetic staging only; **Pro (`$25/mo`) proposed** before paying customer pilot. Existing 5-role `FORCE RLS` DB boundary, migrations `0001`–`0010`, `13` finite monetary checks, and asymmetric JWKS auth preserved intact.
- **Existing SanMitra Apps:** MitraBooks ERP, LegalMitra, GruhaMitra, MandirMitra, InvestMitra remain **completely untouched** on their existing infrastructure.

---

## 3. Future Expansion Option — OCI Ampere A1 Flex (`ARM64`)

- **Coexistence (`official docs`):** Always Free `E2.1.Micro` (up to 2) and **`VM.Standard.A1.Flex`** (currently up to **2 OCPUs / 12 GB RAM** pool, adjusted from 4/24 in mid-2026) **can coexist** within the same home region & `200 GB` block volume pool (`47 GB` min boot volume per VM).
- **Status:** **Future expansion option ONLY** — not confirmed available (`Out of capacity` is common in `ap-mumbai-1`). **Do NOT delete/replace the existing Micro VM.**
- **ARM64 Compatibility Check Required Before Migration:** Verify `psycopg[binary]==3.3.10`, `cryptography`, `PyJWT[crypto]`, `openpyxl`, `defusedxml`, Python `3.11`, and `spawn` parser subprocess on `aarch64` Linux.

---

## 4. Revised Founder Decision Register (`OPS-D01`–`OPS-D10`)

| ID | Topic | Direction | Status |
|---|---|---|---|
| **OPS-D01** | Primary Hosting | **OCI Mumbai (`ap-mumbai-1`)** — existing `E2.1.Micro` | **Confirmed (Founder)** |
| **OPS-D02** | Residency | Mumbai backend & DB preferred (`OP-R04` remains open for SMTP/CDN/telemetry/backups/support!) | Proposed |
| **OPS-D03** | DB & Auth | Supabase Free (synthetic staging) → Pro (`$25/mo` pilot) | Proposed |
| **OPS-D04** | SMTP | Resend Free (`100/day`), subject to privacy/delivery check | Proposed |
| **OPS-D05** | Expenditure Ceiling | `₹0` staging target; `~$25/mo` pre-tax pilot (`~₹3,000–₹3,500/mo` w/ GST/FX/buffer) | Proposed |
| **OPS-D06** | Retention | Lean MVP policy (30d post-delete, 90d rejected, 12m audit) | Proposed |
| **OPS-D07** | Recovery Objectives | Pilot `RPO ≤ 24h`, `RTO ≤ 4h` | Proposed |
| **OPS-D08** | Browser Automation | Existing tools initially | Proposed |
| **OPS-D09** | Frontend Serving | **Caddy** on OCI VM (same-origin); Cloudflare Pages fallback | Proposed |
| **OPS-D10** | Future Scaling | Evaluate OCI Ampere A1 Flex (`ARM64` + Docker) when capacity/load requires | Proposed |


---

## 5. Closed Founder Confirmations — Phase 3F.4.2A (15 December 2026)

Both previously pending account items are now **closed**:
- **Subscription Type:** **Always Free Tier (NOT PAYG)** — confirmed by Founder.
- **Exclusive Dedication:** `instance-20260729-1637` is **not required for NexTrade** and is **dedicated exclusively to SanMitra AgentCloud** — confirmed by Founder (`AD-1`, `FD-1`, `ap-mumbai-1`).
- **Remaining caveat:** Do **not** assume every other resource inside `nextrade-vcn` is unused without inspecting `nextrade-vcn` security lists, route tables, and subnets first.
