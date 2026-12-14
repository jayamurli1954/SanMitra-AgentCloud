# Phase 3F.4.1 — Backup, Recovery & Operational Security Plan

- **Status:** `proposed` (planning only — **zero external backup uploads, zero paid services**)
- **Cross-References:** `OPS-05`, `OPS-06`, `OPS-07`, `WR-B03`, `FI-P01`, `FI-P02`, `BA-P04`

---

## 1. Local Synthetic Backup Drill Result (14 December 2026)

Executed `pg_dump.exe` (`PostgreSQL 16`, `C:\Program Files\PostgreSQL\16\bin\pg_dump.exe`) against local `agentcloud_test` (`20261214_0010`) using `POSTGRES_TEST_MIGRATOR_URL` (`agentcloud_migrator`):

- **Observed Result:** `DUMP_FAILED rc=1`
- **Exact Error:**
  ```text
  pg_dump: error: query failed: ERROR:  query would be affected by row-level security policy for table "agent_entitlements"
  HINT:  To disable the policy for the table's owner, use ALTER TABLE NO FORCE ROW LEVEL SECURITY.
  ```
- **Engineering Significance:**
  - This confirms **`FORCE ROW LEVEL SECURITY`** is genuinely active even against the table owner (`agentcloud_migrator`).
  - A naive `pg_dump` scheduled under `agentcloud_migrator` **fails closed** rather than silently producing an incomplete tenant backup.
  - Note: never use `--enable-row-security` for full-database backups (it silently omits rows hidden by RLS!).

### Required Production Backup Mechanism
1. **Primary (Recommended):** Managed PostgreSQL **physical/WAL backups** (e.g., Supabase Pro automated daily backups, 7d retention; add PITR at 25+ paying customers). Physical backups capture the entire cluster atomically without bypassing or disabling `FORCE RLS`.
2. **Secondary / Off-Host Logical Backup (Optional):** Dedicated **`agentcloud_backup`** role with **`BYPASSRLS` + `LOGIN` + read-only `SELECT`** only (never `SUPERUSER`, never DML/DDL, never used by the FastAPI app or migrations), dumping to **AES-256 encrypted** off-host archive (`age`/`gpg`/`KMS`) stored in an approved region with strict key separation.
3. **Restore Verification Drill (Pre-Pilot & Monthly):** Restore latest backup into an isolated scratch DB, then assert:
   - `alembic_version == head` (`20261214_0010` or current)
   - `9` `FORCE RLS` tables active
   - `13` finite monetary `CHECK` constraints active
   - Row-count & reconciliation-sum parity checks pass
   - Drop scratch DB after recording drill timestamp & elapsed RTO.

---

## 2. Proposed Recovery Objectives (`proposed` — Founder Approval Needed)

| Tier | Backup Cadence | Proposed RPO | Proposed RTO | Retention |
|---|---|---|---|---|
| **Internal Staging** | Manual `pg_dump` before migrations | Best-effort (24h) | 4 hours | 7 days |
| **Controlled Pilot (≤5 businesses)** | Automated daily (Supabase Pro) + weekly encrypted off-host logical dump | **≤24 hours** | **≤4 hours** | 7d daily + 30d weekly |
| **Initial Commercial (25–100 businesses)** | Managed daily + **PITR add-on** (evaluate at 25+ customers) | **≤15 minutes** (with PITR) | **≤2 hours** | 7–14d PITR + 30d archive |

### Migration & Rollback Strategy
- Always take a verified snapshot/backup **before** running `alembic upgrade head` in staging/production.
- Prefer **forward-fix migrations** in production; run destructive `downgrade` only when explicitly verified on staging with zero data loss.
- Preserve pre-migration integrity checks (as in `20261214_0010` refusing `NaN` rows with `SQLSTATE 22023`).

---

## 3. Operational Security Controls Checklist

| Control | Design / Requirement | Preserved Gate |
|---|---|---|
| **Secret Management** | Inject secrets via platform vault/env vars (never commit `.env`, rotate DB passwords & keys quarterly / on staff exit) | `OPS-05` |
| **TLS & Transport** | TLS 1.2+ everywhere (browser → CDN/API, API → Supabase Auth, API → Postgres `sslmode=require`), HSTS header | `OPS-05` |
| **CORS & Security Headers** | Strict single-origin allowlist matching deployed frontend origin; `Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff`, `CSP`, `Referrer-Policy: no-referrer` | `OPS-05` |
| **Connection Pooling** | Bounded SQLAlchemy pool sized below Postgres connection limit (use transaction/session pooler carefully with `SET LOCAL` tenant context — verify `SET LOCAL` compatibility in staging!) | `OPS-05`, `WR-B03` |
| **Least-Privilege Roles** | Preserve 5-role split: `agentcloud_migrator`, `agentcloud_app`, `agentcloud_auth_sync`, `agentcloud_security_definer`, `agentcloud_entitlement_ops` (+ optional read-only `agentcloud_backup` with `BYPASSRLS`) | `WR-B03` |
| **Health Checks** | `/api/health` liveness endpoint (zero secrets/DB details exposed); configure external uptime check + alert | `OPS-06` |
| **Rate Limiting** | Reverse-proxy / API-gateway rate limiting on `/api/v1/auth/*`, `/financial-ingestion/uploads`, and `/cfo/*` per IP & authenticated user | `OPS-06` |
| **Parser Worker Concurrency** | **`BoundedSemaphore(2)` is PER application worker process, NOT deployment-wide.** Size `workers × MAX_CONCURRENT_PARSES` to fit container RAM (recommend `>=2 GB` RAM for 1 worker × 2 parses; add global queue/limit before horizontal autoscaling) | `FI-P01`, `OPS-06` |
| **Upload Limits & Timeouts** | Reverse proxy enforces `5 MiB` body cap (returning proper `413` with clean CORS & error body before backend reset), client-side pre-flight guard (`BA-GAP-01`), backend `10s`–`30s` parser deadline (`408`) | `BA-GAP-01`, `BA-P04` |
| **Logging & Redaction** | Retain `SafeErrorMiddleware` JSON logging (`route_template` + `error_category` only); zero JWTs, cookies, filenames, or financial amounts | `IS-05`, `OPS-06` |
| **Dependency Scanning** | CI/scheduled `pip-audit` + `npm audit` + GitHub Dependabot alerts; patch critical/high CVEs within 7 days | `OPS-07` |
| **Incident Response** | Document 1-page founder runbook: detect → contain (revoke sessions/entitlements/keys) → assess scope (RLS/audit logs) → notify affected customers → post-mortem | `OPS-07` |


---

## `OP-R05` & `OP-R06` Security Corrections Addendum (14 December 2026)

- **`OP-R05` — TLS Server Identity Verification:** PostgreSQL `sslmode=require` encrypts transit **without** verifying the server certificate or hostname against a trusted CA. Production database URLs **must** enforce **`sslmode=verify-full`** with provider-supplied CA root certificate (`sslrootcert=/path/to/prod-ca.crt`) and strict hostname matching. Verify HTTPS-only frontend/API, strict single-origin CORS, CSP, `Cache-Control: private, no-store`, and `DEV_TOKEN_AUTH_ENABLED=false`.
- **`OP-R06` — Hardcoded Parser Concurrency:** `MAX_CONCURRENT_PARSES = 2` is hardcoded in `backend/app/ingestion/isolated_parser.py:20` (per application worker process, NOT deployment-wide). Deployment-wide concurrency equals `containers × workers × 2`.
- **`OP-R03` Cross-Ref:** Plain `pg_dump` fails closed under `agentcloud_migrator` (`FORCE RLS` on `agent_entitlements`), while `pg_dump --schema-only` succeeded (`208,338 B`, `0 CREATE ROLE`). See `23_Phase_3F4_Local_Backup_Restore_Acceptance_Report.md`.
