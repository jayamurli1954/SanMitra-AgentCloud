# Phase 3B.2D Schema and Migration Proposal (`20261214_0003_auth_sessions`)

**Status:** **Stage 1 Proposal (Revised per `SD-R01`–`SD-R10`) — NOT Executed**  
**Current Revision:** `20261211_0002` (`20261211_0002_rls_roles_and_bootstrap.py`)  
**Proposed Revision:** `20261214_0003` (`20261214_0003_auth_sessions.py`)  
**Target Roles:** Executed exclusively by `agentcloud_migrator`; functions owned by `agentcloud_security_definer` (`NOLOGIN`).

---

## 1. Pre-Migration Baseline (Verified from `20261211_0002`)

- `public.users` has `FORCE ROW LEVEL SECURITY` with policies: `users_self_select`, `users_self_update`, `users_definer_sync`, `users_migrator_all`.
- `agentcloud_security_definer` holds `SELECT, INSERT, UPDATE` on `public.users`; `CREATE` on schema `public` is revoked after ownership transfer.
- `agentcloud_app` holds `SELECT` and `UPDATE (full_name, updated_at)` on `public.users` (**no** write access to `status`, `email_verified`, or the new `session_revoked_after`).
- `agentcloud_auth_sync` holds **zero** direct table privileges and `EXECUTE` on `public.upsert_identity_user(...)` only.

---

## 2. Proposed SQL — Schema Changes (`upgrade()`)

```sql
-- 1. User-level atomic logout-all revocation cutoff (AR-02 / FC-02 / SD-03)
ALTER TABLE public.users
    ADD COLUMN session_revoked_after timestamptz NULL;

-- 2. Provider session registry & tombstone table (IS-03 / ADR-014 / SD-R04 / SD-R06)
CREATE TABLE public.auth_sessions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    -- SD-R06: ON DELETE RESTRICT preserves revocation tombstones if physical user deletion is attempted.
    -- Soft deletion (users.status = 'deleted') remains the standard account lifecycle operation.
    user_id uuid NOT NULL REFERENCES public.users(id) ON DELETE RESTRICT,
    auth_provider text NOT NULL,
    provider_session_id text NOT NULL,
    status text NOT NULL,
    authenticated_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz NULL,
    revocation_reason text NULL,
    created_at timestamptz NOT NULL DEFAULT pg_catalog.now(),
    last_seen_at timestamptz NOT NULL DEFAULT pg_catalog.now(),

    CONSTRAINT ck_auth_sessions_provider_nonempty
        CHECK (pg_catalog.btrim(auth_provider) <> ''),
    CONSTRAINT ck_auth_sessions_provider_sid_nonempty
        CHECK (pg_catalog.btrim(provider_session_id) <> ''),
    CONSTRAINT ck_auth_sessions_status
        CHECK (status IN ('active', 'revoked', 'expired')),
    CONSTRAINT ck_auth_sessions_finite_timestamps
        CHECK (
            pg_catalog.isfinite(authenticated_at)
            AND pg_catalog.isfinite(expires_at)
            AND (revoked_at IS NULL OR pg_catalog.isfinite(revoked_at))
        ),
    CONSTRAINT ck_auth_sessions_expiry_after_auth
        CHECK (expires_at > authenticated_at),
    -- SD-02 / SD-R04: Secondary DB-level hard cap of 7 days (604800 seconds).
    CONSTRAINT ck_auth_sessions_max_lifetime
        CHECK (expires_at <= authenticated_at + interval '604800 seconds'),
    CONSTRAINT ck_auth_sessions_revoked_consistency
        CHECK (
            (status = 'revoked' AND revoked_at IS NOT NULL)
            OR (status IN ('active', 'expired') AND revoked_at IS NULL)
        ),
    CONSTRAINT uq_auth_sessions_provider_sid
        UNIQUE (auth_provider, provider_session_id)
);

-- Lookup & expiry indexes (no raw tokens ever stored)
CREATE INDEX ix_auth_sessions_user_status
    ON public.auth_sessions (user_id, status);

CREATE INDEX ix_auth_sessions_expires_at
    ON public.auth_sessions (expires_at)
    WHERE status = 'active';
```

---

## 3. Proposed Grants & `FORCE ROW LEVEL SECURITY` (`SD-R08`)

Direct `SELECT` on `public.auth_sessions` is **NOT** granted to `agentcloud_app`. All runtime session metadata reads and state transitions flow exclusively through the four restricted `SECURITY DEFINER` functions in `17_Phase_3B2D_Session_Security_and_Privilege_Design.md`.

```sql
-- Default-deny base
REVOKE ALL ON TABLE public.auth_sessions
    FROM PUBLIC, agentcloud_app, agentcloud_auth_sync, agentcloud_security_definer;

-- Definer role: narrow table access required by the 4 lifecycle functions (zero DELETE).
GRANT SELECT, INSERT, UPDATE ON TABLE public.auth_sessions TO agentcloud_security_definer;

-- Enable & force RLS
ALTER TABLE public.auth_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.auth_sessions FORCE ROW LEVEL SECURITY;

CREATE POLICY auth_sessions_definer_all ON public.auth_sessions
    FOR ALL TO agentcloud_security_definer
    USING (true)
    WITH CHECK (true);

CREATE POLICY auth_sessions_migrator_all ON public.auth_sessions
    FOR ALL TO agentcloud_migrator
    USING (true)
    WITH CHECK (true);
```

*Note:* `agentcloud_app` has **zero** direct table privileges on `public.auth_sessions` and **zero** `UPDATE` privilege on `public.users.session_revoked_after` (existing column grant remains strictly `UPDATE (full_name, updated_at)`).

---

## 4. Proposed SQLAlchemy Model Changes (`backend/app/db/models.py` — `SD-R09`)

Matches the SQL migration 1:1 (including the partial index, `ondelete="RESTRICT"`, finite timestamp checks, and 7-day max lifetime check) to prevent Alembic schema drift:

```python
# On User:
session_revoked_after: Mapped[datetime | None] = mapped_column(
    DateTime(timezone=True), nullable=True
)

# New model:
class AuthSession(Base):
    __tablename__ = "auth_sessions"
    __table_args__ = (
        CheckConstraint("btrim(auth_provider) <> ''", name="ck_auth_sessions_provider_nonempty"),
        CheckConstraint("btrim(provider_session_id) <> ''", name="ck_auth_sessions_provider_sid_nonempty"),
        CheckConstraint("status IN ('active', 'revoked', 'expired')", name="ck_auth_sessions_status"),
        CheckConstraint(
            "isfinite(authenticated_at) AND isfinite(expires_at) AND (revoked_at IS NULL OR isfinite(revoked_at))",
            name="ck_auth_sessions_finite_timestamps",
        ),
        CheckConstraint("expires_at > authenticated_at", name="ck_auth_sessions_expiry_after_auth"),
        CheckConstraint(
            "expires_at <= authenticated_at + interval '604800 seconds'",
            name="ck_auth_sessions_max_lifetime",
        ),
        CheckConstraint(
            "(status = 'revoked' AND revoked_at IS NOT NULL) OR "
            "(status IN ('active', 'expired') AND revoked_at IS NULL)",
            name="ck_auth_sessions_revoked_consistency",
        ),
        UniqueConstraint("auth_provider", "provider_session_id", name="uq_auth_sessions_provider_sid"),
        Index("ix_auth_sessions_user_status", "user_id", "status"),
        Index(
            "ix_auth_sessions_expires_at",
            "expires_at",
            postgresql_where=text("status = 'active'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    auth_provider: Mapped[str] = mapped_column(Text, nullable=False)
    provider_session_id: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    authenticated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revocation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
```

---

## 5. Proposed Downgrade (`downgrade()`) & Production Rollback Restriction

```sql
DROP FUNCTION IF EXISTS public.revoke_all_user_sessions(text, text, text);
DROP FUNCTION IF EXISTS public.revoke_auth_session(text, text, text, text);
DROP FUNCTION IF EXISTS public.resolve_active_session(text, text, text);
DROP FUNCTION IF EXISTS public.register_auth_session(text, text, text, timestamptz, integer);

DROP POLICY IF EXISTS auth_sessions_migrator_all ON public.auth_sessions;
DROP POLICY IF EXISTS auth_sessions_definer_all ON public.auth_sessions;
ALTER TABLE public.auth_sessions NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.auth_sessions DISABLE ROW LEVEL SECURITY;
DROP TABLE IF EXISTS public.auth_sessions;

ALTER TABLE public.users DROP COLUMN IF EXISTS session_revoked_after;
```

> [!CAUTION]
> **Production Rollback Warning (`FC-06`):** `alembic downgrade 20261211_0002` is permitted in **disposable/CI/dev databases only**. In production, dropping `auth_sessions` or `users.session_revoked_after` would **silently destroy revocation tombstones and restore previously revoked access**. Production mitigation must disable `/api/v1/auth/*` or retain revocation state intact.

---

## 6. Upgrade Safety & Data Preservation

- `users.session_revoked_after` is nullable with no default rewrite → instant metadata-only operation preserving all existing user rows.
- `auth_sessions` is a brand-new empty table → zero impact on existing Phase 3B.1 rows.
- Temporary `GRANT CREATE ON SCHEMA public TO agentcloud_security_definer` inside `upgrade()` is immediately followed by `REVOKE CREATE ON SCHEMA public FROM agentcloud_security_definer` (identical to `20261211_0002:24,502`).
- Stage 2 migration sequence (upon separate approval):
  1. `alembic upgrade head` on `agentcloud_test` → verify `downgrade 20261211_0002` → `upgrade head`.
  2. Run full backend + session RLS suite + standalone PG security preflight.
  3. Upgrade `agentcloud_dev` and confirm `alembic_version = 20261214_0003`.
