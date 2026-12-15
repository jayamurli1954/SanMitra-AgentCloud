# Phase 3F.4.1 — Existing SanMitra Infrastructure Reuse Assessment

- **Status:** `Documentation verified only` (strictly read-only audit of `D:\sanmitra_unified-Next` and `D:\SSDV`; zero modifications, zero secrets accessed or printed)
- **Target Service:** `https://sanmitra-unified-next-staging-sg.onrender.com`
- **Date:** 15 December 2026
- **Additional Expenditure:** `₹0 / $0`

---

## 1. Audited Existing Infrastructure (`D:\sanmitra_unified-Next\render.yaml` & `STAGING_SETUP_COMPLETE.md`)

| Attribute | Verified From Repository | Notes |
|---|---|---|
| **Render Service Name** | `sanmitra-unified-next-staging-sg` | Matches supplied staging URL |
| **Plan / Compute Tier** | **`plan: starter`** (`512 MB` RAM, `<1 CPU`, 1 worker) | `startCommand: uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| **Region** | **`singapore`** | **Not India** — processing occurs outside India (`OP-R04`) |
| **Deploy Branch** | `main` (`autoDeployTrigger: commit`) | Production deploys manually via workflow dispatch |
| **Python Version** | `3.11.9` | Matches AgentCloud local venv (`3.11.9`) |
| **Pre-Deploy Command** | `alembic upgrade head` | Single unified Alembic graph |
| **Health Check Path** | `/health` | AgentCloud uses `/api/health` |
| **Databases Referenced** | `MONGODB_URI` + `POSTGRES_URI` (`PG_POOL_SIZE=8`, `PG_MAX_OVERFLOW=0`) | Exact Postgres provider/version/tier not in repo (Founder must verify) |
| **Authentication** | Symmetric **`JWT_ALGORITHM=HS256`** + `JWT_SECRET`, `OTP_PEPPER`, `GOOGLE_OAUTH_CLIENT_IDS` | `ALLOWED_APP_KEYS=mandirmitra,gruhamitra,mitrabooks,legalmitra,investmitra` |
| **Background / Demo Flags** | `LEGAL_SYNC_WORKER_ENABLED=true`, `RAG_AUTO_SYNC_ENABLED=true`, `DEMO_MITRABOOKS_BOOTSTRAP=true`, `DEMO_LEGAL_BOOTSTRAP=true` | Active inside the same web process |
| **Frontend Hosting** | Vercel (`mitrabooks-erp-staging.vercel.app`, custom domain pattern `staging.mitrabooks.sanmitratech.in`) | DNS nameservers: `ns1.dns-parking.com` / `ns2.dns-parking.com` (**Hostinger DNS**) |
| **SSDV Reference (`D:\SSDV`)** | Desktop Streamlit/Python application (`officemitra.license`, `.github/workflows/desktop.yml`) | Not a web hosting target; no reusable cloud infra |

### Information Unavailable From Repository (Founder Must Confirm)
1. Live Render account CPU/RAM utilization graphs & exact workspace plan (Hobby vs Pro).
2. Exact PostgreSQL provider, plan, version, region, backup schedule, and role permissions behind `POSTGRES_URI`.
3. Whether the existing Vercel account is **Hobby** (personal only — prohibits commercial SaaS!) or **Pro**.
4. Existing transactional SMTP provider and `sanmitratech.in` `SPF`/`DKIM`/`DMARC` status.
5. Existing Hostinger hPanel subscription (`Billing → Subscriptions`) and spare capacity.

---

## 2. Direct Compatibility Comparison — Same-Service (`Option A`) Blocker Analysis

### A. Python Dependency Conflicts (Showstopper)

| Package | `sanmitra_unified-Next` | `SanMitra-AgentCloud` | Compatibility |
|---|---|---|---|
| `fastapi` | **`0.109.1`** (Starlette `0.35.x` pinned!) | **`0.165.2`** | **INCOMPATIBLE** (major breaking gap; `unified-Next` notes upgrade is deferred) |
| `SQLAlchemy` | **`2.0.25`** | **`2.1.10`** | **INCOMPATIBLE** |
| `uvicorn` | `0.41.0` | `0.56.0` | Major version gap |
| `PyJWT` | `2.9.0` | **`2.15.1`** (`[crypto]`) | Major version gap |
| `alembic` | `1.18.3` | `1.20.1` | Version gap + separate migration graphs |
| `httpx` vs `httpx2` | `httpx==0.27.2` (pinned `<0.28`) | `httpx2==2.18.1` | Different HTTP stacks |
| `psycopg[binary]` | `3.3.3` | `3.3.10` | Minor patch gap |
| `openpyxl` | `3.1.2` | `3.1.5` | Minor patch gap |
| `defusedxml` | `0.7.1` | `0.7.1` | Match |

### B. Memory & Failure-Domain Risk (Showstopper)
- AgentCloud alone measured **`~304 MB` RSS peak** (FastAPI idle `77.52 MB` + 2 `spawn` parser children `~2 × 113 MB`, `OP-R07`).
- `sanmitra_unified-Next` loads `weasyprint`, `reportlab`, `pypdf`, `pymongo`, `motor`, `asyncpg`, `pyswisseph`, `tavily-python`, and runs `LEGAL_SYNC_WORKER_ENABLED=true` + `RAG_AUTO_SYNC_ENABLED=true` inside the **same `512 MB` Starter container**.
- Combining both in one `512 MB` Starter service creates **severe OOM-kill risk** that could take down **MitraBooks ERP, LegalMitra, GruhaMitra, and MandirMitra**.

### C. Authentication Model Mismatch (Security Boundary)
- `sanmitra_unified-Next` issues symmetric **`HS256`** JWTs (`JWT_SECRET`).
- `SanMitra-AgentCloud` enforces asymmetric **JWKS (`RS256`/`ES256`)** verification (`AUTH_PROVIDER=supabase`), **explicitly rejects `HS256`**, requires `email_verified`, and enforces `session_id` + `authenticated_at` revocation tombstones (`IS-03`, `DI-P01`).
- **Rule preserved:** Sharing hosting or identity must **never** collapse authorization. A user authenticated to MitraBooks/LegalMitra/GruhaMitra/MandirMitra must **not** automatically receive AgentCloud access.

---

## 3. Clear Recommendation

**Do NOT integrate AgentCloud into the existing `sanmitra-unified-next-staging-sg` Render Starter service (`Option A`) as currently configured.**

**Recommended Path: `Option B` — Separate AgentCloud Service in the Existing Render Account**
- Preserves AgentCloud's clean, independent repository, modern dependency stack (`fastapi==0.165.2`, `SQLAlchemy==2.1.10`, `PyJWT==2.15.1`), asymmetric JWKS auth, 5-role `FORCE RLS` PostgreSQL boundary, and independent deploy/rollback.
- Protects MitraBooks, LegalMitra, GruhaMitra, and MandirMitra from parser memory spikes, dependency downgrades, and shared-process outages.
- Reuses existing SanMitra Render account, `sanmitratech.in` DNS (`agentcloud.sanmitratech.in` — no DNS changes authorized yet), operational runbooks, and (subject to plan/capacity verification) frontend hosting/SMTP.
- Keep **Option C** (independent Hostinger India KVM 2 / Supabase Pro) as the fallback if India processing residency (`OP-R04`) becomes mandatory for paying customers.


---

## Verified OCI & Vercel Account Update (15 December 2026)

1. **Vercel Account Confirmed `Hobby` (`$0/mo`):** Prohibits commercial SaaS use. Do **not** host paying AgentCloud (or MitraBooks/LegalMitra/GruhaMitra/MandirMitra) customers on Vercel Hobby. Use **Cloudflare Pages (`$0`, commercial allowed)** or **Caddy static serving on the backend VM (`$0`)**.
2. **Existing OCI Mumbai VM Confirmed (`instance-20260729-1637`):** `Always Free`, `VM.Standard.E2.1.Micro` (`1 OCPU`, `1 GB` RAM, `0.48 Gbps`, `x86_64`), `Canonical Ubuntu 22.04`, `India West (Mumbai)` (`ap-mumbai-1`), `nextrade-vcn` confirmed free to reuse.
   - Fits **AgentCloud alone** (`~304 MB` peak vs `1,024 MB` total) with India processing residency at **`$0/mo`**.
   - **Too small to co-host `sanmitra_unified-Next`** — leave `sanmitra_unified-Next` untouched on Render Starter (`$7/mo`).

- **Superseded Notice (15 December 2026):** Earlier `Option B` (separate paid Render Standard service) is **superseded** by the confirmed Founder decision **`OPS-D01`: OCI Mumbai (`instance-20260729-1637`, `29`–`32`)**. Existing SanMitra Render applications remain completely untouched.
