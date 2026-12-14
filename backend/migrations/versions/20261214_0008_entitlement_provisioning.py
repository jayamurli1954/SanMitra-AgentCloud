"""Phase 3B.4 operator-controlled audited entitlement provisioning functions (ED-01 / ED-R03).

Revision ID: 20261214_0008
Revises: 20261214_0007
Create Date: 2026-12-14

Security boundary:
- agentcloud_app and agentcloud_auth_sync receive ZERO mutation privileges and ZERO EXECUTE
  privileges on ops_* entitlement functions.
- Narrowly scoped SECURITY DEFINER functions owned by agentcloud_security_definer
  (rolbypassrls=False, search_path=pg_catalog, public, pg_temp).
- Every grant/revoke writes a mandatory same-transaction audit event with
  actor_type='platform_admin' and actor_user_id=NULL (no fabricated customer actors).
- Execution is granted solely to agentcloud_entitlement_ops (when provisioned via
  backend/scripts/init_postgres_roles.sql).
"""

from alembic import op

revision = "20261214_0008"
down_revision = "20261214_0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Minimal table privileges for agentcloud_security_definer (rolbypassrls=False under FORCE RLS).
    op.execute("GRANT SELECT ON public.agent_catalogue TO agentcloud_security_definer")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE (status, valid_from, valid_until, revocation_reason, updated_at) "
        "ON public.agent_entitlements TO agentcloud_security_definer"
    )
    op.execute(
        """
        CREATE POLICY entitlements_definer_all ON public.agent_entitlements
        FOR ALL TO agentcloud_security_definer
        USING (true)
        WITH CHECK (true)
        """
    )

    # 2. Temporarily allow agentcloud_security_definer to own newly created functions.
    op.execute("GRANT CREATE ON SCHEMA public TO agentcloud_security_definer")

    # 3. ops_list_workspace_entitlements()
    op.execute(
        """
        CREATE FUNCTION public.ops_list_workspace_entitlements(p_workspace_id uuid)
        RETURNS TABLE (
            entitlement_id uuid,
            workspace_id uuid,
            agent_id uuid,
            agent_key text,
            display_name text,
            catalogue_status text,
            status text,
            grant_source text,
            valid_from timestamptz,
            valid_until timestamptz,
            granted_by_actor text,
            revocation_reason text,
            created_at timestamptz,
            updated_at timestamptz
        )
        LANGUAGE plpgsql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, public, pg_temp
        AS $$
        BEGIN
            IF p_workspace_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_WORKSPACE_ID';
            END IF;
            IF NOT EXISTS (SELECT 1 FROM public.workspaces AS w WHERE w.id = p_workspace_id) THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;

            RETURN QUERY
            SELECT e.id AS entitlement_id,
                   e.workspace_id,
                   e.agent_id,
                   c.agent_key,
                   c.display_name,
                   c.status AS catalogue_status,
                   e.status,
                   e.grant_source,
                   e.valid_from,
                   e.valid_until,
                   e.granted_by_actor,
                   e.revocation_reason,
                   e.created_at,
                   e.updated_at
              FROM public.agent_entitlements AS e
              JOIN public.agent_catalogue AS c ON c.id = e.agent_id
             WHERE e.workspace_id = p_workspace_id
             ORDER BY c.agent_key ASC, e.valid_from DESC, e.created_at DESC;
        END;
        $$;
        """
    )

    # 4. ops_grant_agent_entitlement()
    op.execute(
        """
        CREATE FUNCTION public.ops_grant_agent_entitlement(
            p_workspace_id uuid,
            p_agent_key text,
            p_status text,
            p_operator_actor text,
            p_grant_source text DEFAULT 'pilot_manual',
            p_valid_from timestamptz DEFAULT NULL,
            p_valid_until timestamptz DEFAULT NULL,
            p_commercial_ref text DEFAULT NULL,
            p_indefinite boolean DEFAULT false
        )
        RETURNS uuid
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public, pg_temp
        AS $$
        DECLARE
            v_agent_key text := NULLIF(pg_catalog.lower(pg_catalog.btrim(COALESCE(p_agent_key, ''))), '');
            v_status text := NULLIF(pg_catalog.lower(pg_catalog.btrim(COALESCE(p_status, ''))), '');
            v_operator text := NULLIF(pg_catalog.btrim(COALESCE(p_operator_actor, '')), '');
            v_source text := NULLIF(pg_catalog.lower(pg_catalog.btrim(COALESCE(p_grant_source, ''))), '');
            v_ref text := NULLIF(pg_catalog.btrim(COALESCE(p_commercial_ref, '')), '');
            v_valid_from timestamptz := COALESCE(p_valid_from, pg_catalog.now());
            v_ws_status text;
            v_agent_id uuid;
            v_cat_status text;
            v_ent_id uuid;
            v_meta jsonb;
        BEGIN
            IF p_workspace_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_WORKSPACE_ID';
            END IF;
            IF v_agent_key IS NULL OR pg_catalog.char_length(v_agent_key) > 64 THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AGENT_KEY';
            END IF;
            IF v_status IS NULL OR v_status NOT IN ('trial', 'active') THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_ENTITLEMENT_STATUS';
            END IF;
            IF v_operator IS NULL OR pg_catalog.char_length(v_operator) > 120 THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_OPERATOR_ACTOR';
            END IF;
            IF v_source IS NULL OR v_source NOT IN ('pilot_manual', 'dev_seed') THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_GRANT_SOURCE';
            END IF;
            IF v_ref IS NOT NULL AND pg_catalog.char_length(v_ref) > 120 THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_COMMERCIAL_REF';
            END IF;
            IF v_status = 'trial' AND (p_valid_until IS NULL OR COALESCE(p_indefinite, false)) THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'TRIAL_EXPIRY_REQUIRED';
            END IF;
            -- ED-F02: Indefinite active commercial entitlements require explicit p_indefinite=true.
            IF p_valid_until IS NULL AND NOT COALESCE(p_indefinite, false) THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'EXPIRY_OR_INDEFINITE_REQUIRED';
            END IF;
            IF p_valid_until IS NOT NULL AND COALESCE(p_indefinite, false) THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'CONFLICTING_EXPIRY_AND_INDEFINITE';
            END IF;
            IF p_valid_until IS NOT NULL AND p_valid_until <= v_valid_from THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_VALIDITY_WINDOW';
            END IF;

            -- Serialize concurrent provisioning/archival on the workspace row.
            -- Bind transaction-local workspace id for workspaces_definer_update under FORCE RLS.
            PERFORM pg_catalog.set_config('app.current_workspace_id', p_workspace_id::text, true);

            SELECT w.status INTO v_ws_status
              FROM public.workspaces AS w
             WHERE w.id = p_workspace_id
               FOR UPDATE;
            IF NOT FOUND THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;
            IF v_ws_status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'WORKSPACE_NOT_ACTIVE';
            END IF;

            SELECT c.id, c.status INTO v_agent_id, v_cat_status
              FROM public.agent_catalogue AS c
             WHERE c.agent_key = v_agent_key;
            IF NOT FOUND THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'AGENT_NOT_FOUND';
            END IF;
            IF v_cat_status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'AGENT_NOT_ACTIVE';
            END IF;

            IF EXISTS (
                SELECT 1
                  FROM public.agent_entitlements AS e
                 WHERE e.workspace_id = p_workspace_id
                   AND e.agent_id = v_agent_id
                   AND e.status IN ('trial', 'active')
            ) THEN
                RAISE EXCEPTION USING ERRCODE = '23505', MESSAGE = 'ENTITLEMENT_ALREADY_ACTIVE';
            END IF;

            v_ent_id := pg_catalog.gen_random_uuid();
            INSERT INTO public.agent_entitlements (
                id, workspace_id, agent_id, status, grant_source,
                valid_from, valid_until, granted_by_actor
            )
            VALUES (
                v_ent_id, p_workspace_id, v_agent_id, v_status, v_source,
                v_valid_from, p_valid_until, v_operator
            );

            -- ED-F01: Record authenticated DB principal (session_user) alongside declared operator label.
            v_meta := pg_catalog.jsonb_build_object(
                'agent_id', v_agent_id,
                'agent_key', v_agent_key,
                'operator_actor', v_operator,
                'db_session_user', pg_catalog.session_user,
                'action', 'grant',
                'previous_status', NULL,
                'new_status', v_status,
                'grant_source', v_source,
                'valid_from', v_valid_from,
                'valid_until', p_valid_until,
                'indefinite', COALESCE(p_indefinite, false)
            );
            IF v_ref IS NOT NULL THEN
                v_meta := v_meta || pg_catalog.jsonb_build_object('commercial_ref', v_ref);
            END IF;

            INSERT INTO public.audit_events (
                workspace_id, actor_user_id, actor_type, event_type,
                target_type, target_id, outcome, metadata_sanitized
            )
            VALUES (
                p_workspace_id, NULL, 'platform_admin', 'entitlement.granted',
                'agent_entitlement', v_ent_id, 'success', v_meta
            );

            RETURN v_ent_id;
        END;
        $$;
        """
    )

    # 5. ops_revoke_agent_entitlement()
    op.execute(
        """
        CREATE FUNCTION public.ops_revoke_agent_entitlement(
            p_workspace_id uuid,
            p_agent_key text,
            p_operator_actor text,
            p_reason text DEFAULT NULL
        )
        RETURNS uuid
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public, pg_temp
        AS $$
        DECLARE
            v_agent_key text := NULLIF(pg_catalog.lower(pg_catalog.btrim(COALESCE(p_agent_key, ''))), '');
            v_operator text := NULLIF(pg_catalog.btrim(COALESCE(p_operator_actor, '')), '');
            v_reason text := NULLIF(pg_catalog.btrim(COALESCE(p_reason, '')), '');
            v_ws_status text;
            v_agent_id uuid;
            v_ent public.agent_entitlements%ROWTYPE;
            v_meta jsonb;
        BEGIN
            IF p_workspace_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_WORKSPACE_ID';
            END IF;
            IF v_agent_key IS NULL OR pg_catalog.char_length(v_agent_key) > 64 THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_AGENT_KEY';
            END IF;
            IF v_operator IS NULL OR pg_catalog.char_length(v_operator) > 120 THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_OPERATOR_ACTOR';
            END IF;
            IF v_reason IS NOT NULL AND pg_catalog.char_length(v_reason) > 240 THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_REVOCATION_REASON';
            END IF;

            -- Bind transaction-local workspace id for workspaces_definer_update under FORCE RLS.
            PERFORM pg_catalog.set_config('app.current_workspace_id', p_workspace_id::text, true);

            SELECT w.status INTO v_ws_status
              FROM public.workspaces AS w
             WHERE w.id = p_workspace_id
               FOR UPDATE;
            IF NOT FOUND THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;

            SELECT c.id INTO v_agent_id
              FROM public.agent_catalogue AS c
             WHERE c.agent_key = v_agent_key;
            IF NOT FOUND THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'AGENT_NOT_FOUND';
            END IF;

            SELECT * INTO v_ent
              FROM public.agent_entitlements AS e
             WHERE e.workspace_id = p_workspace_id
               AND e.agent_id = v_agent_id
               AND e.status IN ('trial', 'active')
               FOR UPDATE;
            IF NOT FOUND THEN
                -- Idempotent: nothing active/trial to revoke; emit no duplicate audit.
                RETURN NULL;
            END IF;

            UPDATE public.agent_entitlements
               SET status = 'revoked',
                   revocation_reason = COALESCE(v_reason, revocation_reason),
                   updated_at = pg_catalog.now()
             WHERE id = v_ent.id;

            -- ED-F01: Record authenticated DB principal (session_user) alongside declared operator label.
            v_meta := pg_catalog.jsonb_build_object(
                'agent_id', v_agent_id,
                'agent_key', v_agent_key,
                'operator_actor', v_operator,
                'db_session_user', pg_catalog.session_user,
                'action', 'revoke',
                'previous_status', v_ent.status,
                'new_status', 'revoked',
                'valid_from', v_ent.valid_from,
                'valid_until', v_ent.valid_until
            );
            IF v_reason IS NOT NULL THEN
                v_meta := v_meta || pg_catalog.jsonb_build_object('reason', v_reason);
            END IF;

            INSERT INTO public.audit_events (
                workspace_id, actor_user_id, actor_type, event_type,
                target_type, target_id, outcome, metadata_sanitized
            )
            VALUES (
                p_workspace_id, NULL, 'platform_admin', 'entitlement.revoked',
                'agent_entitlement', v_ent.id, 'success', v_meta
            );

            RETURN v_ent.id;
        END;
        $$;
        """
    )

    # 6. Lock down EXECUTE strictly (zero access for PUBLIC, agentcloud_app, agentcloud_auth_sync)
    #    BEFORE transferring ownership to agentcloud_security_definer.
    for sig in (
        "public.ops_list_workspace_entitlements(uuid)",
        "public.ops_grant_agent_entitlement(uuid, text, text, text, text, timestamptz, timestamptz, text, boolean)",
        "public.ops_revoke_agent_entitlement(uuid, text, text, text)",
    ):
        op.execute(f"REVOKE ALL ON FUNCTION {sig} FROM PUBLIC, agentcloud_app, agentcloud_auth_sync")

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'agentcloud_entitlement_ops') THEN
                GRANT USAGE ON SCHEMA public TO agentcloud_entitlement_ops;
                GRANT EXECUTE ON FUNCTION public.ops_list_workspace_entitlements(uuid) TO agentcloud_entitlement_ops;
                GRANT EXECUTE ON FUNCTION public.ops_grant_agent_entitlement(uuid, text, text, text, text, timestamptz, timestamptz, text, boolean) TO agentcloud_entitlement_ops;
                GRANT EXECUTE ON FUNCTION public.ops_revoke_agent_entitlement(uuid, text, text, text) TO agentcloud_entitlement_ops;
            END IF;
        END;
        $$;
        """
    )

    for sig in (
        "public.ops_list_workspace_entitlements(uuid)",
        "public.ops_grant_agent_entitlement(uuid, text, text, text, text, timestamptz, timestamptz, text, boolean)",
        "public.ops_revoke_agent_entitlement(uuid, text, text, text)",
    ):
        op.execute(f"ALTER FUNCTION {sig} OWNER TO agentcloud_security_definer")

    op.execute("REVOKE CREATE ON SCHEMA public FROM agentcloud_security_definer")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS public.ops_revoke_agent_entitlement(uuid, text, text, text)")
    op.execute(
        "DROP FUNCTION IF EXISTS public.ops_grant_agent_entitlement(uuid, text, text, text, text, timestamptz, timestamptz, text, boolean)"
    )
    op.execute("DROP FUNCTION IF EXISTS public.ops_list_workspace_entitlements(uuid)")
    op.execute("DROP POLICY IF EXISTS entitlements_definer_all ON public.agent_entitlements")
    op.execute(
        "REVOKE SELECT, INSERT, UPDATE (status, valid_from, valid_until, revocation_reason, updated_at) "
        "ON public.agent_entitlements FROM agentcloud_security_definer"
    )
    op.execute("REVOKE SELECT ON public.agent_catalogue FROM agentcloud_security_definer")
