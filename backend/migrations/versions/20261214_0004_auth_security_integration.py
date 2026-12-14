"""Add strict record_auth_audit_event() and atomic session-authorized revoke_all_user_sessions().

Revision ID: 20261214_0004
Revises: 20261214_0003
Create Date: 2026-12-14
"""

from alembic import op

revision = "20261214_0004"
down_revision = "20261214_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Temporarily grant CREATE on public to agentcloud_security_definer for ALTER FUNCTION OWNER TO.
    op.execute("GRANT CREATE ON SCHEMA public TO agentcloud_security_definer")

    # E-01: Restricted SECURITY DEFINER auth audit writer with explicit event-name & metadata allowlist.
    op.execute(
        """
        CREATE FUNCTION public.record_auth_audit_event(
            p_actor_user_id uuid,
            p_actor_type text,
            p_event_type text,
            p_target_type text,
            p_target_id uuid,
            p_outcome text,
            p_metadata_sanitized jsonb DEFAULT '{}'::jsonb
        )
        RETURNS uuid
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public, pg_temp
        AS $$
        DECLARE
            v_actor_type text := pg_catalog.btrim(p_actor_type);
            v_event_type text := pg_catalog.btrim(p_event_type);
            v_outcome text := pg_catalog.btrim(p_outcome);
            v_target_type text := NULLIF(pg_catalog.btrim(COALESCE(p_target_type, '')), '');
            v_meta jsonb := COALESCE(p_metadata_sanitized, '{}'::jsonb);
            v_key text;
            v_audit_id uuid;
        BEGIN
            -- Explicit allowlist of permitted authentication event names (NOT prefix-only).
            IF v_event_type IS NULL OR v_event_type NOT IN (
                'auth.identity.synced',
                'auth.identity.conflict',
                'auth.identity.disabled',
                'auth.session.created',
                'auth.session.reused',
                'auth.session.denied',
                'auth.logout.succeeded',
                'auth.logout_all.succeeded',
                'auth.provider.failure'
            ) THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_EVENT_TYPE';
            END IF;

            IF v_outcome IS NULL OR v_outcome NOT IN ('success', 'denied', 'failure') THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_OUTCOME';
            END IF;

            IF v_actor_type IS NULL OR v_actor_type NOT IN ('user', 'system') THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_ACTOR_TYPE';
            END IF;

            -- Event/actor consistency: 'user' requires actor_user_id; 'system' requires NULL actor_user_id.
            IF v_actor_type = 'user' AND p_actor_user_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'AUTH_AUDIT_ACTOR_USER_REQUIRED';
            END IF;
            IF v_actor_type = 'system' AND p_actor_user_id IS NOT NULL THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'AUTH_AUDIT_SYSTEM_ACTOR_FORBIDS_USER_ID';
            END IF;

            -- Strict target_type allowlist when supplied.
            IF v_target_type IS NOT NULL AND v_target_type NOT IN ('user', 'auth_session', 'provider') THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_TARGET_TYPE';
            END IF;

            -- Metadata must be a bounded JSON object with strictly allowlisted keys only.
            IF pg_catalog.jsonb_typeof(v_meta) <> 'object' THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_METADATA_TYPE';
            END IF;
            IF pg_catalog.octet_length(v_meta::text) > 1024 THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'AUTH_AUDIT_METADATA_TOO_LARGE';
            END IF;

            FOR v_key IN SELECT pg_catalog.jsonb_object_keys(v_meta) LOOP
                IF v_key NOT IN (
                    'provider',
                    'reason_code',
                    'revoked_count',
                    'provider_revoked',
                    'session_outcome',
                    'error_category',
                    'http_status'
                ) THEN
                    RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_METADATA_KEY';
                END IF;
            END LOOP;

            v_audit_id := pg_catalog.gen_random_uuid();

            -- Reuse existing agentcloud_security_definer INSERT grant + audit_events_definer_insert RLS policy.
            -- Generate id explicitly so zero SELECT privilege is required on audit_events.
            INSERT INTO public.audit_events (
                id,
                workspace_id,
                actor_user_id,
                actor_type,
                event_type,
                target_type,
                target_id,
                outcome,
                metadata_sanitized
            )
            VALUES (
                v_audit_id,
                NULL,
                p_actor_user_id,
                v_actor_type,
                v_event_type,
                v_target_type,
                p_target_id,
                v_outcome,
                v_meta
            );

            RETURN v_audit_id;
        END;
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.record_auth_audit_event(uuid, text, text, text, uuid, text, jsonb) "
        "FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.record_auth_audit_event(uuid, text, text, text, uuid, text, jsonb) "
        "TO agentcloud_app"
    )
    op.execute(
        "ALTER FUNCTION public.record_auth_audit_event(uuid, text, text, text, uuid, text, jsonb) "
        "OWNER TO agentcloud_security_definer"
    )

    # E-02: Remove legacy unguarded 3-arg revoke_all_user_sessions() overload.
    op.execute("DROP FUNCTION IF EXISTS public.revoke_all_user_sessions(text, text, text)")

    # E-02: Replace with atomic, session-authorized 5-arg revoke_all_user_sessions().
    op.execute(
        """
        CREATE FUNCTION public.revoke_all_user_sessions(
            p_auth_provider text,
            p_provider_subject text,
            p_provider_session_id text,
            p_authenticated_at timestamptz,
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
            v_sid text := pg_catalog.btrim(p_provider_session_id);
            v_reason text := pg_catalog.left(COALESCE(NULLIF(pg_catalog.btrim(p_reason), ''), 'user_logout_all'), 64);
            v_user_id uuid;
            v_user_status text;
            v_email_verified boolean;
            v_revoked_after timestamptz;
            v_existing public.auth_sessions%ROWTYPE;
            v_cutoff timestamptz;
            v_revoked_count integer;
        BEGIN
            -- 1. Validate inputs fail-closed.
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

            -- 2. Resolve and lock corresponding user row first (consistent lock order with register/logout).
            SELECT u.id, u.status, u.email_verified, u.session_revoked_after
              INTO v_user_id, v_user_status, v_email_verified, v_revoked_after
              FROM public.users AS u
             WHERE u.auth_provider = v_provider
               AND u.provider_subject = v_subject
             FOR UPDATE;

            IF NOT FOUND THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'USER_NOT_FOUND';
            END IF;

            -- 3. Verify active account status and authoritative email verification.
            IF v_user_status <> 'active' OR NOT v_email_verified THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'USER_NOT_ACTIVE';
            END IF;

            -- 4. Resolve and lock the initiating session row.
            SELECT s.*
              INTO v_existing
              FROM public.auth_sessions AS s
             WHERE s.auth_provider = v_provider
               AND s.provider_session_id = v_sid
             FOR UPDATE;

            IF NOT FOUND THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'SESSION_NOT_FOUND';
            END IF;

            -- 5. Capture actual wall-clock time AFTER acquiring all required locks.
            v_cutoff := pg_catalog.clock_timestamp();

            -- 6. Verify initiating session ownership.
            IF v_existing.user_id <> v_user_id THEN
                RAISE EXCEPTION USING ERRCODE = '23505', MESSAGE = 'SESSION_OWNERSHIP_CONFLICT';
            END IF;

            -- 7. Verify original authentication timestamp consistency.
            IF v_existing.authenticated_at <> p_authenticated_at THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'SESSION_AUTH_TIME_MISMATCH';
            END IF;

            -- 8. Verify initiating session remains active and unexpired.
            IF v_existing.status = 'revoked' OR v_existing.revoked_at IS NOT NULL THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'SESSION_NOT_ACTIVE';
            END IF;
            IF v_existing.status = 'expired' OR v_existing.expires_at <= v_cutoff THEN
                IF v_existing.status = 'active' THEN
                    UPDATE public.auth_sessions AS s
                       SET status = 'expired',
                           last_seen_at = v_cutoff
                     WHERE s.id = v_existing.id
                       AND s.status = 'active';
                END IF;
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'SESSION_EXPIRED';
            END IF;
            IF v_existing.status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'SESSION_NOT_ACTIVE';
            END IF;

            -- 9. Verify initiating session is not invalidated by existing user revocation cutoff.
            IF v_revoked_after IS NOT NULL AND v_existing.authenticated_at <= v_revoked_after THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'SESSION_REVOKED_BY_CUTOFF';
            END IF;

            -- 10. Atomically advance monotonic logout-all cutoff.
            UPDATE public.users AS u
               SET session_revoked_after = GREATEST(COALESCE(u.session_revoked_after, v_cutoff), v_cutoff),
                   updated_at = v_cutoff
             WHERE u.id = v_user_id;

            -- 11. Expire elapsed active sessions (not counted) & revoke remaining active sessions.
            UPDATE public.auth_sessions AS s
               SET status = 'expired',
                   last_seen_at = v_cutoff
             WHERE s.user_id = v_user_id
               AND s.status = 'active'
               AND s.expires_at <= v_cutoff;

            UPDATE public.auth_sessions AS s
               SET status = 'revoked',
                   revoked_at = v_cutoff,
                   revocation_reason = v_reason,
                   last_seen_at = v_cutoff
             WHERE s.user_id = v_user_id
               AND s.status = 'active'
               AND s.expires_at > v_cutoff;

            GET DIAGNOSTICS v_revoked_count = ROW_COUNT;
            RETURN v_revoked_count;
        END;
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.revoke_all_user_sessions(text, text, text, timestamptz, text) "
        "FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.revoke_all_user_sessions(text, text, text, timestamptz, text) "
        "TO agentcloud_app"
    )
    op.execute(
        "ALTER FUNCTION public.revoke_all_user_sessions(text, text, text, timestamptz, text) "
        "OWNER TO agentcloud_security_definer"
    )

    op.execute("REVOKE CREATE ON SCHEMA public FROM agentcloud_security_definer")


def downgrade() -> None:
    # Preserves all existing audit_events, auth_sessions, and users.session_revoked_after rows.
    # WARNING: Restoring the legacy 3-arg logout-all requires keeping auth routes disabled.
    op.execute("GRANT CREATE ON SCHEMA public TO agentcloud_security_definer")
    op.execute(
        "DROP FUNCTION IF EXISTS public.revoke_all_user_sessions(text, text, text, timestamptz, text)"
    )
    op.execute(
        "DROP FUNCTION IF EXISTS public.record_auth_audit_event(uuid, text, text, text, uuid, text, jsonb)"
    )
    op.execute(
        """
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

            SELECT u.id INTO v_user_id
              FROM public.users AS u
             WHERE u.auth_provider = v_provider AND u.provider_subject = v_subject
             FOR UPDATE;
            IF NOT FOUND THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'USER_NOT_FOUND';
            END IF;

            v_cutoff := pg_catalog.clock_timestamp();
            UPDATE public.users AS u
               SET session_revoked_after = GREATEST(COALESCE(u.session_revoked_after, v_cutoff), v_cutoff),
                   updated_at = v_cutoff
             WHERE u.id = v_user_id;

            UPDATE public.auth_sessions AS s
               SET status = 'expired', last_seen_at = v_cutoff
             WHERE s.user_id = v_user_id AND s.status = 'active' AND s.expires_at <= v_cutoff;

            UPDATE public.auth_sessions AS s
               SET status = 'revoked', revoked_at = v_cutoff, revocation_reason = v_reason, last_seen_at = v_cutoff
             WHERE s.user_id = v_user_id AND s.status = 'active' AND s.expires_at > v_cutoff;

            GET DIAGNOSTICS v_revoked_count = ROW_COUNT;
            RETURN v_revoked_count;
        END;
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.revoke_all_user_sessions(text, text, text) FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.revoke_all_user_sessions(text, text, text) TO agentcloud_app"
    )
    op.execute(
        "ALTER FUNCTION public.revoke_all_user_sessions(text, text, text) OWNER TO agentcloud_security_definer"
    )
    op.execute("REVOKE CREATE ON SCHEMA public FROM agentcloud_security_definer")
