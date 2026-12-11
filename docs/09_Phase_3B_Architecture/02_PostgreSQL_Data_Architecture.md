# PostgreSQL Data Architecture and Development Environment

**Status:** Proposed — Awaiting Founder Approval (`DR-02`, `DR-03`)
**Date:** 11 December 2026

---

## 1. PostgreSQL Development & Testing Environment Assessment

Docker Desktop and WSL2 are unavailable on the development laptop and their installation is not authorized. Environment inspection on 11 December 2026 confirmed:

| Environment Option | Availability / Status | Cost | Suitability |
|---|---|---|---|
| **Existing Native Local PostgreSQL 16** | **Already installed & running** (`postgresql-x64-16` Windows service; `C:\Program Files\PostgreSQL\16\bin\psql.exe` verified) | **$0/mo** | **Recommended for local dev & pytest.** Create an isolated `agentcloud_dev` and `agentcloud_test` database with a dedicated non-superuser role. |
| **GitHub Actions `postgres:16` Service Container** | Natively supported on `ubuntu-latest` runners | **$0/mo** (included in GitHub Free minutes) | **Recommended for Linux CI.** Runs real Alembic migrations, RLS tests, and pytest integration suite on every authorized CI run. |
| **Managed Cloud PostgreSQL (Dev/Staging)** | Neon Free ($0/mo, 1 GB) / Neon Launch ($0 base + usage) / Supabase Pro ($25/mo, Mumbai `ap-south-1`) | $0–$25/mo | **Defer to staging/production** (requires separate provisioning approval). |

**Policy:** SQLite must **never** be used as evidence for PostgreSQL-specific constraints, `UUID`/`TIMESTAMPTZ` types, or Row-Level Security (RLS). `validate_database_url()` continues to block SQLite outside `development`/`test`.

---

## 2. Entity Relationship Diagram

```mermaid
erDiagram
    users ||--o{ workspace_memberships : "has"
    workspaces ||--o{ workspace_memberships : "contains"
    workspaces ||--o{ agent_entitlements : "holds"
    agent_catalogue ||--o{ agent_entitlements : "defines"
    workspaces ||--o{ audit_events : "scopes (nullable)"
    users ||--o{ audit_events : "actor (nullable)"

    users {
        uuid id PK
        text auth_provider "e.g. supabase | dev_jwks"
        text provider_subject "External sub claim; unique with auth_provider"
        citext email UK
        text full_name
        text status "pending_verification|active|suspended|deleted"
        boolean email_verified
        timestamptz created_at
        timestamptz updated_at
        timestamptz deleted_at
    }

    workspaces {
        uuid id PK
        text name
        text slug UK
        char_2 country_code "Default IN"
        char_3 base_currency "ISO 4217; default INR"
        text timezone "IANA; default Asia/Kolkata"
        text locale "BCP 47; default en-IN"
        smallint fy_start_month "1-12; default 4 (April)"
        text status "active|suspended|pending_deletion|deleted"
        uuid created_by_user_id FK
        timestamptz created_at
        timestamptz updated_at
        timestamptz deleted_at
    }

    workspace_memberships {
        uuid id PK
        uuid workspace_id FK
        uuid user_id FK
        text role "owner|admin|analyst|viewer"
        text status "active|suspended|revoked"
        uuid invited_by_user_id FK
        timestamptz created_at
        timestamptz updated_at
    }

    agent_catalogue {
        uuid id PK
        text agent_key UK "e.g. cfo_agent"
        text display_name
        text description
        text status "active|coming_soon|deprecated"
        boolean is_default_enabled
        timestamptz created_at
        timestamptz updated_at
    }

    agent_entitlements {
        uuid id PK
        uuid workspace_id FK
        uuid agent_id FK
        text status "trial|active|expired|suspended|revoked"
        text grant_source "pilot_manual|dev_seed|future_billing"
        timestamptz valid_from
        timestamptz valid_until "Nullable = no fixed expiry"
        jsonb limits_json "Optional future usage limits"
        text granted_by_actor
        text revocation_reason
        timestamptz created_at
        timestamptz updated_at
    }

    audit_events {
        uuid id PK
        uuid workspace_id FK "Nullable for auth-only events"
        uuid actor_user_id FK "Nullable for system/anon events"
        text actor_type "user|platform_admin|system"
        text event_type
        text target_type
        uuid target_id
        text outcome "success|denied|failure"
        jsonb metadata_sanitized "No PII/secrets/financials"
        timestamptz created_at
    }
```

*Note:* If **Option B (Self-Hosted Auth)** is selected over Supabase Auth, add `user_credentials` (`user_id` PK/FK, `password_hash`, `password_updated_at`), `user_sessions` (`id`, `user_id` FK, `token_hash` UK, `expires_at`, `revoked_at`), and `verification_tokens` (`id`, `user_id` FK, `purpose`, `token_hash` UK, `expires_at`, `consumed_at`).

---

## 3. Core Schema Constraints, Indexes & Invariants

1. **Identifiers & Timestamps:** All primary keys are `UUID` (`gen_random_uuid()` or Python `uuid4`). All timestamps are `TIMESTAMPTZ` in UTC.
2. **Unique Constraints:**
   - `users.email` (`CITEXT` or `LOWER(email)` unique index) — prevents case-variant duplicates.
   - `users(auth_provider, provider_subject)` (unique composite constraint `WHERE provider_subject IS NOT NULL`) — guarantees provider-independent identity mapping (`AC-01`).
   - `workspaces.slug` (unique).
   - `workspace_memberships(workspace_id, user_id)` (unique — one membership record per user per workspace).
   - `agent_catalogue.agent_key` (unique).
   - `agent_entitlements(workspace_id, agent_id)` (unique active/current entitlement row per workspace-agent pair, or partial unique index `WHERE status IN ('trial', 'active')`).
3. **International Readiness (`AC-05`):** `workspaces` stores ISO `country_code` (`IN`), ISO 4217 `base_currency` (`INR`), IANA `timezone` (`Asia/Kolkata`), BCP 47 `locale` (`en-IN`), and `fy_start_month` (`4`). `INR` is the initial default, **not** a hardcoded platform-wide restriction.
4. **Ownership Invariant:** Every active workspace **must** have at least one `active` membership with `role = 'owner'`. Workspace creation (`workspaces` + `workspace_memberships`) runs in a **single database transaction** (`SERIALIZABLE` or row-locked ownership update on transfer/demotion).
5. **Cross-Tenant FK Integrity:** Future tenant-scoped tables (e.g., Phase 3C `workbook_imports`) will carry `workspace_id` and composite foreign keys `(workspace_id, id)` where referencing parent workspace records, preventing cross-tenant reference injection.

---

## 4. Row-Level Security (RLS) and Application-Level Isolation (`AC-02`)

We propose **defence-in-depth**: explicit application-layer `WHERE workspace_id = :ctx_workspace_id` filtering **plus** PostgreSQL Row-Level Security (RLS) on tenant-scoped tables (`workspaces`, `workspace_memberships`, `agent_entitlements`, `audit_events`, and future 3C/3D/3E tables).

- **Default-Deny Transaction-Local Context:** On each authenticated workspace-scoped request, after verifying JWT and active membership, the backend executes inside the request transaction:
  ```sql
  SELECT set_config('app.current_workspace_id', :workspace_id::text, true);
  SELECT set_config('app.current_user_id', :user_id::text, true);
  ```
  The third argument `true` binds the setting strictly to the **current transaction** (`SET LOCAL`), preventing connection-pool leakage across requests. RLS policies use `NULLIF(current_setting('app.current_workspace_id', true), '')::uuid` so missing or empty context evaluates to `NULL` and **denies all rows by default**.
- **Connection Pooling:** Compatible with SQLAlchemy pooling and PgBouncer `transaction` pooling mode because `SET LOCAL` resets automatically on `COMMIT`/`ROLLBACK`.
- **Database Role & Privilege Model:**
  - `agentcloud_migrator` (owns schema, runs Alembic migrations only; never used by the web API).
  - `agentcloud_app` (`NOSUPERUSER`, `NOBYPASSRLS`, **non-owner** of all tenant tables; granted `SELECT, INSERT, UPDATE, DELETE` on app tables).
  - All tenant tables use both `ENABLE ROW LEVEL SECURITY` **and** `FORCE ROW LEVEL SECURITY`.
  - `audit_events` receives `INSERT, SELECT` only for `agentcloud_app` (`REVOKE UPDATE, DELETE` — append-only via privilege restriction; **not** claimed to be cryptographically tamper-proof against a superuser/DBA).
- **Avoiding Circular RLS Dependencies (Bootstrap & Membership Lookup):**
  - *Identity resolution & `GET /api/v1/workspaces`:* Before a workspace is selected, `app.current_workspace_id` is unset. `users` and `workspace_memberships` allow `SELECT` when `user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid` (or via a narrow `SECURITY DEFINER` function with `SET search_path = pg_catalog, public` owned by `agentcloud_migrator`).
  - *Atomic Workspace Creation (`POST /api/v1/workspaces`):* Executed via a narrow `SECURITY DEFINER` stored function `create_workspace_with_owner(p_user_id, ...)` (or transactionally setting `app.current_workspace_id` to the newly generated `workspace_id` before inserting `workspaces` + `Owner` `workspace_memberships`), so `agentcloud_app` never needs `BYPASSRLS`.
- **Mandatory Verification Rule:** All RLS tests **must** execute using the restricted `agentcloud_app` role against real PostgreSQL 16 — never a superuser.

---

## 5. Migration Strategy & Data Lifecycle

- **Migration Ordering:**
  1. `0001_enable_extensions_and_users` (`citext`/`pgcrypto` if needed, `users`)
  2. `0002_workspaces_and_memberships` (`workspaces`, `workspace_memberships`)
  3. `0003_agent_catalogue_and_entitlements` (`agent_catalogue`, `agent_entitlements`, seed `cfo_agent`)
  4. `0004_audit_events_and_rls_policies` (`audit_events`, enable/force RLS, least-privilege grants)
- **Upgrade & Rollback:** Every Alembic migration must implement both `upgrade()` and `downgrade()`, be tested in CI (`upgrade head` → `downgrade base` → `upgrade head`) against `postgres:16`, and never contain destructive data drops without an explicit backup/approval gate.
- **Retention & Deletion Lifecycle (`AC-06`):**
  - **Suspension (`status = 'suspended'`):** Temporary operational/billing hold; data preserved, access blocked.
  - **Soft-Delete & Recovery (`status = 'pending_deletion'`, `deleted_at`):** Immediate access revocation across all sessions/APIs, with a proposed **30-day recovery window** (`DR-07`) before permanent purge.
  - **Permanent Deletion & Backup Retention:** Hard-deletion/anonymization of PII after the recovery window; physical backups (e.g., 7-day rolling retention on Supabase Pro) age out naturally and are documented as a backup-erasure boundary.
  - **Statutory Retention Obligations:** Financial records introduced in Phases 3C–3E will be subject to applicable Indian statutory retention/legal-hold rules before hard-deletion is executed.
  - **Audit Trail:** `audit_events` is append-only for `agentcloud_app` (`INSERT, SELECT` only) and stores **zero** passwords, tokens, or financial payloads; after user/workspace purge, `actor_user_id`/`workspace_id` are nullified or replaced with anonymized tombstone IDs. Note: privilege-restricted append-only storage is **not** cryptographically tamper-proof against superuser/DBA access.
