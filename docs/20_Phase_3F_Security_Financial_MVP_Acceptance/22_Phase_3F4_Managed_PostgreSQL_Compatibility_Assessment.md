# Phase 3F.4.1 — Managed PostgreSQL Compatibility Assessment (`OP-R01` & `OP-R02`)

- **Status:** `Documentation verified only` (no external Supabase project created; live verification deferred to **Phase 3F.4.3** staging)
- **Baseline:** Migrations `20261211_0001` through `20261214_0010` (`9` `FORCE RLS` tables, `13` finite monetary checks, `5` custom roles)
- **Verification Date:** 14 December 2026

---

## 1. Migration Compatibility Matrix (`0001`–`0010` vs Managed Supabase PostgreSQL)

> **Critical distinction:** None of migrations `0001`–`0010` execute `CREATE ROLE`. All 5 custom roles (`agentcloud_migrator`, `agentcloud_app`, `agentcloud_auth_sync`, `agentcloud_security_definer`, `agentcloud_entitlement_ops`) must be provisioned **separately** prior to `alembic upgrade head`. On managed Supabase, the `postgres` role is **not** an unrestricted superuser (`supabase_admin` is reserved).

| Requirement in `0001`–`0010` | Documented Supabase Support | Compatibility Status | Staging Live Test Required? |
|---|---|---|---|
| `CREATE EXTENSION IF NOT EXISTS pgcrypto` (`0001`) | Supported / pre-installed on Supabase | Documentation verified only | Yes |
| Custom `LOGIN` / `NOLOGIN` roles (`agentcloud_*`) | Supported via SQL with `CREATEROLE` (non-superuser); password-protected `LOGIN` roles require explicit provisioning | Documentation verified only | **Yes** (verify `BYPASSRLS` NOT granted) |
| Role membership & `OWNER TO agentcloud_security_definer` | Requires creator/migrator to hold role membership in `agentcloud_security_definer` (`GRANT ... TO ...`) — PostgreSQL 16 strict `CREATEROLE` rules apply | Documentation verified only | **Yes** (verify exact `GRANT`/`REVOKE` order) |
| `REVOKE CREATE ON SCHEMA public FROM PUBLIC` & temp `GRANT CREATE ...` (`0002`–`0010`) | Supported on `public` owned/managed by `postgres`; confirm no conflict with Supabase internal roles | Documentation verified only | **Yes** |
| Table / column `GRANT` / `REVOKE` | Standard PostgreSQL privileges | Documentation verified only | Yes |
| `SECURITY DEFINER` functions (`27` occurrences in DDL dump) | Supported; `search_path = pg_catalog, public` explicitly pinned | Documentation verified only | **Yes** |
| `FORCE ROW LEVEL SECURITY` (`9` tables) | Supported in PostgreSQL 16; note blocks naive `pg_dump` under table owner | **Verified locally**; doc-only on Supabase | **Yes** |
| Custom GUCs (`current_setting('app.*')` / `SET LOCAL`) | Supported inside explicit `BEGIN ... COMMIT` transactions | Documentation verified only | **Yes** |
| **Supavisor Transaction Pooler (port `6543`)** | Must use `SET LOCAL` / `set_config(..., true)` only — session-level `SET` leaks across pooled clients. Confirm SQLAlchemy `psycopg` prepared statements compatibility! | Documentation verified only | **Yes** (prefer **Session mode `5432` or direct connection** for migrations & auth sync!) |
| Alembic migration execution | Run via **direct connection** (never transaction pooler `6543`) | Documentation verified only | **Yes** |
| Entitlement operator login (`agentcloud_entitlement_ops`) | Requires separate dedicated `LOGIN` credential with restricted `EXECUTE` only | Documentation verified only | **Yes** |

---

## 2. Managed Supabase Backup Coverage Assessment (`OP-R02`)

| Aspect | Official Documentation Summary (14 Dec 2026) | Status |
|---|---|---|
| **Daily backup mechanism** | **Pro ($25/mo):** automated daily backups, **7-day retention**. **Team ($599/mo):** 14-day retention. **Free ($0):** **no automated backups**. | Documentation verified only |
| **Physical vs logical** | Modern Postgres (`15.8.1.079+`) defaults to **physical backups**; smaller legacy projects may use logical. Verify exact mode on created project. | Documentation verified only |
| **PITR availability & pricing** | Paid add-on using continuous WAL-G archiving (`~$100/mo` for 7d window; replaces daily backups). **Unlogged tables are excluded.** | Documentation verified only |
| **Restore granularity & downtime** | Daily restores whole DB to daily snapshot (brief downtime during restore). PITR restores to exact second. | Documentation verified only |
| **`auth` schema & identities** | Included inside PostgreSQL cluster physical backups (lives in `auth` schema). | Documentation verified only |
| **Custom roles & grants** | Physical backups preserve cluster globals/roles; **logical `pg_dump` does NOT** (`create_role_count=0` verified locally!). | **Verified locally** (logical); doc-only (physical) |
| **`SECURITY DEFINER` functions** | Preserved in both physical and logical schema backups. | **Verified locally** (schema dump) |
| **Storage objects** | **NOT included** in database backups (metadata only). Acceptable for current MVP because `raw_file_retained: false`. | Documentation verified only |
| **Region & encryption** | Stored encrypted at rest inside provider infrastructure; verify exact backup region & KMS policy before pilot. | Documentation verified only |
| **Project deletion** | **Immediate and irreversible**: deletes DB, Auth users, Storage, logs, **AND all automated backups/PITR snapshots**. | Documentation verified only |
| **Independent off-provider export** | Requires either managed backup export or separately approved read-only `BYPASSRLS` backup role + AES-256 encrypted external archive. | **Blocked pending external staging & Founder approval** |

## 3. Sources
- https://supabase.com/docs/guides/platform/backups
- https://supabase.com/docs/guides/database/connecting-to-postgres
- https://supabase.com/docs/guides/platform/regions
- https://supabase.com/pricing
