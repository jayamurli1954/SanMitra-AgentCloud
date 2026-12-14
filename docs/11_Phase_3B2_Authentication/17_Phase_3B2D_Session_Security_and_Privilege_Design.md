# Phase 3B.2D Session Security and Privilege Design

**Status:** **Stage 1 Proposal (Revised per `SD-R01`–`SD-R10`) — NOT Implemented**  
**Date:** 14 December 2026

---

## 1. Approved Founder Decisions (`SD-01`–`SD-05`)

| ID | Decision | Status | Enforcement |
|---|---|---|---|
| **SD-01** | `agentcloud_app` as sole runtime `EXECUTE` grantee for the 4 session lifecycle functions | **Approved (with conditions)** | Trusted backend caller only; zero direct `public.auth_sessions` privileges (`SD-R08`); `PUBLIC` & `agentcloud_auth_sync` revoked. |
| **SD-02** | Hard SQL maximum absolute session lifetime of `604800` seconds (7 days) | **Approved** | Enforced inside `register_auth_session()` **and** DB constraint `ck_auth_sessions_max_lifetime`. |
| **SD-03** | Monotonic `GREATEST()` `logout-all` cutoff | **Approved** | Captured via `pg_catalog.clock_timestamp()` **after** acquiring `users FOR UPDATE` lock (`SD-R02`). |
| **SD-04** | `revoke_all_user_sessions()` returns `integer` count of newly revoked active sessions | **Approved** | Active-but-already-expired sessions transition to `'expired'` and are **not** counted as newly revoked (`SD-R07`). |
| **SD-05** | No automatic tombstone purge in Phase 3B.2D | **Approved** | `ON DELETE RESTRICT` on `auth_sessions.user_id` (`SD-R06`); soft delete remains standard account lifecycle. |

---

## 2. Trusted Caller Authorization Boundary (`SD-R01`)

PostgreSQL **does not** cryptographically verify JWT signatures. `agentcloud_app` is a **trusted backend runtime role**: a holder of compromised `agentcloud_app` credentials could pass arbitrary `(p_auth_provider, p_provider_subject, p_provider_session_id)` arguments.

Mandatory controls bounding this residual risk:
1. Every Python entry point (`register_session_from_access_token`, `resolve_session_from_access_token`, `logout_session_from_access_token`, `logout_all_sessions_from_access_token`) **must** verify the bearer JWT via `AuthProvider.verify_access_token()` before any DB call.
2. Request payloads, query parameters, and headers may **never** override `auth_provider`, `provider_subject`, or `provider_session_id`.
3. Low-level DB helpers are kept internal (excluded from `app.auth.__all__`, matching `FC-C02`); zero generic SQL/RPC execution endpoints exist.
4. Phase 3B.2E binds verified identity & session checks to request-scoped DB sessions and `FORCE RLS` before any `/api/v1/auth/*` route is mounted.
5. **Residual Risk:** Compromise of `agentcloud_app` DB credentials remains a high-severity backend credential compromise mitigated by least-privilege secret rotation, network isolation, and zero direct write privileges on `auth_sessions`.

---

## 3. Role Separation & Ownership Matrix

| Function | Owner | `EXECUTE` Granted To | `EXECUTE` Denied To |
|---|---|---|---|
| `public.register_auth_session(text, text, text, timestamptz, integer)` | `agentcloud_security_definer` | `agentcloud_app` | `PUBLIC`, `agentcloud_auth_sync` |
| `public.resolve_active_session(text, text, text)` | `agentcloud_security_definer` | `agentcloud_app` | `PUBLIC`, `agentcloud_auth_sync` |
| `public.revoke_auth_session(text, text, text, text)` | `agentcloud_security_definer` | `agentcloud_app` | `PUBLIC`, `agentcloud_auth_sync` |
| `public.revoke_all_user_sessions(text, text, text)` | `agentcloud_security_definer` | `agentcloud_app` | `PUBLIC`, `agentcloud_auth_sync` |

---

## 4. Complete Proposed Executable SQL (`SD-R10`)

*Design proposal only — NOT executed. Executed inside `20261214_0003_auth_sessions.py` after temporary `GRANT CREATE ON SCHEMA public TO agentcloud_security_definer`, immediately revoked at the end of `upgrade()`.*

```sql
-- ============================================================================
-- A. public.register_auth_session(...)
-- ============================================================================
CREATE FUNCTION public.register_auth_session(
    p_auth_provider text,
    p_provider_subject text,
    p_provider_session_id text,
    p_authenticated_at timestamptz,
    p_max_lifetime_seconds integer DEFAULT 604800
)
RETURNS TABLE (
    session_id uuid,
    user_id uuid,
    session_status text,
    authenticated_at timestamptz,
    expires_at timestamptz,
    outcome text
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_provider text := pg_catalog.btrim(p_auth_provider);
    v_subject text := pg_catalog.btrim(p_provider_subject);
    v_sid text := pg_catalog.btrim(p_provider_session_id);
    v_user_id uuid;
    v_user_status text;
    v_email_verified boolean;
    v_revoked_after timestamptz;
    v_now timestamptz;
    v_expires_at timestamptz;
    v_existing public.auth_sessions%ROWTYPE;
    v_inserted_id uuid;
BEGIN
    -- SD-R04: Explicit NULL, blank, non-finite, and lifetime-bound validation.
    IF v_provider IS NULL OR v_provider = '' THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_PROVIDER';
    END IF;
    IF v_subject IS NULL OR v_subject = '' THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_PROVIDER_SUBJECT';
    END IF;
    IF v_sid IS NULL OR v_sid = '' THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_PROVIDER_SESSION_ID';
    END IF;
    IF p_authenticated_at IS NULL OR NOT pg_catalog.isfinite(p_authenticated_at) THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTHENTICATED_AT';
    END IF;
    IF p_max_lifetime_seconds IS NULL OR p_max_lifetime_seconds <= 0 OR p_max_lifetime_seconds > 604800 THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_MAX_LIFETIME_SECONDS';
    END IF;

    -- Lock user row FIRST to serialize with concurrent revoke_all_user_sessions() (FC-02).
    SELECT u.id, u.status, u.email_verified, u.session_revoked_after
      INTO v_user_id, v_user_status, v_email_verified, v_revoked_after
      FROM public.users AS u
     WHERE u.auth_provider = v_provider
       AND u.provider_subject = v_subject
     FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'USER_NOT_FOUND';
    END IF;

    -- SD-R02: Capture actual wall-clock time AFTER acquiring user-row lock.
    v_now := pg_catalog.clock_timestamp();

    IF p_authenticated_at > v_now + interval '30 seconds' THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'FUTURE_AUTHENTICATED_AT';
    END IF;

    IF v_user_status <> 'active' OR NOT v_email_verified THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'USER_NOT_ACTIVE';
    END IF;

    IF v_revoked_after IS NOT NULL AND p_authenticated_at <= v_revoked_after THEN
        RETURN QUERY SELECT NULL::uuid, v_user_id, 'revoked'::text, p_authenticated_at, NULL::timestamptz, 'revoked_by_cutoff'::text;
        RETURN;
    END IF;

    v_expires_at := p_authenticated_at + pg_catalog.make_interval(secs => p_max_lifetime_seconds);
    IF v_expires_at <= v_now THEN
        RETURN QUERY SELECT NULL::uuid, v_user_id, 'expired'::text, p_authenticated_at, v_expires_at, 'expired_at_registration'::text;
        RETURN;
    END IF;

    -- SD-R05: Atomic insert with conflict-safe ownership & state revalidation (never transfers ownership).
    INSERT INTO public.auth_sessions (
        user_id, auth_provider, provider_session_id, status,
        authenticated_at, expires_at, created_at, last_seen_at
    )
    VALUES (
        v_user_id, v_provider, v_sid, 'active',
        p_authenticated_at, v_expires_at, v_now, v_now
    )
    ON CONFLICT ON CONSTRAINT uq_auth_sessions_provider_sid DO NOTHING
    RETURNING id INTO v_inserted_id;

    IF v_inserted_id IS NOT NULL THEN
        RETURN QUERY SELECT v_inserted_id, v_user_id, 'active'::text, p_authenticated_at, v_expires_at, 'created'::text;
        RETURN;
    END IF;

    -- Existing row found (or lost concurrent insert race): lock & revalidate ownership.
    SELECT s.*
      INTO v_existing
      FROM public.auth_sessions AS s
     WHERE s.auth_provider = v_provider
       AND s.provider_session_id = v_sid
     FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = '40001', MESSAGE = 'SESSION_CONFLICT_RETRY';
    END IF;

    IF v_existing.user_id <> v_user_id THEN
        RAISE EXCEPTION USING ERRCODE = '23505', MESSAGE = 'SESSION_OWNERSHIP_CONFLICT';
    END IF;

    -- SD-R03: Reject inconsistent original authenticated_at evidence (immutable canonical timestamptz).
    IF v_existing.authenticated_at <> p_authenticated_at THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'SESSION_AUTH_TIME_MISMATCH';
    END IF;

    v_now := pg_catalog.clock_timestamp();

    IF v_existing.status = 'revoked' OR v_existing.revoked_at IS NOT NULL THEN
        RETURN QUERY SELECT v_existing.id, v_existing.user_id, 'revoked'::text,
                            v_existing.authenticated_at, v_existing.expires_at, 'revoked'::text;
        RETURN;
    END IF;

    IF v_existing.status = 'expired' OR v_existing.expires_at <= v_now THEN
        IF v_existing.status = 'active' THEN
            UPDATE public.auth_sessions
               SET status = 'expired',
                   last_seen_at = v_now
             WHERE id = v_existing.id
               AND status = 'active';
        END IF;
        RETURN QUERY SELECT v_existing.id, v_existing.user_id, 'expired'::text,
                            v_existing.authenticated_at, v_existing.expires_at, 'expired'::text;
        RETURN;
    END IF;

    -- Active & consistent: never extend authenticated_at or expires_at on refresh.
    UPDATE public.auth_sessions
       SET last_seen_at = v_now
     WHERE id = v_existing.id;

    RETURN QUERY SELECT v_existing.id, v_existing.user_id, 'active'::text,
                        v_existing.authenticated_at, v_existing.expires_at, 'existing_active'::text;
END;
$$;

REVOKE ALL ON FUNCTION public.register_auth_session(text, text, text, timestamptz, integer)
    FROM PUBLIC, agentcloud_auth_sync;
GRANT EXECUTE ON FUNCTION public.register_auth_session(text, text, text, timestamptz, integer)
    TO agentcloud_app;
ALTER FUNCTION public.register_auth_session(text, text, text, timestamptz, integer)
    OWNER TO agentcloud_security_definer;

-- ============================================================================
-- B. public.resolve_active_session(...)
-- ============================================================================
CREATE FUNCTION public.resolve_active_session(
    p_auth_provider text,
    p_provider_subject text,
    p_provider_session_id text
)
RETURNS TABLE (
    session_id uuid,
    user_id uuid,
    user_status text,
    email_verified boolean,
    session_status text,
    authenticated_at timestamptz,
    expires_at timestamptz,
    session_revoked_after timestamptz
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_provider text := pg_catalog.btrim(p_auth_provider);
    v_subject text := pg_catalog.btrim(p_provider_subject);
    v_sid text := pg_catalog.btrim(p_provider_session_id);
    v_now timestamptz;
    v_rec record;
BEGIN
    IF v_provider IS NULL OR v_provider = ''
       OR v_subject IS NULL OR v_subject = ''
       OR v_sid IS NULL OR v_sid = '' THEN
        RETURN;
    END IF;

    SELECT s.id AS session_id,
           s.user_id,
           u.status AS user_status,
           u.email_verified,
           s.status AS session_status,
           s.authenticated_at,
           s.expires_at,
           u.session_revoked_after
      INTO v_rec
      FROM public.auth_sessions AS s
      JOIN public.users AS u ON u.id = s.user_id
     WHERE s.auth_provider = v_provider
       AND u.auth_provider = v_provider
       AND u.provider_subject = v_subject
       AND s.provider_session_id = v_sid;

    IF NOT FOUND THEN
        RETURN;
    END IF;

    v_now := pg_catalog.clock_timestamp();

    IF v_rec.session_status = 'active' AND v_rec.expires_at <= v_now THEN
        UPDATE public.auth_sessions
           SET status = 'expired',
               last_seen_at = v_now
         WHERE id = v_rec.session_id
           AND status = 'active';
        v_rec.session_status := 'expired';
    END IF;

    RETURN QUERY SELECT
        v_rec.session_id,
        v_rec.user_id,
        v_rec.user_status,
        v_rec.email_verified,
        v_rec.session_status,
        v_rec.authenticated_at,
        v_rec.expires_at,
        v_rec.session_revoked_after;
END;
$$;

REVOKE ALL ON FUNCTION public.resolve_active_session(text, text, text)
    FROM PUBLIC, agentcloud_auth_sync;
GRANT EXECUTE ON FUNCTION public.resolve_active_session(text, text, text)
    TO agentcloud_app;
ALTER FUNCTION public.resolve_active_session(text, text, text)
    OWNER TO agentcloud_security_definer;

-- ============================================================================
-- C. public.revoke_auth_session(...)  (SD-R07 explicit outcomes)
-- ============================================================================
CREATE FUNCTION public.revoke_auth_session(
    p_auth_provider text,
    p_provider_subject text,
    p_provider_session_id text,
    p_reason text DEFAULT 'user_logout'
)
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_provider text := pg_catalog.btrim(p_auth_provider);
    v_subject text := pg_catalog.btrim(p_provider_subject);
    v_sid text := pg_catalog.btrim(p_provider_session_id);
    v_reason text := pg_catalog.left(COALESCE(NULLIF(pg_catalog.btrim(p_reason), ''), 'user_logout'), 64);
    v_existing public.auth_sessions%ROWTYPE;
    v_now timestamptz;
BEGIN
    IF v_provider IS NULL OR v_provider = '' THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_PROVIDER';
    END IF;
    IF v_subject IS NULL OR v_subject = '' THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_PROVIDER_SUBJECT';
    END IF;
    IF v_sid IS NULL OR v_sid = '' THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_PROVIDER_SESSION_ID';
    END IF;

    SELECT s.*
      INTO v_existing
      FROM public.auth_sessions AS s
      JOIN public.users AS u ON u.id = s.user_id
     WHERE s.auth_provider = v_provider
       AND u.auth_provider = v_provider
       AND u.provider_subject = v_subject
       AND s.provider_session_id = v_sid
     FOR UPDATE OF s;

    IF NOT FOUND THEN
        RETURN 'not_found';
    END IF;

    -- Preserve original revoked_at timestamp (idempotent).
    IF v_existing.status = 'revoked' THEN
        RETURN 'already_revoked';
    END IF;

    v_now := pg_catalog.clock_timestamp();

    -- SD-R07: Expired sessions remain terminal 'expired' (never overwritten to 'revoked').
    IF v_existing.status = 'expired' OR v_existing.expires_at <= v_now THEN
        IF v_existing.status = 'active' THEN
            UPDATE public.auth_sessions
               SET status = 'expired',
                   last_seen_at = v_now
             WHERE id = v_existing.id
               AND status = 'active';
        END IF;
        RETURN 'already_expired';
    END IF;

    UPDATE public.auth_sessions
       SET status = 'revoked',
           revoked_at = v_now,
           revocation_reason = v_reason,
           last_seen_at = v_now
     WHERE id = v_existing.id
       AND status = 'active';

    RETURN 'revoked';
END;
$$;

REVOKE ALL ON FUNCTION public.revoke_auth_session(text, text, text, text)
    FROM PUBLIC, agentcloud_auth_sync;
GRANT EXECUTE ON FUNCTION public.revoke_auth_session(text, text, text, text)
    TO agentcloud_app;
ALTER FUNCTION public.revoke_auth_session(text, text, text, text)
    OWNER TO agentcloud_security_definer;

-- ============================================================================
-- D. public.revoke_all_user_sessions(...)  (SD-03 / SD-04 / SD-R02 / SD-R07)
-- ============================================================================
CREATE FUNCTION public.revoke_all_user_sessions(
    p_auth_provider text,
    p_provider_subject text,
    p_reason text DEFAULT 'user_logout_all'
)
RETURNS integer
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_provider text := pg_catalog.btrim(p_auth_provider);
    v_subject text := pg_catalog.btrim(p_provider_subject);
    v_reason text := pg_catalog.left(COALESCE(NULLIF(pg_catalog.btrim(p_reason), ''), 'user_logout_all'), 64);
    v_user_id uuid;
    v_cutoff timestamptz;
    v_revoked_count integer;
BEGIN
    IF v_provider IS NULL OR v_provider = '' THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_PROVIDER';
    END IF;
    IF v_subject IS NULL OR v_subject = '' THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_PROVIDER_SUBJECT';
    END IF;

    -- Lock user row FIRST to serialize with concurrent register_auth_session() (FC-02).
    SELECT u.id
      INTO v_user_id
      FROM public.users AS u
     WHERE u.auth_provider = v_provider
       AND u.provider_subject = v_subject
     FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'USER_NOT_FOUND';
    END IF;

    -- SD-R02: Capture actual wall-clock time AFTER acquiring user-row lock.
    v_cutoff := pg_catalog.clock_timestamp();

    -- SD-03: Monotonic cutoff update (never moves backwards).
    UPDATE public.users
       SET session_revoked_after = GREATEST(COALESCE(session_revoked_after, v_cutoff), v_cutoff),
           updated_at = v_cutoff
     WHERE id = v_user_id;

    -- SD-R07: Transition already-elapsed active sessions to terminal 'expired' (not counted as revoked).
    UPDATE public.auth_sessions
       SET status = 'expired',
           last_seen_at = v_cutoff
     WHERE user_id = v_user_id
       AND status = 'active'
       AND expires_at <= v_cutoff;

    -- SD-04: Revoke remaining unexpired active sessions and return exact count.
    UPDATE public.auth_sessions
       SET status = 'revoked',
           revoked_at = v_cutoff,
           revocation_reason = v_reason,
           last_seen_at = v_cutoff
     WHERE user_id = v_user_id
       AND status = 'active'
       AND expires_at > v_cutoff;

    GET DIAGNOSTICS v_revoked_count = ROW_COUNT;
    RETURN v_revoked_count;
END;
$$;

REVOKE ALL ON FUNCTION public.revoke_all_user_sessions(text, text, text)
    FROM PUBLIC, agentcloud_auth_sync;
GRANT EXECUTE ON FUNCTION public.revoke_all_user_sessions(text, text, text)
    TO agentcloud_app;
ALTER FUNCTION public.revoke_all_user_sessions(text, text, text)
    OWNER TO agentcloud_security_definer;
```

---

## 5. Additional Mandatory Python & Operational Invariants

1. **Same-Session Role Check (`FC-C01` pattern):** `sessions.py` verifies `current_user == session_user == 'agentcloud_app'`, `NOT rolsuper`, `NOT rolbypassrls`, zero direct `SELECT`/`INSERT`/`UPDATE`/`DELETE` on `public.auth_sessions` (`SD-R08`), and `EXECUTE` on all 4 functions on the **exact same `Session`, connection, and transaction**.
2. **Non-Blocking Execution (`IC-03`):** All SQLAlchemy calls execute via `await anyio.to_thread.run_sync(...)`.
3. **Canonical Timestamp Representation (`SD-R03`):** Normalize `session_created_at` to integer-second UTC `timestamptz` matching JWT `iat`/`session_created_at` claims so comparisons against stored `authenticated_at` are exact and deterministic.
4. **Raw Token Prohibition:** Zero access/refresh tokens or hashes persisted in `auth_sessions`, retry queues, or logs.
5. **Tombstone Retention (`SD-05` / `SD-R06`):** No automatic purge; `ON DELETE RESTRICT` blocks physical user deletion while tombstones exist.
