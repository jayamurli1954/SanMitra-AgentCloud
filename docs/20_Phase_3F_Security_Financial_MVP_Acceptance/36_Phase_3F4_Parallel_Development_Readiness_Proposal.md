# Phase 3F.4 — Parallel Development Readiness Proposal (Track B)

- **Status:** `Proposed — Infrastructure-Independent Execution Plan (Awaiting Review & Founder Approval)`
- **Date:** 17 December 2026
- **Additional Expenditure:** `₹0 / $0`
- **Scope:** Maintain momentum toward CFO Agent MVP (`10 Jan 2027`) without modifying OCI, deploying to cloud, or relaxing any mandatory Phase 3F acceptance gate.

---

## 1. Boundary: Locally Testable vs. Mandatory Cloud Staging Gates

| Gate Category | Locally Testable Now (`₹0`, Windows + PostgreSQL 16 + Local Browser) | Mandatory External Cloud Staging (`Phase 3F.4.3`, Blocked on Cloud Host / Supabase / SMTP) |
|---|---|---|
| **Data & Migrations (`SF-P01`)** | Clean `0008` → `head` migration, refused downgrade preservation, JSONB/numeric checks | Live managed/cloud PostgreSQL backup & restore parity |
| **Concurrency & Authz (`SF-P02`, `SF-P03`, `PI-R01/02`, `DI-P01/03`, `WR-D01/02`)** | Concurrent membership/entitlement revocation, archival, suspension, Brief mid-calc revocation | Multi-user live JWTs & reverse-proxy concurrency |
| **Financial Accuracy (`SF-P04`, `FI-P03`, `C-06`)** | Broader synthetic validation pack + Founder CA expected-output cross-check | N/A (logic is deterministic, host-independent) |
| **Browser & Exports (`BA-P01`, `BA-P03`, `BA-P04` deterministic, `BA-P05` partial)** | Real file chooser upload, template download, `408`/`503` UI copy, clipboard/Markdown/print inspection, deterministic parser disconnects | Deployed reverse-proxy (`Caddy`) disconnect/buffering (`BA-P04` proxy), live network latency (`BA-P02`) |
| **Identity & Production Ops (`IS-03`–`05`, `SR-07`, `WR-B03`, `OPS-01`–`07`)** | Rehearsal scripts, systemd/Caddy config templates, `pg_dump`/restore drill on local PG16 | Live Supabase JWKS rotation, SMTP email verify, TLS/HSTS, `ufw`, 5-role RLS on deployed DB, off-box backup restore |

> **Zero Silent Downgrade Rule (`OP-R08`):** Completing local gates does **not** waive `IS-03`–`05`, `SR-07`, `WR-B03`, `BA-P04` proxy, or `OPS-01`–`07` before external customer pilot (`20 Jan 2027`).

---

## 2. Proposed Track B Workstreams (All `₹0`, Infrastructure-Independent)

### Workstream 1 — Synthetic Staging Dataset Pack (`SF-P04` / `FI-P03` / `C-06`)
- **Goal:** Build a deterministic, zero-PII synthetic workbook suite covering all `SF-P04` scenarios:
  - Service & manufacturing businesses, AR-heavy, AP-heavy, zero-balance, multi-company/snapshot histories (`>25` snapshots for `BA-P05` pagination), control-total mismatches, duplicate invoice keys, advances/credit notes, customer concentration, `7/14/30d` aging buckets, missing due dates (`Due Date Unknown`), and extreme monetary values.
- **Verification:** Cross-check calculated outputs against Founder CA-verified expected numbers.

### Workstream 2 — Local Deployment Rehearsal (`systemd` + `Caddy` + `PostgreSQL 16`)
- **Goal:** Rehearse exact production startup, health check (`/api/health`), 5-role `FORCE RLS` DB initialization, `alembic upgrade head`, and graceful shutdown locally on the Windows 16 GB host (and in a clean local Linux/WSL2 container if available & authorized).
- **Deliverable:** Deterministic pre-flight checklist and verified `Caddyfile` + `systemd` unit templates (no secrets committed).

### Workstream 3 — Backup & Restore Acceptance Preparation (`OP-R03` / `OPS-05`)
- **Goal:** Script and rehearse automated `pg_dump` (custom format), SHA-256 checksum verification, encrypted archive creation, clean-DB restore (`pg_restore`), and row-count/financial-checksum parity verification locally.
- **Note:** Establishes repeatable procedure before cloud staging; live off-box cloud restore drill remains mandatory under `Phase 3F.4.3`.

### Workstream 4 — Remaining Local Operational & Browser Acceptance Gates
- Execute and document local portions of:
  - **`SF-P01`** (clean `0008` baseline migration + downgrade refusal verification)
  - **`BA-P01` & `BA-P03`** (manual/Playwright desktop Chrome real file-chooser upload, template download, `.md` export byte-level check, clipboard & print preview, `RI-MVP-01` presence)
  - **`BA-P04` (deterministic)** (disconnects during isolated parsing, before persistence, during DB transaction, after commit, child process cleanup)

### Workstream 5 — Linux & ARM64 (`aarch64`) Compatibility Testing Strategy
- **Purpose:** De-risk **Option 3 (OCI Ampere A1 Flex)** before any cloud provisioning:
  1. Audit `manylinux_aarch64` wheel availability on PyPI for every pin in `backend/requirements.txt` (`psycopg[binary]==3.3.10`, `PyJWT[crypto]==2.15.1` / `cryptography`, `fastapi==0.165.2` / `pydantic-core`, `uvicorn==0.56.0`, `openpyxl==3.1.5`, `defusedxml==0.7.1`).
  2. Audit `frontend/package.json` (`vite==8.4.2`, `typescript==7.0.2`) for `linux-arm64` build support (or confirm pre-built static `dist/` transfer).
  3. Test `pip install --dry-run --platform manylinux2014_aarch64 --only-binary=:all:` (or local ARM64 container if Docker is authorized/installed) so zero source-compilation surprises occur.

### Workstream 6 — Reproducible Deployment & Rollback Procedures
- Standardize:
  - **Pre-deploy gate:** Git commit SHA pin, Alembic migration dry-run, `pg_dump` snapshot taken *before* schema/app update.
  - **Deploy:** Atomic venv/artifact swap, `alembic upgrade head`, `systemctl restart`, `/api/health` smoke check.
  - **Targeted rollback:** Restore previous release directory, restore pre-deploy `pg_dump` if schema changed, `systemctl restart`, verify `/api/health`.

---

## 3. Recommended Immediate Next Step (Awaiting Authorization)
1. Approve **Track B** Workstreams 1, 3, 4, and 5 (`₹0`, zero cloud changes) to keep the `10 Jan 2027` MVP target on track during the 48-hour `OCI-F03` window — starting with **ARM64 `manylinux_aarch64` dependency compatibility verification** (`Workstream 5`) and **local synthetic financial validation (`SF-P04`)** (`Workstream 1`).
2. Keep **Phase 3F.4.2A** marked **`Blocked`** until either `instance-20260729-1637` starts or a separately authorized `VM.Standard.A1.Flex` (`2 OCPU / 12 GB RAM`, `Canonical-Ubuntu-22.04-aarch64-2026.11.05-0`) provisioning test inside `nextrade-vcn` succeeds (or a paid fallback is approved).
