"""Phase 3B.3B workspace RBAC lifecycle functions, audit hardening, and archival status.

Revision ID: 20261214_0007
Revises: 20261214_0006
Create Date: 2026-12-14

Implements:
- WD-01: Preserves 4-role enum (owner, admin, analyst, viewer).
- WD-02: Adds 'archived' status to ck_workspaces_status (downgrade refuses if archived rows exist).
- WD-03: Revokes direct agentcloud_app UPDATE on public.workspaces; adds 6 narrowly scoped
         SECURITY DEFINER lifecycle functions owned by agentcloud_security_definer (rolbypassrls=False).
- WR-B01: Tightens audit_events_user_insert to block fabricated workspace mutation & auth events.
- WR-B02: Tightens audit_events_select to active eligible owner/admin via is_active_workspace_admin_or_owner().
- WR-B04: Deterministic lock ordering (workspaces FOR UPDATE -> users FOR SHARE -> memberships FOR UPDATE),
         minimal column-level UPDATE grants/policies for agentcloud_security_definer, and exact downgrade.
- WR-B05: Single active owner invariant, no-op same-role / repeat-revocation without duplicate audit,
         generic member PATCH/DELETE blocked on owner rows, self-transfer rejected.
"""

from alembic import op

revision = "20261214_0007"
down_revision = "20261214_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Expand ck_workspaces_status to include 'archived' (WD-02).
    op.execute("ALTER TABLE public.workspaces DROP CONSTRAINT ck_workspaces_status")
    op.execute(
        """
        ALTER TABLE public.workspaces
        ADD CONSTRAINT ck_workspaces_status
        CHECK (status IN ('active', 'archived', 'suspended', 'pending_deletion', 'deleted'))
        """
    )

    # 2. Close unaudited direct workspace UPDATE bypass for agentcloud_app (WD-03 / WR-B04).
    op.execute(
        "REVOKE UPDATE (name, fy_start_month, timezone, locale, updated_at) "
        "ON public.workspaces FROM agentcloud_app"
    )
    op.execute("DROP POLICY IF EXISTS workspaces_owner_update ON public.workspaces")

    # 3. Minimal column-level UPDATE grants + workspace-scoped RLS policies for
    #    agentcloud_security_definer (which has rolbypassrls=False under FORCE RLS).
    op.execute(
        "GRANT UPDATE (name, timezone, locale, fy_start_month, status, updated_at) "
        "ON public.workspaces TO agentcloud_security_definer"
    )
    op.execute(
        """
        CREATE POLICY workspaces_definer_update ON public.workspaces
        FOR UPDATE TO agentcloud_security_definer
        USING (
            id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
        )
        WITH CHECK (
            id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
        )
        """
    )

    op.execute(
        "GRANT UPDATE (role, status, invited_by_user_id, updated_at) "
        "ON public.workspace_memberships TO agentcloud_security_definer"
    )
    op.execute(
        """
        CREATE POLICY memberships_definer_update ON public.workspace_memberships
        FOR UPDATE TO agentcloud_security_definer
        USING (
            workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
        )
        WITH CHECK (
            workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
        )
        """
    )

    # 4. Temporarily allow agentcloud_security_definer to own newly created functions.
    op.execute("GRANT CREATE ON SCHEMA public TO agentcloud_security_definer")

    # 5. WR-B02: Admin/Owner-only workspace helper for audit visibility.
    op.execute(
        """
        CREATE FUNCTION public.is_active_workspace_admin_or_owner(p_workspace_id uuid)
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, public, pg_temp
        AS $$
            SELECT EXISTS (
                SELECT 1
                  FROM public.users AS u
                  JOIN public.workspace_memberships AS m ON m.user_id = u.id
                  JOIN public.workspaces AS w ON w.id = m.workspace_id
                 WHERE p_workspace_id IS NOT NULL
                   AND p_workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
                   AND u.id = NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid
                   AND u.status = 'active'
                   AND u.email_verified = true
                   AND m.workspace_id = p_workspace_id
                   AND m.status = 'active'
                   AND m.role IN ('owner', 'admin')
                   AND w.id = p_workspace_id
                   AND w.status = 'active'
            );
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.is_active_workspace_admin_or_owner(uuid) "
        "FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.is_active_workspace_admin_or_owner(uuid) "
        "TO agentcloud_app"
    )
    op.execute(
        "ALTER FUNCTION public.is_active_workspace_admin_or_owner(uuid) "
        "OWNER TO agentcloud_security_definer"
    )

    # 6. WR-B02: Restrict workspace audit SELECT to active eligible owner/admin.
    op.execute("DROP POLICY IF EXISTS audit_events_select ON public.audit_events")
    op.execute(
        """
        CREATE POLICY audit_events_select ON public.audit_events
        FOR SELECT TO agentcloud_app
        USING (public.is_active_workspace_admin_or_owner(workspace_id))
        """
    )

    # 7. WR-B01: Prevent direct agentcloud_app insertion of fabricated auth or workspace mutation events.
    op.execute("DROP POLICY IF EXISTS audit_events_user_insert ON public.audit_events")
    op.execute(
        """
        CREATE POLICY audit_events_user_insert ON public.audit_events
        FOR INSERT TO agentcloud_app
        WITH CHECK (
            actor_type = 'user'
            AND actor_user_id = NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid
            AND workspace_id IS NOT NULL
            AND public.is_active_workspace_member(workspace_id)
            AND event_type NOT LIKE 'auth.%'
            AND event_type NOT IN (
                'workspace.created',
                'workspace.updated',
                'workspace.archived',
                'workspace.member.added',
                'workspace.member.role_changed',
                'workspace.member.revoked',
                'workspace.ownership.transferred'
            )
            AND event_type NOT LIKE 'workspace.member.%'
            AND event_type NOT LIKE 'workspace.ownership.%'
        )
        """
    )

    # 8. Function 1: update_workspace_details()
    op.execute(
        """
        CREATE FUNCTION public.update_workspace_details(
            p_workspace_id uuid,
            p_name text DEFAULT NULL,
            p_timezone text DEFAULT NULL,
            p_locale text DEFAULT NULL,
            p_fy_start_month smallint DEFAULT NULL
        )
        RETURNS uuid
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public, pg_temp
        AS $$
        DECLARE
            v_actor_id uuid := NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid;
            v_ws public.workspaces%ROWTYPE;
            v_actor_user public.users%ROWTYPE;
            v_actor_mem public.workspace_memberships%ROWTYPE;
            v_new_name text;
            v_new_tz text;
            v_new_locale text;
            v_new_fy smallint;
            v_changed text[] := ARRAY[]::text[];
        BEGIN
            IF v_actor_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'AUTH_CONTEXT_REQUIRED';
            END IF;
            IF p_workspace_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_WORKSPACE_ID';
            END IF;
            PERFORM pg_catalog.set_config('app.current_workspace_id', p_workspace_id::text, true);

            -- Lock order Step 1: workspace FOR UPDATE.
            SELECT * INTO v_ws FROM public.workspaces WHERE id = p_workspace_id FOR UPDATE;
            IF NOT FOUND OR v_ws.status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;

            -- Lock order Step 2: actor user FOR SHARE.
            SELECT * INTO v_actor_user FROM public.users WHERE id = v_actor_id FOR SHARE;
            IF NOT FOUND OR v_actor_user.status <> 'active' OR NOT v_actor_user.email_verified THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'ACCOUNT_NOT_ELIGIBLE';
            END IF;

            -- Lock order Step 3: actor membership FOR UPDATE.
            SELECT * INTO v_actor_mem
              FROM public.workspace_memberships
             WHERE workspace_id = p_workspace_id AND user_id = v_actor_id
               FOR UPDATE;
            IF NOT FOUND OR v_actor_mem.status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;
            IF v_actor_mem.role NOT IN ('owner', 'admin') THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'INSUFFICIENT_ROLE';
            END IF;

            v_new_name := CASE WHEN p_name IS NULL THEN v_ws.name ELSE pg_catalog.btrim(p_name) END;
            v_new_tz := CASE WHEN p_timezone IS NULL THEN v_ws.timezone ELSE pg_catalog.btrim(p_timezone) END;
            v_new_locale := CASE WHEN p_locale IS NULL THEN v_ws.locale ELSE pg_catalog.btrim(p_locale) END;
            v_new_fy := COALESCE(p_fy_start_month, v_ws.fy_start_month);

            IF pg_catalog.char_length(v_new_name) < 1 OR pg_catalog.char_length(v_new_name) > 120 THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_WORKSPACE_NAME';
            END IF;
            IF pg_catalog.char_length(v_new_tz) < 1 OR pg_catalog.char_length(v_new_tz) > 64 THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_TIMEZONE';
            END IF;
            IF pg_catalog.char_length(v_new_locale) < 2 OR pg_catalog.char_length(v_new_locale) > 16 THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_LOCALE';
            END IF;
            IF v_new_fy < 1 OR v_new_fy > 12 THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_FY_START_MONTH';
            END IF;

            IF v_new_name IS DISTINCT FROM v_ws.name THEN
                v_changed := pg_catalog.array_append(v_changed, 'name');
            END IF;
            IF v_new_tz IS DISTINCT FROM v_ws.timezone THEN
                v_changed := pg_catalog.array_append(v_changed, 'timezone');
            END IF;
            IF v_new_locale IS DISTINCT FROM v_ws.locale THEN
                v_changed := pg_catalog.array_append(v_changed, 'locale');
            END IF;
            IF v_new_fy IS DISTINCT FROM v_ws.fy_start_month THEN
                v_changed := pg_catalog.array_append(v_changed, 'fy_start_month');
            END IF;

            IF pg_catalog.cardinality(v_changed) = 0 THEN
                RETURN p_workspace_id;
            END IF;

            UPDATE public.workspaces
               SET name = v_new_name,
                   timezone = v_new_tz,
                   locale = v_new_locale,
                   fy_start_month = v_new_fy,
                   updated_at = pg_catalog.now()
             WHERE id = p_workspace_id;

            INSERT INTO public.audit_events (
                workspace_id, actor_user_id, actor_type, event_type,
                target_type, target_id, outcome, metadata_sanitized
            )
            VALUES (
                p_workspace_id, v_actor_id, 'user', 'workspace.updated',
                'workspace', p_workspace_id, 'success',
                pg_catalog.jsonb_build_object('changed_fields', pg_catalog.to_jsonb(v_changed))
            );

            RETURN p_workspace_id;
        END;
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.update_workspace_details(uuid, text, text, text, smallint) "
        "FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.update_workspace_details(uuid, text, text, text, smallint) "
        "TO agentcloud_app"
    )
    op.execute(
        "ALTER FUNCTION public.update_workspace_details(uuid, text, text, text, smallint) "
        "OWNER TO agentcloud_security_definer"
    )

    # 9. Function 2: archive_workspace()
    op.execute(
        """
        CREATE FUNCTION public.archive_workspace(p_workspace_id uuid)
        RETURNS timestamptz
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public, pg_temp
        AS $$
        DECLARE
            v_actor_id uuid := NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid;
            v_ws public.workspaces%ROWTYPE;
            v_actor_user public.users%ROWTYPE;
            v_actor_mem public.workspace_memberships%ROWTYPE;
            v_active_owner_count integer;
            v_archived_at timestamptz := pg_catalog.now();
        BEGIN
            IF v_actor_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'AUTH_CONTEXT_REQUIRED';
            END IF;
            IF p_workspace_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_WORKSPACE_ID';
            END IF;
            PERFORM pg_catalog.set_config('app.current_workspace_id', p_workspace_id::text, true);

            SELECT * INTO v_ws FROM public.workspaces WHERE id = p_workspace_id FOR UPDATE;
            IF NOT FOUND OR v_ws.status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;

            SELECT * INTO v_actor_user FROM public.users WHERE id = v_actor_id FOR SHARE;
            IF NOT FOUND OR v_actor_user.status <> 'active' OR NOT v_actor_user.email_verified THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'ACCOUNT_NOT_ELIGIBLE';
            END IF;

            SELECT * INTO v_actor_mem
              FROM public.workspace_memberships
             WHERE workspace_id = p_workspace_id AND user_id = v_actor_id
               FOR UPDATE;
            IF NOT FOUND OR v_actor_mem.status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;
            IF v_actor_mem.role <> 'owner' THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'OWNER_ROLE_REQUIRED';
            END IF;

            -- WR-B05: Enforce single active owner invariant before destructive lifecycle transition.
            SELECT count(*)::integer INTO v_active_owner_count
              FROM public.workspace_memberships AS m
              JOIN public.users AS u ON u.id = m.user_id
             WHERE m.workspace_id = p_workspace_id
               AND m.role = 'owner'
               AND m.status = 'active';
            IF v_active_owner_count <> 1 THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_OWNERSHIP_STATE';
            END IF;

            UPDATE public.workspaces
               SET status = 'archived',
                   updated_at = v_archived_at
             WHERE id = p_workspace_id;

            INSERT INTO public.audit_events (
                workspace_id, actor_user_id, actor_type, event_type,
                target_type, target_id, outcome, metadata_sanitized
            )
            VALUES (
                p_workspace_id, v_actor_id, 'user', 'workspace.archived',
                'workspace', p_workspace_id, 'success',
                pg_catalog.jsonb_build_object('previous_status', 'active', 'new_status', 'archived')
            );

            RETURN v_archived_at;
        END;
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.archive_workspace(uuid) FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute("GRANT EXECUTE ON FUNCTION public.archive_workspace(uuid) TO agentcloud_app")
    op.execute(
        "ALTER FUNCTION public.archive_workspace(uuid) OWNER TO agentcloud_security_definer"
    )

    # 10. Function 3: add_workspace_member()
    op.execute(
        """
        CREATE FUNCTION public.add_workspace_member(
            p_workspace_id uuid,
            p_target_user_email text,
            p_role text
        )
        RETURNS uuid
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public, pg_temp
        AS $$
        DECLARE
            v_actor_id uuid := NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid;
            v_email text := NULLIF(pg_catalog.lower(pg_catalog.btrim(COALESCE(p_target_user_email, ''))), '');
            v_role text := NULLIF(pg_catalog.lower(pg_catalog.btrim(COALESCE(p_role, ''))), '');
            v_ws public.workspaces%ROWTYPE;
            v_actor_user public.users%ROWTYPE;
            v_target_user public.users%ROWTYPE;
            v_actor_mem public.workspace_memberships%ROWTYPE;
            v_existing_mem public.workspace_memberships%ROWTYPE;
            v_member_id uuid;
            v_reactivated boolean := false;
            v_u1 uuid;
            v_u2 uuid;
        BEGIN
            IF v_actor_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'AUTH_CONTEXT_REQUIRED';
            END IF;
            IF p_workspace_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_WORKSPACE_ID';
            END IF;
            IF v_role IS NULL OR v_role NOT IN ('admin', 'analyst', 'viewer') THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_ROLE';
            END IF;
            IF v_email IS NULL OR pg_catalog.char_length(v_email) > 320 THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_EMAIL';
            END IF;
            PERFORM pg_catalog.set_config('app.current_workspace_id', p_workspace_id::text, true);

            -- Lock order Step 1: workspace FOR UPDATE.
            SELECT * INTO v_ws FROM public.workspaces WHERE id = p_workspace_id FOR UPDATE;
            IF NOT FOUND OR v_ws.status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;

            -- Resolve target id first without locking to establish deterministic user lock ordering.
            SELECT id INTO v_target_user.id FROM public.users WHERE pg_catalog.lower(email) = v_email;
            IF v_target_user.id IS NULL THEN
                -- Pre-check caller authorization so non-members get 404 workspace, members get uniform 404 user.
                SELECT * INTO v_actor_user FROM public.users WHERE id = v_actor_id FOR SHARE;
                IF NOT FOUND OR v_actor_user.status <> 'active' OR NOT v_actor_user.email_verified THEN
                    RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'ACCOUNT_NOT_ELIGIBLE';
                END IF;
                SELECT * INTO v_actor_mem
                  FROM public.workspace_memberships
                 WHERE workspace_id = p_workspace_id AND user_id = v_actor_id
                   FOR UPDATE;
                IF NOT FOUND OR v_actor_mem.status <> 'active' THEN
                    RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
                END IF;
                IF v_actor_mem.role NOT IN ('owner', 'admin') THEN
                    RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'INSUFFICIENT_ROLE';
                END IF;
                IF v_role = 'admin' AND v_actor_mem.role <> 'owner' THEN
                    RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'OWNER_ROLE_REQUIRED';
                END IF;
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'TARGET_USER_NOT_ELIGIBLE';
            END IF;

            -- Lock order Step 2: lock actor and target users in deterministic id ASC order (FOR SHARE).
            v_u1 := LEAST(v_actor_id, v_target_user.id);
            v_u2 := GREATEST(v_actor_id, v_target_user.id);
            PERFORM 1 FROM public.users WHERE id = v_u1 FOR SHARE;
            IF v_u2 <> v_u1 THEN
                PERFORM 1 FROM public.users WHERE id = v_u2 FOR SHARE;
            END IF;

            SELECT * INTO v_actor_user FROM public.users WHERE id = v_actor_id;
            IF NOT FOUND OR v_actor_user.status <> 'active' OR NOT v_actor_user.email_verified THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'ACCOUNT_NOT_ELIGIBLE';
            END IF;

            -- Lock order Step 3: actor membership FOR UPDATE.
            SELECT * INTO v_actor_mem
              FROM public.workspace_memberships
             WHERE workspace_id = p_workspace_id AND user_id = v_actor_id
               FOR UPDATE;
            IF NOT FOUND OR v_actor_mem.status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;
            IF v_actor_mem.role NOT IN ('owner', 'admin') THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'INSUFFICIENT_ROLE';
            END IF;
            IF v_role = 'admin' AND v_actor_mem.role <> 'owner' THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'OWNER_ROLE_REQUIRED';
            END IF;

            -- Uniform anti-enumeration check on target user state (WR-A05 / WD-04).
            SELECT * INTO v_target_user FROM public.users WHERE id = v_target_user.id;
            IF NOT FOUND OR v_target_user.status <> 'active' OR NOT v_target_user.email_verified THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'TARGET_USER_NOT_ELIGIBLE';
            END IF;

            SELECT * INTO v_existing_mem
              FROM public.workspace_memberships
             WHERE workspace_id = p_workspace_id AND user_id = v_target_user.id
               FOR UPDATE;
            IF FOUND THEN
                IF v_existing_mem.status = 'active' THEN
                    RAISE EXCEPTION USING ERRCODE = '23505', MESSAGE = 'MEMBER_ALREADY_EXISTS';
                ELSIF v_existing_mem.status = 'suspended' THEN
                    RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'MEMBER_SUSPENDED';
                END IF;
                -- Reactivate previously revoked membership.
                v_reactivated := true;
                v_member_id := v_existing_mem.id;
                UPDATE public.workspace_memberships
                   SET role = v_role,
                       status = 'active',
                       invited_by_user_id = v_actor_id,
                       updated_at = pg_catalog.now()
                 WHERE id = v_member_id;
            ELSE
                v_member_id := pg_catalog.gen_random_uuid();
                INSERT INTO public.workspace_memberships (
                    id, workspace_id, user_id, role, status, invited_by_user_id
                )
                VALUES (
                    v_member_id, p_workspace_id, v_target_user.id, v_role, 'active', v_actor_id
                );
            END IF;

            INSERT INTO public.audit_events (
                workspace_id, actor_user_id, actor_type, event_type,
                target_type, target_id, outcome, metadata_sanitized
            )
            VALUES (
                p_workspace_id, v_actor_id, 'user', 'workspace.member.added',
                'workspace_membership', v_member_id, 'success',
                pg_catalog.jsonb_build_object('assigned_role', v_role, 'reactivated', v_reactivated)
            );

            RETURN v_member_id;
        END;
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.add_workspace_member(uuid, text, text) "
        "FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.add_workspace_member(uuid, text, text) TO agentcloud_app"
    )
    op.execute(
        "ALTER FUNCTION public.add_workspace_member(uuid, text, text) "
        "OWNER TO agentcloud_security_definer"
    )

    # 11. Function 4: update_workspace_member_role()
    op.execute(
        """
        CREATE FUNCTION public.update_workspace_member_role(
            p_workspace_id uuid,
            p_member_id uuid,
            p_new_role text
        )
        RETURNS uuid
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public, pg_temp
        AS $$
        DECLARE
            v_actor_id uuid := NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid;
            v_new_role text := NULLIF(pg_catalog.lower(pg_catalog.btrim(COALESCE(p_new_role, ''))), '');
            v_ws public.workspaces%ROWTYPE;
            v_actor_user public.users%ROWTYPE;
            v_actor_mem public.workspace_memberships%ROWTYPE;
            v_target_mem public.workspace_memberships%ROWTYPE;
            v_active_owner_count integer;
        BEGIN
            IF v_actor_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'AUTH_CONTEXT_REQUIRED';
            END IF;
            IF p_workspace_id IS NULL OR p_member_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_INPUT';
            END IF;
            IF v_new_role IS NULL OR v_new_role NOT IN ('admin', 'analyst', 'viewer') THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_ROLE';
            END IF;
            PERFORM pg_catalog.set_config('app.current_workspace_id', p_workspace_id::text, true);

            SELECT * INTO v_ws FROM public.workspaces WHERE id = p_workspace_id FOR UPDATE;
            IF NOT FOUND OR v_ws.status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;

            SELECT * INTO v_actor_user FROM public.users WHERE id = v_actor_id FOR SHARE;
            IF NOT FOUND OR v_actor_user.status <> 'active' OR NOT v_actor_user.email_verified THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'ACCOUNT_NOT_ELIGIBLE';
            END IF;

            SELECT * INTO v_actor_mem
              FROM public.workspace_memberships
             WHERE workspace_id = p_workspace_id AND user_id = v_actor_id
               FOR UPDATE;
            IF NOT FOUND OR v_actor_mem.status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;
            IF v_actor_mem.role NOT IN ('owner', 'admin') THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'INSUFFICIENT_ROLE';
            END IF;

            SELECT count(*)::integer INTO v_active_owner_count
              FROM public.workspace_memberships
             WHERE workspace_id = p_workspace_id AND role = 'owner' AND status = 'active';
            IF v_active_owner_count <> 1 THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_OWNERSHIP_STATE';
            END IF;

            SELECT * INTO v_target_mem
              FROM public.workspace_memberships
             WHERE id = p_member_id AND workspace_id = p_workspace_id
               FOR UPDATE;
            IF NOT FOUND OR v_target_mem.status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'MEMBER_NOT_FOUND';
            END IF;

            -- WR-B05: Generic membership PATCH cannot modify an owner (403).
            IF v_target_mem.role = 'owner' THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'USE_TRANSFER_OWNERSHIP';
            END IF;
            IF v_target_mem.user_id = v_actor_id THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'SELF_ROLE_CHANGE_NOT_ALLOWED';
            END IF;
            IF v_actor_mem.role = 'admin' AND (v_target_mem.role = 'admin' OR v_new_role = 'admin') THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'OWNER_ROLE_REQUIRED';
            END IF;

            -- WR-B05: Same-role update returns cleanly with zero duplicate audit.
            IF v_target_mem.role = v_new_role THEN
                RETURN v_target_mem.id;
            END IF;

            UPDATE public.workspace_memberships
               SET role = v_new_role,
                   updated_at = pg_catalog.now()
             WHERE id = v_target_mem.id;

            INSERT INTO public.audit_events (
                workspace_id, actor_user_id, actor_type, event_type,
                target_type, target_id, outcome, metadata_sanitized
            )
            VALUES (
                p_workspace_id, v_actor_id, 'user', 'workspace.member.role_changed',
                'workspace_membership', v_target_mem.id, 'success',
                pg_catalog.jsonb_build_object('previous_role', v_target_mem.role, 'new_role', v_new_role)
            );

            RETURN v_target_mem.id;
        END;
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.update_workspace_member_role(uuid, uuid, text) "
        "FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.update_workspace_member_role(uuid, uuid, text) "
        "TO agentcloud_app"
    )
    op.execute(
        "ALTER FUNCTION public.update_workspace_member_role(uuid, uuid, text) "
        "OWNER TO agentcloud_security_definer"
    )

    # 12. Function 5: revoke_workspace_member()
    op.execute(
        """
        CREATE FUNCTION public.revoke_workspace_member(
            p_workspace_id uuid,
            p_member_id uuid
        )
        RETURNS uuid
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public, pg_temp
        AS $$
        DECLARE
            v_actor_id uuid := NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid;
            v_ws public.workspaces%ROWTYPE;
            v_actor_user public.users%ROWTYPE;
            v_actor_mem public.workspace_memberships%ROWTYPE;
            v_target_mem public.workspace_memberships%ROWTYPE;
            v_active_owner_count integer;
        BEGIN
            IF v_actor_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'AUTH_CONTEXT_REQUIRED';
            END IF;
            IF p_workspace_id IS NULL OR p_member_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_INPUT';
            END IF;
            PERFORM pg_catalog.set_config('app.current_workspace_id', p_workspace_id::text, true);

            SELECT * INTO v_ws FROM public.workspaces WHERE id = p_workspace_id FOR UPDATE;
            IF NOT FOUND OR v_ws.status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;

            SELECT * INTO v_actor_user FROM public.users WHERE id = v_actor_id FOR SHARE;
            IF NOT FOUND OR v_actor_user.status <> 'active' OR NOT v_actor_user.email_verified THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'ACCOUNT_NOT_ELIGIBLE';
            END IF;

            SELECT * INTO v_actor_mem
              FROM public.workspace_memberships
             WHERE workspace_id = p_workspace_id AND user_id = v_actor_id
               FOR UPDATE;
            IF NOT FOUND OR v_actor_mem.status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;
            IF v_actor_mem.role NOT IN ('owner', 'admin') THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'INSUFFICIENT_ROLE';
            END IF;

            SELECT count(*)::integer INTO v_active_owner_count
              FROM public.workspace_memberships
             WHERE workspace_id = p_workspace_id AND role = 'owner' AND status = 'active';
            IF v_active_owner_count <> 1 THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_OWNERSHIP_STATE';
            END IF;

            SELECT * INTO v_target_mem
              FROM public.workspace_memberships
             WHERE id = p_member_id AND workspace_id = p_workspace_id
               FOR UPDATE;
            IF NOT FOUND THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'MEMBER_NOT_FOUND';
            END IF;

            -- WR-B05: Generic membership DELETE cannot revoke an owner (403).
            IF v_target_mem.role = 'owner' THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'USE_TRANSFER_OWNERSHIP';
            END IF;
            IF v_actor_mem.role = 'admin' AND v_target_mem.role = 'admin' THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'OWNER_ROLE_REQUIRED';
            END IF;

            -- WR-B05: Repeated authorized revocation returns 200 without duplicate audit.
            IF v_target_mem.status = 'revoked' THEN
                RETURN v_target_mem.id;
            END IF;

            UPDATE public.workspace_memberships
               SET status = 'revoked',
                   updated_at = pg_catalog.now()
             WHERE id = v_target_mem.id;

            INSERT INTO public.audit_events (
                workspace_id, actor_user_id, actor_type, event_type,
                target_type, target_id, outcome, metadata_sanitized
            )
            VALUES (
                p_workspace_id, v_actor_id, 'user', 'workspace.member.revoked',
                'workspace_membership', v_target_mem.id, 'success',
                pg_catalog.jsonb_build_object('previous_role', v_target_mem.role)
            );

            RETURN v_target_mem.id;
        END;
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.revoke_workspace_member(uuid, uuid) "
        "FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.revoke_workspace_member(uuid, uuid) TO agentcloud_app"
    )
    op.execute(
        "ALTER FUNCTION public.revoke_workspace_member(uuid, uuid) "
        "OWNER TO agentcloud_security_definer"
    )

    # 13. Function 6: transfer_workspace_ownership()
    op.execute(
        """
        CREATE FUNCTION public.transfer_workspace_ownership(
            p_workspace_id uuid,
            p_target_member_id uuid
        )
        RETURNS uuid
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public, pg_temp
        AS $$
        DECLARE
            v_actor_id uuid := NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid;
            v_ws public.workspaces%ROWTYPE;
            v_actor_user public.users%ROWTYPE;
            v_target_user public.users%ROWTYPE;
            v_actor_mem public.workspace_memberships%ROWTYPE;
            v_target_mem public.workspace_memberships%ROWTYPE;
            v_active_owner_count integer;
            v_u1 uuid;
            v_u2 uuid;
            v_m1 uuid;
            v_m2 uuid;
        BEGIN
            IF v_actor_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'AUTH_CONTEXT_REQUIRED';
            END IF;
            IF p_workspace_id IS NULL OR p_target_member_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_INPUT';
            END IF;
            PERFORM pg_catalog.set_config('app.current_workspace_id', p_workspace_id::text, true);

            -- Lock order Step 1: workspace FOR UPDATE.
            SELECT * INTO v_ws FROM public.workspaces WHERE id = p_workspace_id FOR UPDATE;
            IF NOT FOUND OR v_ws.status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;

            -- Resolve target membership user_id without mutation so locks stay globally ordered.
            SELECT * INTO v_target_mem
              FROM public.workspace_memberships
             WHERE id = p_target_member_id AND workspace_id = p_workspace_id;
            IF NOT FOUND THEN
                -- Verify actor membership so non-members always get 404 workspace.
                SELECT * INTO v_actor_user FROM public.users WHERE id = v_actor_id FOR SHARE;
                IF NOT FOUND OR v_actor_user.status <> 'active' OR NOT v_actor_user.email_verified THEN
                    RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'ACCOUNT_NOT_ELIGIBLE';
                END IF;
                SELECT * INTO v_actor_mem
                  FROM public.workspace_memberships
                 WHERE workspace_id = p_workspace_id AND user_id = v_actor_id
                   FOR UPDATE;
                IF NOT FOUND OR v_actor_mem.status <> 'active' THEN
                    RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
                END IF;
                IF v_actor_mem.role <> 'owner' THEN
                    RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'OWNER_ROLE_REQUIRED';
                END IF;
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'MEMBER_NOT_FOUND';
            END IF;

            -- Lock order Step 2: users FOR SHARE (id ASC).
            v_u1 := LEAST(v_actor_id, v_target_mem.user_id);
            v_u2 := GREATEST(v_actor_id, v_target_mem.user_id);
            PERFORM 1 FROM public.users WHERE id = v_u1 FOR SHARE;
            IF v_u2 <> v_u1 THEN
                PERFORM 1 FROM public.users WHERE id = v_u2 FOR SHARE;
            END IF;

            SELECT * INTO v_actor_user FROM public.users WHERE id = v_actor_id;
            IF NOT FOUND OR v_actor_user.status <> 'active' OR NOT v_actor_user.email_verified THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'ACCOUNT_NOT_ELIGIBLE';
            END IF;

            SELECT * INTO v_actor_mem
              FROM public.workspace_memberships
             WHERE workspace_id = p_workspace_id AND user_id = v_actor_id;
            IF NOT FOUND OR v_actor_mem.status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;

            -- Lock order Step 3: memberships FOR UPDATE (id ASC).
            v_m1 := LEAST(v_actor_mem.id, v_target_mem.id);
            v_m2 := GREATEST(v_actor_mem.id, v_target_mem.id);
            PERFORM 1 FROM public.workspace_memberships WHERE id = v_m1 FOR UPDATE;
            IF v_m2 <> v_m1 THEN
                PERFORM 1 FROM public.workspace_memberships WHERE id = v_m2 FOR UPDATE;
            END IF;

            -- Re-read authoritative state under lock (WR-A03).
            SELECT * INTO v_actor_mem FROM public.workspace_memberships WHERE id = v_actor_mem.id;
            SELECT * INTO v_target_mem FROM public.workspace_memberships WHERE id = v_target_mem.id;

            IF v_actor_mem.status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;
            IF v_actor_mem.role <> 'owner' THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'OWNER_ROLE_REQUIRED';
            END IF;

            -- WR-B05: Single active owner invariant.
            SELECT count(*)::integer INTO v_active_owner_count
              FROM public.workspace_memberships
             WHERE workspace_id = p_workspace_id AND role = 'owner' AND status = 'active';
            IF v_active_owner_count <> 1 THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_OWNERSHIP_STATE';
            END IF;

            -- WR-B05: Self-transfer rejected with 422 (SQLSTATE 22023).
            IF v_target_mem.id = v_actor_mem.id OR v_target_mem.user_id = v_actor_id THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'SELF_TRANSFER_NOT_ALLOWED';
            END IF;

            IF v_target_mem.status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'TARGET_MEMBER_NOT_ELIGIBLE';
            END IF;

            SELECT * INTO v_target_user FROM public.users WHERE id = v_target_mem.user_id;
            IF NOT FOUND OR v_target_user.status <> 'active' OR NOT v_target_user.email_verified THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'TARGET_USER_NOT_ELIGIBLE';
            END IF;

            -- Atomic swap: outgoing owner -> 'admin', target -> 'owner'.
            UPDATE public.workspace_memberships
               SET role = 'admin',
                   updated_at = pg_catalog.now()
             WHERE id = v_actor_mem.id;

            UPDATE public.workspace_memberships
               SET role = 'owner',
                   updated_at = pg_catalog.now()
             WHERE id = v_target_mem.id;

            INSERT INTO public.audit_events (
                workspace_id, actor_user_id, actor_type, event_type,
                target_type, target_id, outcome, metadata_sanitized
            )
            VALUES (
                p_workspace_id, v_actor_id, 'user', 'workspace.ownership.transferred',
                'workspace', p_workspace_id, 'success',
                pg_catalog.jsonb_build_object(
                    'previous_owner_member_id', v_actor_mem.id,
                    'new_owner_member_id', v_target_mem.id,
                    'outgoing_role', 'admin'
                )
            );

            RETURN v_actor_mem.id;
        END;
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.transfer_workspace_ownership(uuid, uuid) "
        "FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.transfer_workspace_ownership(uuid, uuid) "
        "TO agentcloud_app"
    )
    op.execute(
        "ALTER FUNCTION public.transfer_workspace_ownership(uuid, uuid) "
        "OWNER TO agentcloud_security_definer"
    )

    # 13b. Function 7: list_workspace_members() (minimal identity projection; DB-enforced WR-B05 email privacy).
    op.execute(
        """
        CREATE FUNCTION public.list_workspace_members(
            p_workspace_id uuid,
            p_include_revoked boolean DEFAULT false,
            p_limit integer DEFAULT 50,
            p_offset integer DEFAULT 0
        )
        RETURNS TABLE (
            id uuid,
            user_id uuid,
            role text,
            status text,
            display_name text,
            email text,
            joined_at timestamptz,
            updated_at timestamptz,
            total_count bigint
        )
        LANGUAGE plpgsql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, public, pg_temp
        AS $$
        DECLARE
            v_actor_id uuid := NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid;
            v_ws_status text;
            v_actor_user_status text;
            v_actor_verified boolean;
            v_actor_role text;
            v_actor_mem_status text;
            v_see_email boolean;
            v_total bigint;
        BEGIN
            IF v_actor_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'AUTH_CONTEXT_REQUIRED';
            END IF;
            IF p_workspace_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_WORKSPACE_ID';
            END IF;
            IF p_limit IS NULL OR p_limit < 1 OR p_limit > 100 OR p_offset IS NULL OR p_offset < 0 THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_PAGINATION';
            END IF;

            SELECT w.status INTO v_ws_status FROM public.workspaces AS w WHERE w.id = p_workspace_id;
            IF NOT FOUND OR v_ws_status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;

            SELECT u.status, u.email_verified INTO v_actor_user_status, v_actor_verified
              FROM public.users AS u WHERE u.id = v_actor_id;
            IF NOT FOUND OR v_actor_user_status <> 'active' OR NOT v_actor_verified THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'ACCOUNT_NOT_ELIGIBLE';
            END IF;

            SELECT m.role, m.status INTO v_actor_role, v_actor_mem_status
              FROM public.workspace_memberships AS m
             WHERE m.workspace_id = p_workspace_id AND m.user_id = v_actor_id;
            IF NOT FOUND OR v_actor_mem_status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;

            v_see_email := v_actor_role IN ('owner', 'admin');
            IF COALESCE(p_include_revoked, false) AND NOT v_see_email THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'INSUFFICIENT_ROLE';
            END IF;

            SELECT count(*) INTO v_total
              FROM public.workspace_memberships AS m
             WHERE m.workspace_id = p_workspace_id
               AND (COALESCE(p_include_revoked, false) OR m.status = 'active');

            RETURN QUERY
            SELECT m.id,
                   m.user_id,
                   m.role,
                   m.status,
                   u.full_name AS display_name,
                   CASE WHEN v_see_email THEN u.email ELSE NULL END AS email,
                   m.created_at AS joined_at,
                   m.updated_at,
                   v_total AS total_count
              FROM public.workspace_memberships AS m
              JOIN public.users AS u ON u.id = m.user_id
             WHERE m.workspace_id = p_workspace_id
               AND (COALESCE(p_include_revoked, false) OR m.status = 'active')
             ORDER BY m.created_at ASC, m.id ASC
             LIMIT p_limit OFFSET p_offset;
        END;
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.list_workspace_members(uuid, boolean, integer, integer) "
        "FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.list_workspace_members(uuid, boolean, integer, integer) "
        "TO agentcloud_app"
    )
    op.execute(
        "ALTER FUNCTION public.list_workspace_members(uuid, boolean, integer, integer) "
        "OWNER TO agentcloud_security_definer"
    )

    # 13c. Function 8: get_workspace_member() (WR-C01: authorized member-by-ID lookup without 100-row cap).
    op.execute(
        """
        CREATE FUNCTION public.get_workspace_member(
            p_workspace_id uuid,
            p_member_id uuid
        )
        RETURNS TABLE (
            id uuid,
            user_id uuid,
            role text,
            status text,
            display_name text,
            email text,
            joined_at timestamptz,
            updated_at timestamptz
        )
        LANGUAGE plpgsql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, public, pg_temp
        AS $$
        DECLARE
            v_actor_id uuid := NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid;
            v_ws_status text;
            v_actor_user_status text;
            v_actor_verified boolean;
            v_actor_role text;
            v_actor_mem_status text;
            v_see_email boolean;
        BEGIN
            IF v_actor_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'AUTH_CONTEXT_REQUIRED';
            END IF;
            IF p_workspace_id IS NULL OR p_member_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_INPUT';
            END IF;

            SELECT w.status INTO v_ws_status FROM public.workspaces AS w WHERE w.id = p_workspace_id;
            IF NOT FOUND OR v_ws_status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;

            SELECT u.status, u.email_verified INTO v_actor_user_status, v_actor_verified
              FROM public.users AS u WHERE u.id = v_actor_id;
            IF NOT FOUND OR v_actor_user_status <> 'active' OR NOT v_actor_verified THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'ACCOUNT_NOT_ELIGIBLE';
            END IF;

            SELECT m.role, m.status INTO v_actor_role, v_actor_mem_status
              FROM public.workspace_memberships AS m
             WHERE m.workspace_id = p_workspace_id AND m.user_id = v_actor_id;
            IF NOT FOUND OR v_actor_mem_status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;

            v_see_email := v_actor_role IN ('owner', 'admin');

            RETURN QUERY
            SELECT m.id,
                   m.user_id,
                   m.role,
                   m.status,
                   u.full_name AS display_name,
                   CASE WHEN v_see_email THEN u.email ELSE NULL END AS email,
                   m.created_at AS joined_at,
                   m.updated_at
              FROM public.workspace_memberships AS m
              JOIN public.users AS u ON u.id = m.user_id
             WHERE m.workspace_id = p_workspace_id
               AND m.id = p_member_id
               AND (v_see_email OR m.status = 'active');
        END;
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.get_workspace_member(uuid, uuid) "
        "FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.get_workspace_member(uuid, uuid) "
        "TO agentcloud_app"
    )
    op.execute(
        "ALTER FUNCTION public.get_workspace_member(uuid, uuid) "
        "OWNER TO agentcloud_security_definer"
    )

    # 13d. Function 9: count_workspace_members() (WR-C02: authoritative total even on empty pages).
    op.execute(
        """
        CREATE FUNCTION public.count_workspace_members(
            p_workspace_id uuid,
            p_include_revoked boolean DEFAULT false
        )
        RETURNS bigint
        LANGUAGE plpgsql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, public, pg_temp
        AS $$
        DECLARE
            v_actor_id uuid := NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid;
            v_ws_status text;
            v_actor_user_status text;
            v_actor_verified boolean;
            v_actor_role text;
            v_actor_mem_status text;
            v_total bigint;
        BEGIN
            IF v_actor_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'AUTH_CONTEXT_REQUIRED';
            END IF;
            IF p_workspace_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_WORKSPACE_ID';
            END IF;

            SELECT w.status INTO v_ws_status FROM public.workspaces AS w WHERE w.id = p_workspace_id;
            IF NOT FOUND OR v_ws_status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;

            SELECT u.status, u.email_verified INTO v_actor_user_status, v_actor_verified
              FROM public.users AS u WHERE u.id = v_actor_id;
            IF NOT FOUND OR v_actor_user_status <> 'active' OR NOT v_actor_verified THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'ACCOUNT_NOT_ELIGIBLE';
            END IF;

            SELECT m.role, m.status INTO v_actor_role, v_actor_mem_status
              FROM public.workspace_memberships AS m
             WHERE m.workspace_id = p_workspace_id AND m.user_id = v_actor_id;
            IF NOT FOUND OR v_actor_mem_status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;

            IF COALESCE(p_include_revoked, false) AND v_actor_role NOT IN ('owner', 'admin') THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'INSUFFICIENT_ROLE';
            END IF;

            SELECT count(*) INTO v_total
              FROM public.workspace_memberships AS m
             WHERE m.workspace_id = p_workspace_id
               AND (COALESCE(p_include_revoked, false) OR m.status = 'active');

            RETURN v_total;
        END;
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.count_workspace_members(uuid, boolean) "
        "FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.count_workspace_members(uuid, boolean) "
        "TO agentcloud_app"
    )
    op.execute(
        "ALTER FUNCTION public.count_workspace_members(uuid, boolean) "
        "OWNER TO agentcloud_security_definer"
    )

    # 14. Revoke temporary CREATE privilege on public schema.
    op.execute("REVOKE CREATE ON SCHEMA public FROM agentcloud_security_definer")


def downgrade() -> None:
    # WR-B04: Refuse downgrade if any archived workspaces exist (never silently convert status).
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM public.workspaces WHERE status = 'archived') THEN
                RAISE EXCEPTION 'Cannot downgrade 20261214_0007 while archived workspaces exist';
            END IF;
        END;
        $$;
        """
    )

    # Drop the 9 workspace functions.
    op.execute("DROP FUNCTION IF EXISTS public.count_workspace_members(uuid, boolean)")
    op.execute("DROP FUNCTION IF EXISTS public.get_workspace_member(uuid, uuid)")
    op.execute("DROP FUNCTION IF EXISTS public.list_workspace_members(uuid, boolean, integer, integer)")
    op.execute("DROP FUNCTION IF EXISTS public.transfer_workspace_ownership(uuid, uuid)")
    op.execute("DROP FUNCTION IF EXISTS public.revoke_workspace_member(uuid, uuid)")
    op.execute("DROP FUNCTION IF EXISTS public.update_workspace_member_role(uuid, uuid, text)")
    op.execute("DROP FUNCTION IF EXISTS public.add_workspace_member(uuid, text, text)")
    op.execute("DROP FUNCTION IF EXISTS public.archive_workspace(uuid)")
    op.execute("DROP FUNCTION IF EXISTS public.update_workspace_details(uuid, text, text, text, smallint)")

    # Restore exact 20261211_0002 audit_events policies before dropping helper.
    op.execute("DROP POLICY IF EXISTS audit_events_user_insert ON public.audit_events")
    op.execute(
        """
        CREATE POLICY audit_events_user_insert ON public.audit_events
        FOR INSERT TO agentcloud_app
        WITH CHECK (
            actor_type = 'user'
            AND actor_user_id = NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid
            AND workspace_id IS NOT NULL
            AND public.is_active_workspace_member(workspace_id)
        )
        """
    )
    op.execute("DROP POLICY IF EXISTS audit_events_select ON public.audit_events")
    op.execute(
        """
        CREATE POLICY audit_events_select ON public.audit_events
        FOR SELECT TO agentcloud_app
        USING (public.is_active_workspace_member(workspace_id))
        """
    )
    op.execute("DROP FUNCTION IF EXISTS public.is_active_workspace_admin_or_owner(uuid)")

    # Revoke definer UPDATE grants and drop definer UPDATE policies.
    op.execute("DROP POLICY IF EXISTS memberships_definer_update ON public.workspace_memberships")
    op.execute(
        "REVOKE UPDATE (role, status, invited_by_user_id, updated_at) "
        "ON public.workspace_memberships FROM agentcloud_security_definer"
    )
    op.execute("DROP POLICY IF EXISTS workspaces_definer_update ON public.workspaces")
    op.execute(
        "REVOKE UPDATE (name, timezone, locale, fy_start_month, status, updated_at) "
        "ON public.workspaces FROM agentcloud_security_definer"
    )

    # Restore exact 20261211_0002 agentcloud_app UPDATE grant & RLS policy on public.workspaces.
    op.execute(
        "GRANT UPDATE (name, fy_start_month, timezone, locale, updated_at) "
        "ON public.workspaces TO agentcloud_app"
    )
    op.execute(
        """
        CREATE POLICY workspaces_owner_update ON public.workspaces
        FOR UPDATE TO agentcloud_app
        USING (public.is_active_workspace_owner(id))
        WITH CHECK (public.is_active_workspace_owner(id))
        """
    )

    # Restore exact 20261211_0001 ck_workspaces_status constraint.
    op.execute("ALTER TABLE public.workspaces DROP CONSTRAINT ck_workspaces_status")
    op.execute(
        """
        ALTER TABLE public.workspaces
        ADD CONSTRAINT ck_workspaces_status
        CHECK (status IN ('active', 'suspended', 'pending_deletion', 'deleted'))
        """
    )
