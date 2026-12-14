"""Fail-closed NULL validation and required metadata keys in record_auth_audit_event().

Revision ID: 20261214_0006
Revises: 20261214_0005
Create Date: 2026-12-14
"""

from alembic import op

revision = "20261214_0006"
down_revision = "20261214_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("GRANT CREATE ON SCHEMA public TO agentcloud_security_definer")
    op.execute(
        "DROP FUNCTION IF EXISTS public.record_auth_audit_event(uuid, text, text, text, uuid, text, jsonb)"
    )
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
            v_actor_type text := NULLIF(pg_catalog.btrim(p_actor_type), '');
            v_event_type text := NULLIF(pg_catalog.btrim(p_event_type), '');
            v_outcome text := NULLIF(pg_catalog.btrim(p_outcome), '');
            v_target_type text := NULLIF(pg_catalog.btrim(COALESCE(p_target_type, '')), '');
            v_meta jsonb := p_metadata_sanitized;
            v_key text;
            v_req_key text;
            v_val jsonb;
            v_str text;
            v_num numeric;
            v_allowed_keys text[];
            v_required_keys text[];
            v_audit_id uuid;
        BEGIN
            -- FC-E02: Explicit fail-closed NULL checks before any CASE or comparison
            -- so invalid required inputs always raise controlled SQLSTATE 22023.
            IF v_event_type IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_EVENT_TYPE';
            END IF;
            IF v_actor_type IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_ACTOR_CONTRACT';
            END IF;
            IF v_outcome IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_OUTCOME';
            END IF;
            IF v_meta IS NULL OR pg_catalog.jsonb_typeof(v_meta) IS DISTINCT FROM 'object' THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_METADATA_TYPE';
            END IF;

            CASE v_event_type
                WHEN 'auth.identity.synced' THEN
                    IF v_actor_type IS DISTINCT FROM 'user' OR p_actor_user_id IS NULL THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_ACTOR_CONTRACT';
                    END IF;
                    IF v_outcome IS DISTINCT FROM 'success' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_OUTCOME';
                    END IF;
                    IF v_target_type IS DISTINCT FROM 'user' OR p_target_id IS NULL THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_TARGET_CONTRACT';
                    END IF;
                    v_required_keys := ARRAY['provider'];
                    v_allowed_keys := ARRAY['provider'];

                WHEN 'auth.identity.conflict', 'auth.identity.disabled' THEN
                    IF v_actor_type IS DISTINCT FROM 'system' OR p_actor_user_id IS NOT NULL THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_ACTOR_CONTRACT';
                    END IF;
                    IF v_outcome IS DISTINCT FROM 'denied' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_OUTCOME';
                    END IF;
                    IF v_target_type IS NOT NULL AND v_target_type IS DISTINCT FROM 'user' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_TARGET_CONTRACT';
                    END IF;
                    v_required_keys := ARRAY['error_category', 'http_status'];
                    v_allowed_keys := ARRAY['error_category', 'http_status'];

                WHEN 'auth.session.created', 'auth.session.reused' THEN
                    IF v_actor_type IS DISTINCT FROM 'user' OR p_actor_user_id IS NULL THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_ACTOR_CONTRACT';
                    END IF;
                    IF v_outcome IS DISTINCT FROM 'success' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_OUTCOME';
                    END IF;
                    IF v_target_type IS DISTINCT FROM 'auth_session' OR p_target_id IS NULL THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_TARGET_CONTRACT';
                    END IF;
                    v_required_keys := ARRAY['provider', 'session_outcome'];
                    v_allowed_keys := ARRAY['provider', 'session_outcome'];

                WHEN 'auth.session.denied' THEN
                    IF v_actor_type NOT IN ('user', 'system')
                       OR (v_actor_type = 'user' AND p_actor_user_id IS NULL)
                       OR (v_actor_type = 'system' AND p_actor_user_id IS NOT NULL) THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_ACTOR_CONTRACT';
                    END IF;
                    IF v_outcome IS DISTINCT FROM 'denied' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_OUTCOME';
                    END IF;
                    IF v_target_type IS NOT NULL AND v_target_type NOT IN ('auth_session', 'user') THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_TARGET_CONTRACT';
                    END IF;
                    v_required_keys := ARRAY['reason_code', 'http_status'];
                    v_allowed_keys := ARRAY['reason_code', 'http_status'];

                WHEN 'auth.logout.succeeded' THEN
                    IF v_actor_type NOT IN ('user', 'system')
                       OR (v_actor_type = 'user' AND p_actor_user_id IS NULL)
                       OR (v_actor_type = 'system' AND p_actor_user_id IS NOT NULL) THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_ACTOR_CONTRACT';
                    END IF;
                    IF v_outcome IS DISTINCT FROM 'success' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_OUTCOME';
                    END IF;
                    IF v_target_type IS NOT NULL AND v_target_type IS DISTINCT FROM 'auth_session' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_TARGET_CONTRACT';
                    END IF;
                    v_required_keys := ARRAY['session_outcome', 'provider_revoked'];
                    v_allowed_keys := ARRAY['session_outcome', 'provider_revoked'];

                WHEN 'auth.logout_all.succeeded' THEN
                    IF v_actor_type IS DISTINCT FROM 'user' OR p_actor_user_id IS NULL THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_ACTOR_CONTRACT';
                    END IF;
                    IF v_outcome IS DISTINCT FROM 'success' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_OUTCOME';
                    END IF;
                    IF v_target_type IS DISTINCT FROM 'auth_session' OR p_target_id IS NULL THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_TARGET_CONTRACT';
                    END IF;
                    v_required_keys := ARRAY['revoked_count', 'provider_revoked'];
                    v_allowed_keys := ARRAY['revoked_count', 'provider_revoked'];

                WHEN 'auth.provider.failure' THEN
                    IF v_actor_type IS DISTINCT FROM 'system' OR p_actor_user_id IS NOT NULL THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_ACTOR_CONTRACT';
                    END IF;
                    IF v_outcome IS DISTINCT FROM 'failure' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_OUTCOME';
                    END IF;
                    IF v_target_type IS NOT NULL AND v_target_type NOT IN ('provider', 'user') THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_TARGET_CONTRACT';
                    END IF;
                    v_required_keys := ARRAY['error_category', 'http_status'];
                    v_allowed_keys := ARRAY['error_category', 'http_status'];

                ELSE
                    RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_EVENT_TYPE';
            END CASE;

            IF pg_catalog.octet_length(v_meta::text) > 1024 THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'AUTH_AUDIT_METADATA_TOO_LARGE';
            END IF;

            -- FC-E02: Enforce all required metadata keys are present (and non-null checked below).
            FOREACH v_req_key IN ARRAY v_required_keys LOOP
                IF NOT (v_meta ? v_req_key) THEN
                    RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'MISSING_REQUIRED_AUTH_AUDIT_METADATA';
                END IF;
            END LOOP;

            FOR v_key, v_val IN SELECT e.key, e.value FROM pg_catalog.jsonb_each(v_meta) AS e LOOP
                IF NOT (v_key = ANY(v_allowed_keys)) THEN
                    RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_METADATA_KEY';
                END IF;

                IF v_key = 'provider' THEN
                    IF pg_catalog.jsonb_typeof(v_val) IS DISTINCT FROM 'string' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_METADATA_VALUE';
                    END IF;
                    v_str := v_val #>> '{}';
                    IF v_str NOT IN ('supabase', 'local_test') THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_PROVIDER';
                    END IF;

                ELSIF v_key = 'session_outcome' THEN
                    IF pg_catalog.jsonb_typeof(v_val) IS DISTINCT FROM 'string' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_METADATA_VALUE';
                    END IF;
                    v_str := v_val #>> '{}';
                    IF v_str NOT IN ('active', 'revoked', 'already_revoked', 'already_expired', 'expired', 'not_found') THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_SESSION_OUTCOME';
                    END IF;

                ELSIF v_key IN ('reason_code', 'error_category') THEN
                    IF pg_catalog.jsonb_typeof(v_val) IS DISTINCT FROM 'string' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_METADATA_VALUE';
                    END IF;
                    v_str := v_val #>> '{}';
                    IF v_str NOT IN (
                        'InvalidTokenError',
                        'SessionRevokedError',
                        'SessionExpiredError',
                        'SessionConflictError',
                        'SessionRetryableError',
                        'AccountDisabledError',
                        'EmailNotVerifiedError',
                        'IdentityConflictError',
                        'IdentitySyncError',
                        'AuthProviderUnavailableError',
                        'AuthConfigurationError',
                        'AuthAuditPersistenceError',
                        'audit_persistence_failure'
                    ) THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_REASON_CODE';
                    END IF;

                ELSIF v_key = 'revoked_count' THEN
                    IF pg_catalog.jsonb_typeof(v_val) IS DISTINCT FROM 'number' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_METADATA_VALUE';
                    END IF;
                    v_num := (v_val #>> '{}')::numeric;
                    IF v_num <> pg_catalog.trunc(v_num) OR v_num < 0 OR v_num > 100000 THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_REVOKED_COUNT';
                    END IF;

                ELSIF v_key = 'http_status' THEN
                    IF pg_catalog.jsonb_typeof(v_val) IS DISTINCT FROM 'number' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_METADATA_VALUE';
                    END IF;
                    v_num := (v_val #>> '{}')::numeric;
                    IF v_num <> pg_catalog.trunc(v_num) OR v_num < 100 OR v_num > 599 THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_HTTP_STATUS';
                    END IF;

                ELSIF v_key = 'provider_revoked' THEN
                    IF pg_catalog.jsonb_typeof(v_val) IS DISTINCT FROM 'boolean' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_METADATA_VALUE';
                    END IF;
                END IF;
            END LOOP;

            v_audit_id := pg_catalog.gen_random_uuid();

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
    op.execute("REVOKE CREATE ON SCHEMA public FROM agentcloud_security_definer")


def downgrade() -> None:
    # Restore 20261214_0005 function body without touching any rows, sessions, or audit events.
    op.execute("GRANT CREATE ON SCHEMA public TO agentcloud_security_definer")
    op.execute(
        "DROP FUNCTION IF EXISTS public.record_auth_audit_event(uuid, text, text, text, uuid, text, jsonb)"
    )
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
            v_val jsonb;
            v_str text;
            v_num numeric;
            v_allowed_keys text[];
            v_audit_id uuid;
        BEGIN
            IF v_event_type IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_EVENT_TYPE';
            END IF;

            CASE v_event_type
                WHEN 'auth.identity.synced' THEN
                    IF v_actor_type <> 'user' OR p_actor_user_id IS NULL THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_ACTOR_CONTRACT';
                    END IF;
                    IF v_outcome <> 'success' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_OUTCOME';
                    END IF;
                    IF v_target_type IS DISTINCT FROM 'user' OR p_target_id IS NULL THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_TARGET_CONTRACT';
                    END IF;
                    v_allowed_keys := ARRAY['provider'];

                WHEN 'auth.identity.conflict', 'auth.identity.disabled' THEN
                    IF v_actor_type <> 'system' OR p_actor_user_id IS NOT NULL THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_ACTOR_CONTRACT';
                    END IF;
                    IF v_outcome <> 'denied' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_OUTCOME';
                    END IF;
                    IF v_target_type IS NOT NULL AND v_target_type <> 'user' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_TARGET_CONTRACT';
                    END IF;
                    v_allowed_keys := ARRAY['error_category', 'http_status'];

                WHEN 'auth.session.created', 'auth.session.reused' THEN
                    IF v_actor_type <> 'user' OR p_actor_user_id IS NULL THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_ACTOR_CONTRACT';
                    END IF;
                    IF v_outcome <> 'success' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_OUTCOME';
                    END IF;
                    IF v_target_type IS DISTINCT FROM 'auth_session' OR p_target_id IS NULL THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_TARGET_CONTRACT';
                    END IF;
                    v_allowed_keys := ARRAY['provider', 'session_outcome'];

                WHEN 'auth.session.denied' THEN
                    IF v_actor_type NOT IN ('user', 'system')
                       OR (v_actor_type = 'user' AND p_actor_user_id IS NULL)
                       OR (v_actor_type = 'system' AND p_actor_user_id IS NOT NULL) THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_ACTOR_CONTRACT';
                    END IF;
                    IF v_outcome <> 'denied' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_OUTCOME';
                    END IF;
                    IF v_target_type IS NOT NULL AND v_target_type NOT IN ('auth_session', 'user') THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_TARGET_CONTRACT';
                    END IF;
                    v_allowed_keys := ARRAY['reason_code', 'http_status'];

                WHEN 'auth.logout.succeeded' THEN
                    IF v_actor_type NOT IN ('user', 'system')
                       OR (v_actor_type = 'user' AND p_actor_user_id IS NULL)
                       OR (v_actor_type = 'system' AND p_actor_user_id IS NOT NULL) THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_ACTOR_CONTRACT';
                    END IF;
                    IF v_outcome <> 'success' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_OUTCOME';
                    END IF;
                    IF v_target_type IS NOT NULL AND v_target_type <> 'auth_session' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_TARGET_CONTRACT';
                    END IF;
                    v_allowed_keys := ARRAY['session_outcome', 'provider_revoked'];

                WHEN 'auth.logout_all.succeeded' THEN
                    IF v_actor_type <> 'user' OR p_actor_user_id IS NULL THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_ACTOR_CONTRACT';
                    END IF;
                    IF v_outcome <> 'success' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_OUTCOME';
                    END IF;
                    IF v_target_type IS DISTINCT FROM 'auth_session' OR p_target_id IS NULL THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_TARGET_CONTRACT';
                    END IF;
                    v_allowed_keys := ARRAY['revoked_count', 'provider_revoked'];

                WHEN 'auth.provider.failure' THEN
                    IF v_actor_type <> 'system' OR p_actor_user_id IS NOT NULL THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_ACTOR_CONTRACT';
                    END IF;
                    IF v_outcome <> 'failure' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_OUTCOME';
                    END IF;
                    IF v_target_type IS NOT NULL AND v_target_type NOT IN ('provider', 'user') THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_TARGET_CONTRACT';
                    END IF;
                    v_allowed_keys := ARRAY['error_category', 'http_status'];

                ELSE
                    RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_EVENT_TYPE';
            END CASE;

            IF pg_catalog.jsonb_typeof(v_meta) <> 'object' THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_METADATA_TYPE';
            END IF;
            IF pg_catalog.octet_length(v_meta::text) > 1024 THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'AUTH_AUDIT_METADATA_TOO_LARGE';
            END IF;

            FOR v_key, v_val IN SELECT e.key, e.value FROM pg_catalog.jsonb_each(v_meta) AS e LOOP
                IF NOT (v_key = ANY(v_allowed_keys)) THEN
                    RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_METADATA_KEY';
                END IF;
                IF v_key = 'provider' THEN
                    IF pg_catalog.jsonb_typeof(v_val) <> 'string' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_METADATA_VALUE';
                    END IF;
                    v_str := v_val #>> '{}';
                    IF v_str NOT IN ('supabase', 'local_test') THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_PROVIDER';
                    END IF;
                ELSIF v_key = 'session_outcome' THEN
                    IF pg_catalog.jsonb_typeof(v_val) <> 'string' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_METADATA_VALUE';
                    END IF;
                    v_str := v_val #>> '{}';
                    IF v_str NOT IN ('active', 'revoked', 'already_revoked', 'already_expired', 'expired', 'not_found') THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_SESSION_OUTCOME';
                    END IF;
                ELSIF v_key IN ('reason_code', 'error_category') THEN
                    IF pg_catalog.jsonb_typeof(v_val) <> 'string' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_METADATA_VALUE';
                    END IF;
                    v_str := v_val #>> '{}';
                    IF v_str NOT IN (
                        'InvalidTokenError', 'SessionRevokedError', 'SessionExpiredError',
                        'SessionConflictError', 'SessionRetryableError', 'AccountDisabledError',
                        'EmailNotVerifiedError', 'IdentityConflictError', 'IdentitySyncError',
                        'AuthProviderUnavailableError', 'AuthConfigurationError',
                        'AuthAuditPersistenceError', 'audit_persistence_failure'
                    ) THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_REASON_CODE';
                    END IF;
                ELSIF v_key = 'revoked_count' THEN
                    IF pg_catalog.jsonb_typeof(v_val) <> 'number' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_METADATA_VALUE';
                    END IF;
                    v_num := (v_val #>> '{}')::numeric;
                    IF v_num <> pg_catalog.trunc(v_num) OR v_num < 0 OR v_num > 100000 THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_REVOKED_COUNT';
                    END IF;
                ELSIF v_key = 'http_status' THEN
                    IF pg_catalog.jsonb_typeof(v_val) <> 'number' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_METADATA_VALUE';
                    END IF;
                    v_num := (v_val #>> '{}')::numeric;
                    IF v_num <> pg_catalog.trunc(v_num) OR v_num < 100 OR v_num > 599 THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_HTTP_STATUS';
                    END IF;
                ELSIF v_key = 'provider_revoked' THEN
                    IF pg_catalog.jsonb_typeof(v_val) <> 'boolean' THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AUTH_AUDIT_METADATA_VALUE';
                    END IF;
                END IF;
            END LOOP;

            v_audit_id := pg_catalog.gen_random_uuid();
            INSERT INTO public.audit_events (
                id, workspace_id, actor_user_id, actor_type, event_type,
                target_type, target_id, outcome, metadata_sanitized
            )
            VALUES (
                v_audit_id, NULL, p_actor_user_id, v_actor_type, v_event_type,
                v_target_type, p_target_id, v_outcome, v_meta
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
    op.execute("REVOKE CREATE ON SCHEMA public FROM agentcloud_security_definer")
