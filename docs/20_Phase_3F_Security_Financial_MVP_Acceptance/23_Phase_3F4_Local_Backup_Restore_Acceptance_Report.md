# Phase 3F.4.1 — Local Backup & Restore Acceptance Report (`OP-R03`)

- **Status:** `Partially verified` (schema-only dump & `FORCE RLS` fail-closed data-dump block **verified**; full data + role restore **blocked** pending local `postgres` superuser credential — **do NOT claim full restore acceptance!**)
- **Date:** 14 December 2026
- **Tool:** `pg_dump (PostgreSQL) 16.11` (`C:\Program Files\PostgreSQL\16\bin\pg_dump.exe`)
- **Restrictions Honored:** `FORCE RLS` untouched, zero role privilege changes, zero persistent backup roles, zero external transmissions, zero committed dump files, zero credentials exposed.

---

## 1. Test 1 — Plain Data `pg_dump` as `agentcloud_migrator` (Preserved Finding)

- **Command:** `pg_dump -Fc` against `agentcloud_test` (`20261214_0010`) using `agentcloud_migrator`.
- **Outcome:** **`DUMP_FAILED rc=1`**
- **Exact Error:**
  ```text
  pg_dump: error: query failed: ERROR:  query would be affected by row-level security policy for table "agent_entitlements"
  HINT:  To disable the policy for the table's owner, use ALTER TABLE NO FORCE ROW LEVEL SECURITY.
  ```
- **Interpretation:** Confirms `FORCE ROW LEVEL SECURITY` actively blocks unrestricted dumps even by the table owner (`agentcloud_migrator`), failing closed rather than silently producing an incomplete tenant backup.

## 2. Test 2 — Schema-Only `pg_dump --schema-only` as `agentcloud_migrator`

- **Command:** `pg_dump --schema-only` against `agentcloud_test` (`20261214_0010`).
- **Outcome:** **`SCHEMA_DUMP_OK`**
- **Measured Metrics:**
  - Dump size: **`208,338` bytes**
  - Duration: **`0.53s`**
  - `FORCE ROW LEVEL SECURITY` statements: **`9`**
  - `_finite CHECK` constraints: **`13`**
  - `SECURITY DEFINER` references: **`27`**
  - **`CREATE ROLE` statements: `0`** (proves cluster-global role definitions are **NOT** included in `pg_dump` and must be restored separately via `pg_dumpall --globals-only` or controlled role bootstrap scripts!)
- Temporary SQL output deleted immediately after measurement.

## 3. Local Encryption Tooling Check

- Checked `PATH` for `gpg`, `openssl`, `7z`: **none found** (`Command exited with code 1`).
- **Honest limitation:** Encrypted backup verification was **NOT** performed locally and is **not** claimed.

## 4. Exact Blocker for Full Local Data Restore Drill

- `backend/.env` intentionally contains **only** `AGENTCLOUD_ENV`, `DATABASE_URL`, `AUTH_SYNC_DATABASE_URL`, `MIGRATION_DATABASE_URL`, `POSTGRES_TEST_MIGRATOR_URL`, `POSTGRES_TEST_APP_URL`, and `POSTGRES_TEST_AUTH_SYNC_URL` (no `postgres` superuser credential).
- No local `pg_dumpall --globals-only` or full data-row `pg_restore` into a disposable scratch DB could be executed without either:
  1. The Founder running a local superuser drill into a disposable scratch DB (restoring cluster roles, synthetic seed rows, verifying row-count & financial-total parity, `agentcloud_app` RLS tenant isolation, CFO Intelligence & Business Brief parity, and dropping the scratch DB), **OR**
  2. Executing the full backup/restore verification in **Phase 3F.4.3** external staging before accepting any real customer data.
- **No real customer data may be accepted until a full restore drill passes end to end.**
