# Phase 3B.2D Session Security and Privilege Design

**Status:** **Stage 1 Proposal — NOT Implemented**  
**Date:** 14 December 2026

---

## 1. Role Separation & Function Ownership Matrix

**Decision:** All four session-lifecycle `SECURITY DEFINER` functions are owned by `agentcloud_security_definer` (`NOLOGIN`, `SET search_path = pg_catalog, public, pg_temp`, schema-qualified references), with `PUBLIC` and `agentcloud_auth_sync` **explicitly revoked**.

| Function | Owner | `EXECUTE` Granted To | `EXECUTE` Denied To | Rationale |
|---|---|---|---|---|
| `register_auth_session(...)` | `agentcloud_security_definer` | `agentcloud_app` | `PUBLIC`, `agentcloud_auth_sync` | Keeps `agentcloud_auth_sync` strictly scoped to `upsert_identity_user()` (`SR-07`); no privilege expansion on `auth_sync`. |
| `resolve_active_session(...)` | `agentcloud_security_definer` | `agentcloud_app` | `PUBLIC`, `agentcloud_auth_sync` | Solves RLS bootstrap circularity (`AR-04`) returning status metadata only. |
| `revoke_auth_session(...)` | `agentcloud_security_definer` | `agentcloud_app` | `PUBLIC`, `agentcloud_auth_sync` | Scoped to caller-bound `(provider, subject, session_id)` on logout. |
| `revoke_all_user_sessions(...)` | `agentcloud_security_definer` | `agentcloud_app` | `PUBLIC`, `agentcloud_auth_sync` | Scoped to caller-bound `(provider, subject)` on logout-all. |

**Why NOT `agentcloud_auth_sync`?** Per `04_Identity_Synchronisation_and_RLS_Design.md §1, §4`: `agentcloud_auth_sync` must have a single responsibility (`upsert_identity_user()`). Granting session management to `agentcloud_app` via narrow `SECURITY DEFINER` functions keeps zero direct session-table writes on `agentcloud_app` while avoiding a second DB connection pool on every authenticated request.

---

## 2. Exact Proposed `SECURITY DEFINER` Function Contracts

### A. `public.register_auth_session(...)`
```sql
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
-- 1. Reject blank provider / subject / session_id or NULL p_authenticated_at.
-- 2. Reject p_max_lifetime_seconds <= 0 or > 604800 (7-day hard cap).
-- 3. Reject p_authenticated_at > pg_catalog.now() + interval '30 seconds'.
-- 4. Lock user row: SELECT id, status, email_verified, session_revoked_after
--      INTO ... FROM public.users
--     WHERE auth_provider = v_provider AND provider_subject = v_subject
--     FOR UPDATE;
--    - Not found -> RAISE EXCEPTION 'USER_NOT_FOUND'
--    - status <> 'active' OR NOT email_verified -> RAISE EXCEPTION 'USER_NOT_ACTIVE'
--    - session_revoked_after IS NOT NULL AND p_authenticated_at <= session_revoked_after
--        -> RETURN outcome='revoked_by_cutoff' (fail closed, NO insert)
-- 5. Compute v_expires_at := p_authenticated_at + make_interval(secs => p_max_lifetime_seconds).
--    If v_expires_at <= pg_catalog.now() -> RETURN outcome='expired_at_registration'.
-- 6. Look up existing row in public.auth_sessions WHERE (auth_provider, provider_session_id)
--    FOR UPDATE:
--    - Exists and user_id <> v_user_id -> RAISE EXCEPTION 'SESSION_OWNERSHIP_CONFLICT'
--    - Exists and status = 'revoked' OR revoked_at IS NOT NULL -> RETURN outcome='revoked'
--    - Exists and status = 'expired' OR expires_at <= pg_catalog.now() ->
--        UPDATE status='expired', last_seen_at=now() WHERE id=v_id AND status='active';
--        RETURN outcome='expired'
--    - Exists and status = 'active' ->
--        -- Immutable authenticated_at & expires_at (never extended on refresh!)
--        UPDATE last_seen_at = pg_catalog.now() WHERE id = v_id;
--        RETURN outcome='existing_active'
-- 7. Not exists -> INSERT new active row (immutable authenticated_at, expires_at);
--    RETURN outcome='created'.
$$;
```

### B. `public.resolve_active_session(...)`
```sql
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
-- 1. Reject blank inputs (return empty set -> fail closed 401).
-- 2. Join public.auth_sessions s JOIN public.users u ON u.id = s.user_id
--    WHERE s.auth_provider = v_provider
--      AND u.auth_provider = v_provider
--      AND u.provider_subject = v_subject
--      AND s.provider_session_id = v_sid.
-- 3. Lazily transition status='active' AND expires_at <= now() -> status='expired' (terminal).
-- 4. Return metadata row ONLY (no PII beyond IDs/statuses; never mutates revoked rows).
$$;
```
*Caller-side gate in Python:* Reject with `401` if empty, `session_status != 'active'`, `expires_at <= now()`, or `(session_revoked_after is not None and authenticated_at <= session_revoked_after)`. Reject with `403` if `user_status != 'active'` or `not email_verified`.

### C. `public.revoke_auth_session(...)`
```sql
CREATE FUNCTION public.revoke_auth_session(
    p_auth_provider text,
    p_provider_subject text,
    p_provider_session_id text,
    p_reason text DEFAULT 'user_logout'
)
RETURNS boolean
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
-- Ownership-bound update: only revokes row matching (provider, subject, session_id).
-- Idempotent: if already 'revoked', leaves original revoked_at intact and returns true.
-- Sets status='revoked', revoked_at=now(), revocation_reason=left(btrim(p_reason), 64).
$$;
```

### D. `public.revoke_all_user_sessions(...)`
```sql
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
-- 1. Lock user row: SELECT id FROM public.users
--      WHERE auth_provider = v_provider AND provider_subject = v_subject
--      FOR UPDATE; (serializes with concurrent register_auth_session!)
-- 2. Set v_cutoff := pg_catalog.now().
-- 3. UPDATE public.users
--       SET session_revoked_after = GREATEST(COALESCE(session_revoked_after, v_cutoff), v_cutoff),
--           updated_at = v_cutoff
--     WHERE id = v_user_id;
-- 4. UPDATE public.auth_sessions
--       SET status = 'revoked', revoked_at = v_cutoff,
--           revocation_reason = pg_catalog.left(pg_catalog.btrim(p_reason), 64)
--     WHERE user_id = v_user_id AND status = 'active';
-- 5. GET DIAGNOSTICS v_count = ROW_COUNT; RETURN v_count.
$$;
```

---

## 3. Mandatory Security Invariants Checklist

1. **Same-Session Role Check (`FC-C01` pattern):** `sessions.py` verifies `current_user == session_user == 'agentcloud_app'`, `NOT rolsuper`, `NOT rolbypassrls`, and zero direct `INSERT`/`UPDATE`/`DELETE` on `public.auth_sessions` on the **same `Session` & connection** before invoking any lifecycle function.
2. **Trusted Backend Boundary:** PostgreSQL does **not** verify JWT signatures; every Python orchestration function (`register_session_from_access_token`, `resolve_session_from_access_token`, `logout_session_from_access_token`, `logout_all_sessions_from_access_token`) **must** verify the bearer JWT via `AuthProvider.verify_access_token()` before any DB call.
3. **Restricted Exports (`FC-C02` pattern):** Low-level DB helpers are kept internal (not exported in `app.auth.__all__`).
4. **Tombstone Retention (`FC-01`):** No automatic deletion of `revoked`/`expired` rows based solely on local `expires_at`. Tombstones persist until provider session invalidation or max provider lifetime is independently confirmed.
5. **Raw Token Prohibition:** Never store access/refresh tokens, signatures, or raw `Authorization` headers in `auth_sessions`, retry queues, or logs.
6. **Non-Blocking Execution (`IC-03`):** All SQLAlchemy calls execute inside `await anyio.to_thread.run_sync(...)`.
7. **Concurrent Serialization (`FC-02`):** Both `register_auth_session()` and `revoke_all_user_sessions()` acquire `SELECT ... FOR UPDATE` on `public.users WHERE id = ...`, eliminating TOCTOU races between login/refresh and `logout-all`.

---

## 4. Decisions Requiring Founder Approval (Before Stage 2)

1. Confirm **`agentcloud_app`** (not `agentcloud_auth_sync`) as the sole `EXECUTE` grantee for the 4 session-lifecycle `SECURITY DEFINER` functions.
2. Confirm **`p_max_lifetime_seconds` hard cap of `604800` (7 days)** inside SQL.
3. Confirm **`users.session_revoked_after` monotonic `GREATEST()` update** on `logout-all`.
4. Confirm **`revoke_all_user_sessions()` returning integer count** of newly revoked active sessions (metadata only).
5. Confirm **no automatic tombstone purge job** in Phase 3B.2D (defer purge policy to post-live-Supabase review).
