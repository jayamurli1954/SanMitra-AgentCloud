"""Add auth_sessions tombstone table, users.session_revoked_after, and restricted session functions.

Revision ID: 20261214_0003
Revises: 20261211_0002
Create Date: 2026-12-14
"""

from alembic import op

revision = "20261214_0003"
down_revision = "20261211_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. User-level atomic logout-all revocation cutoff (AR-02 / FC-02 / SD-03).
    op.execute(
        """
        ALTER TABLE public.users
            ADD COLUMN session_revoked_after timestamptz NULL
        """
    )

    # 2. Provider session registry & tombstone table (IS-03 / ADR-014 / SD-R04 / SD-R06).
    op.execute(
        """
        CREATE TABLE public.auth_sessions (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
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
            CONSTRAINT ck_auth_sessions_max_lifetime
                CHECK (expires_at <= authenticated_at + interval '604800 seconds'),
            CONSTRAINT ck_auth_sessions_revoked_consistency
                CHECK (
                    (status = 'revoked' AND revoked_at IS NOT NULL)
                    OR (status IN ('active', 'expired') AND revoked_at IS NULL)
                ),
            CONSTRAINT uq_auth_sessions_provider_sid
                UNIQUE (auth_provider, provider_session_id)
        )
        """
    )

    op.execute(
        """
        CREATE INDEX ix_auth_sessions_user_status
            ON public.auth_sessions (user_id, status)
        """
    )
    op.execute(
        """
        CREATE INDEX ix_auth_sessions_expires_at
            ON public.auth_sessions (expires_at)
            WHERE status = 'active'
        """
    )

    # Default-deny privileges on auth_sessions (SD-R08: zero direct access for agentcloud_app or auth_sync).
    op.execute(
        """
        REVOKE ALL ON TABLE public.auth_sessions
            FROM PUBLIC, agentcloud_app, agentcloud_auth_sync, agentcloud_security_definer
        """
    )
    op.execute(
        """
        GRANT SELECT, INSERT, UPDATE ON TABLE public.auth_sessions
            TO agentcloud_security_definer
        """
    )

    op.execute("ALTER TABLE public.auth_sessions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.auth_sessions FORCE ROW LEVEL SECURITY")

    op.execute(
        """
        CREATE POLICY auth_sessions_definer_all ON public.auth_sessions
            FOR ALL TO agentcloud_security_definer
            USING (true)
            WITH CHECK (true)
        """
    )
    op.execute(
        """
        CREATE POLICY auth_sessions_migrator_all ON public.auth_sessions
            FOR ALL TO agentcloud_migrator
            USING (true)
            WITH CHECK (true)
        """
    )

    # Temporarily grant CREATE on public to agentcloud_security_definer for ALTER FUNCTION OWNER TO,
    # revoked immediately after all four ownership transfers complete.
    op.execute("GRANT CREATE ON SCHEMA public TO agentcloud_security_definer")

    # A. public.register_auth_session(...)
    op.execute(
        """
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

            -- Lock user row first to serialize with revoke_all_user_sessions() and pre-registration revoke.
            SELECT u.id, u.status, u.email_verified, u.session_revoked_after
              INTO v_user_id, v_user_status, v_email_verified, v_revoked_after
              FROM public.users AS u
             WHERE u.auth_provider = v_provider
               AND u.provider_subject = v_subject
             FOR UPDATE;

            IF NOT FOUND THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'USER_NOT_FOUND';
            END IF;

            -- SD-R02 / D-IMP03: Actual wall-clock time captured AFTER lock acquisition.
            v_now := pg_catalog.clock_timestamp();

            IF p_authenticated_at > v_now + interval '30 seconds' THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'FUTURE_AUTHENTICATED_AT';
            END IF;

            IF v_user_status <> 'active' OR NOT v_email_verified THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'USER_NOT_ACTIVE';
            END IF;

            IF v_revoked_after IS NOT NULL AND p_authenticated_at <= v_revoked_after THEN
                RETURN QUERY SELECT
                    NULL::uuid, v_user_id, 'revoked'::text,
                    p_authenticated_at, NULL::timestamptz, 'revoked_by_cutoff'::text;
                RETURN;
            END IF;

            v_expires_at := p_authenticated_at + pg_catalog.make_interval(secs => p_max_lifetime_seconds);
            IF v_expires_at <= v_now THEN
                RETURN QUERY SELECT
                    NULL::uuid, v_user_id, 'expired'::text,
                    p_authenticated_at, v_expires_at, 'expired_at_registration'::text;
                RETURN;
            END IF;

            -- SD-R05: Conflict-safe insert; never transfers ownership.
            INSERT INTO public.auth_sessions AS s (
                user_id, auth_provider, provider_session_id, status,
                authenticated_at, expires_at, created_at, last_seen_at
            )
            VALUES (
                v_user_id, v_provider, v_sid, 'active',
                p_authenticated_at, v_expires_at, v_now, v_now
            )
            ON CONFLICT ON CONSTRAINT uq_auth_sessions_provider_sid DO NOTHING
            RETURNING s.id INTO v_inserted_id;

            IF v_inserted_id IS NOT NULL THEN
                RETURN QUERY SELECT
                    v_inserted_id, v_user_id, 'active'::text,
                    p_authenticated_at, v_expires_at, 'created'::text;
                RETURN;
            END IF;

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

            -- D-IMP01: Terminal revoked tombstone ALWAYS blocks reactivation even if pre-registered without auth time.
            IF v_existing.status = 'revoked' OR v_existing.revoked_at IS NOT NULL THEN
                RETURN QUERY SELECT
                    v_existing.id, v_existing.user_id, 'revoked'::text,
                    v_existing.authenticated_at, v_existing.expires_at, 'revoked'::text;
                RETURN;
            END IF;

            -- SD-R03: Reject inconsistent original authenticated_at evidence on existing non-revoked session.
            IF v_existing.authenticated_at <> p_authenticated_at THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'SESSION_AUTH_TIME_MISMATCH';
            END IF;

            v_now := pg_catalog.clock_timestamp();

            IF v_existing.status = 'expired' OR v_existing.expires_at <= v_now THEN
                IF v_existing.status = 'active' THEN
                    UPDATE public.auth_sessions AS s
                       SET status = 'expired',
                           last_seen_at = v_now
                     WHERE s.id = v_existing.id
                       AND s.status = 'active';
                END IF;
                RETURN QUERY SELECT
                    v_existing.id, v_existing.user_id, 'expired'::text,
                    v_existing.authenticated_at, v_existing.expires_at, 'expired'::text;
                RETURN;
            END IF;

            UPDATE public.auth_sessions AS s
               SET last_seen_at = v_now
             WHERE s.id = v_existing.id;

            RETURN QUERY SELECT
                v_existing.id, v_existing.user_id, 'active'::text,
                v_existing.authenticated_at, v_existing.expires_at, 'existing_active'::text;
        END;
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.register_auth_session(text, text, text, timestamptz, integer) FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.register_auth_session(text, text, text, timestamptz, integer) TO agentcloud_app"
    )
    op.execute(
        "ALTER FUNCTION public.register_auth_session(text, text, text, timestamptz, integer) OWNER TO agentcloud_security_definer"
    )

    # B. public.resolve_active_session(...) (D-IMP02: lock-consistent read with FOR UPDATE OF s, FOR SHARE OF u)
    op.execute(
        """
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
            v_session_id uuid;
            v_user_id uuid;
            v_user_status text;
            v_email_verified boolean;
            v_session_status text;
            v_auth_at timestamptz;
            v_expires_at timestamptz;
            v_revoked_after timestamptz;
        BEGIN
            IF v_provider IS NULL OR v_provider = ''
               OR v_subject IS NULL OR v_subject = ''
               OR v_sid IS NULL OR v_sid = '' THEN
                RETURN;
            END IF;

            SELECT s.id,
                   s.user_id,
                   u.status,
                   u.email_verified,
                   s.status,
                   s.authenticated_at,
                   s.expires_at,
                   u.session_revoked_after
              INTO v_session_id,
                   v_user_id,
                   v_user_status,
                   v_email_verified,
                   v_session_status,
                   v_auth_at,
                   v_expires_at,
                   v_revoked_after
              FROM public.auth_sessions AS s
              JOIN public.users AS u ON u.id = s.user_id
             WHERE s.auth_provider = v_provider
               AND u.auth_provider = v_provider
               AND u.provider_subject = v_subject
               AND s.provider_session_id = v_sid
             FOR UPDATE OF s FOR SHARE OF u;

            IF NOT FOUND THEN
                RETURN;
            END IF;

            v_now := pg_catalog.clock_timestamp();

            IF v_session_status = 'active' AND v_expires_at <= v_now THEN
                UPDATE public.auth_sessions AS s
                   SET status = 'expired',
                       last_seen_at = v_now
                 WHERE s.id = v_session_id
                   AND s.status = 'active';
                v_session_status := 'expired';
            END IF;

            RETURN QUERY SELECT
                v_session_id,
                v_user_id,
                v_user_status,
                v_email_verified,
                v_session_status,
                v_auth_at,
                v_expires_at,
                v_revoked_after;
        END;
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.resolve_active_session(text, text, text) FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.resolve_active_session(text, text, text) TO agentcloud_app"
    )
    op.execute(
        "ALTER FUNCTION public.resolve_active_session(text, text, text) OWNER TO agentcloud_security_definer"
    )

    # C. public.revoke_auth_session(...) (SD-R07 explicit outcomes + D-IMP01 pre-registration tombstone)
    op.execute(
        """
        CREATE FUNCTION public.revoke_auth_session(
            p_auth_provider text,
            p_provider_subject text,
            p_provider_session_id text,
            p_reason text DEFAULT 'user_logout',
            p_authenticated_at timestamptz DEFAULT NULL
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
            v_user_id uuid;
            v_existing public.auth_sessions%ROWTYPE;
            v_now timestamptz;
            v_auth_at timestamptz;
            v_expires_at timestamptz;
            v_inserted_id uuid;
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
            IF p_authenticated_at IS NOT NULL AND NOT pg_catalog.isfinite(p_authenticated_at) THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTHENTICATED_AT';
            END IF;

            -- Lock user row first to maintain consistent lock ordering with register & logout-all.
            SELECT u.id
              INTO v_user_id
              FROM public.users AS u
             WHERE u.auth_provider = v_provider
               AND u.provider_subject = v_subject
             FOR UPDATE;

            IF NOT FOUND THEN
                RETURN 'not_found';
            END IF;

            SELECT s.*
              INTO v_existing
              FROM public.auth_sessions AS s
             WHERE s.auth_provider = v_provider
               AND s.provider_session_id = v_sid
             FOR UPDATE;

            IF FOUND THEN
                IF v_existing.user_id <> v_user_id THEN
                    RAISE EXCEPTION USING ERRCODE = '23505', MESSAGE = 'SESSION_OWNERSHIP_CONFLICT';
                END IF;

                IF v_existing.status = 'revoked' THEN
                    RETURN 'already_revoked';
                END IF;

                v_now := pg_catalog.clock_timestamp();

                IF v_existing.status = 'expired' OR v_existing.expires_at <= v_now THEN
                    IF v_existing.status = 'active' THEN
                        UPDATE public.auth_sessions AS s
                           SET status = 'expired',
                               last_seen_at = v_now
                         WHERE s.id = v_existing.id
                           AND s.status = 'active';
                    END IF;
                    RETURN 'already_expired';
                END IF;

                UPDATE public.auth_sessions AS s
                   SET status = 'revoked',
                       revoked_at = v_now,
                       revocation_reason = v_reason,
                       last_seen_at = v_now
                 WHERE s.id = v_existing.id
                   AND s.status = 'active';

                RETURN 'revoked';
            END IF;

            -- D-IMP01: Session not yet registered locally — insert terminal revoked tombstone immediately.
            v_now := pg_catalog.clock_timestamp();
            IF p_authenticated_at IS NOT NULL THEN
                IF p_authenticated_at > v_now + interval '30 seconds' THEN
                    RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'FUTURE_AUTHENTICATED_AT';
                END IF;
                v_auth_at := p_authenticated_at;
            ELSE
                v_auth_at := v_now;
            END IF;

            v_expires_at := v_auth_at + interval '604800 seconds';

            INSERT INTO public.auth_sessions AS s (
                user_id, auth_provider, provider_session_id, status,
                authenticated_at, expires_at, revoked_at, revocation_reason,
                created_at, last_seen_at
            )
            VALUES (
                v_user_id, v_provider, v_sid, 'revoked',
                v_auth_at, v_expires_at, v_now, v_reason,
                v_now, v_now
            )
            ON CONFLICT ON CONSTRAINT uq_auth_sessions_provider_sid DO NOTHING
            RETURNING s.id INTO v_inserted_id;

            IF v_inserted_id IS NOT NULL THEN
                RETURN 'revoked';
            END IF;

            -- Concurrent insert race: re-lock & validate ownership.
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
            IF v_existing.status = 'revoked' THEN
                RETURN 'already_revoked';
            END IF;
            IF v_existing.status = 'expired' OR v_existing.expires_at <= pg_catalog.clock_timestamp() THEN
                RETURN 'already_expired';
            END IF;

            UPDATE public.auth_sessions AS s
               SET status = 'revoked',
                   revoked_at = pg_catalog.clock_timestamp(),
                   revocation_reason = v_reason,
                   last_seen_at = pg_catalog.clock_timestamp()
             WHERE s.id = v_existing.id
               AND s.status = 'active';
            RETURN 'revoked';
        END;
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.revoke_auth_session(text, text, text, text, timestamptz) FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.revoke_auth_session(text, text, text, text, timestamptz) TO agentcloud_app"
    )
    op.execute(
        "ALTER FUNCTION public.revoke_auth_session(text, text, text, text, timestamptz) OWNER TO agentcloud_security_definer"
    )

    # D. public.revoke_all_user_sessions(...) (SD-03 / SD-04 / SD-R02 / SD-R07)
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

            SELECT u.id
              INTO v_user_id
              FROM public.users AS u
             WHERE u.auth_provider = v_provider
               AND u.provider_subject = v_subject
             FOR UPDATE;

            IF NOT FOUND THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'USER_NOT_FOUND';
            END IF;

            -- SD-R02 / D-IMP03: Actual wall-clock time captured AFTER acquiring user-row lock.
            v_cutoff := pg_catalog.clock_timestamp();

            UPDATE public.users AS u
               SET session_revoked_after = GREATEST(COALESCE(u.session_revoked_after, v_cutoff), v_cutoff),
                   updated_at = v_cutoff
             WHERE u.id = v_user_id;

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
        "REVOKE ALL ON FUNCTION public.revoke_all_user_sessions(text, text, text) FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.revoke_all_user_sessions(text, text, text) TO agentcloud_app"
    )
    op.execute(
        "ALTER FUNCTION public.revoke_all_user_sessions(text, text, text) OWNER TO agentcloud_security_definer"
    )

    op.execute("REVOKE CREATE ON SCHEMA public FROM agentcloud_security_definer")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS public.revoke_all_user_sessions(text, text, text)")
    op.execute("DROP FUNCTION IF EXISTS public.revoke_auth_session(text, text, text, text, timestamptz)")
    op.execute("DROP FUNCTION IF EXISTS public.resolve_active_session(text, text, text)")
    op.execute("DROP FUNCTION IF EXISTS public.register_auth_session(text, text, text, timestamptz, integer)")

    op.execute("DROP POLICY IF EXISTS auth_sessions_migrator_all ON public.auth_sessions")
    op.execute("DROP POLICY IF EXISTS auth_sessions_definer_all ON public.auth_sessions")
    op.execute("ALTER TABLE public.auth_sessions NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.auth_sessions DISABLE ROW LEVEL SECURITY")
    op.execute("DROP TABLE IF EXISTS public.auth_sessions")

    op.execute("ALTER TABLE public.users DROP COLUMN IF EXISTS session_revoked_after")
