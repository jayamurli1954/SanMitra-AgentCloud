"""Enable PostgreSQL RLS, least-privilege runtime grants, and hardened bootstrap functions.

Revision ID: 20261211_0002
Revises: 20261211_0001
Create Date: 2026-12-11
"""

from alembic import op

revision = "20261211_0002"
down_revision = "20261211_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Restrict schema creation and table privileges for PUBLIC and runtime roles.
    op.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
    op.execute(
        "GRANT USAGE ON SCHEMA public TO agentcloud_app, agentcloud_auth_sync, agentcloud_security_definer"
    )
    # Temporarily grant CREATE on public to agentcloud_security_definer only for ALTER FUNCTION OWNER TO,
    # then revoke it immediately after ownership transfer.
    op.execute("GRANT CREATE ON SCHEMA public TO agentcloud_security_definer")
    op.execute(
        "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC, agentcloud_app, agentcloud_auth_sync, agentcloud_security_definer"
    )

    # agent_catalogue: read-only reference for runtime role.
    op.execute("GRANT SELECT ON public.agent_catalogue TO agentcloud_app")

    # SR-01: Remove unrestricted table-level UPDATE on public.users.
    # Runtime role may SELECT its own row and UPDATE only non-security profile columns (full_name, updated_at).
    op.execute("GRANT SELECT ON public.users TO agentcloud_app")
    op.execute("GRANT UPDATE (full_name, updated_at) ON public.users TO agentcloud_app")

    # workspaces: runtime role can SELECT active workspace and UPDATE allowed config columns (Owner-only via RLS).
    op.execute("GRANT SELECT, UPDATE (name, fy_start_month, timezone, locale, updated_at) ON public.workspaces TO agentcloud_app")

    # SR-03: Owner-only MVP — runtime role has SELECT-only on workspace_memberships.
    # Ownership creation occurs atomically via public.create_workspace_with_owner().
    op.execute("GRANT SELECT ON public.workspace_memberships TO agentcloud_app")

    # agent_entitlements: runtime role can SELECT only within RLS scope (no self-granting).
    op.execute("GRANT SELECT ON public.agent_entitlements TO agentcloud_app")

    # SR-06: audit_events is append-only for runtime role (INSERT + SELECT only; no UPDATE/DELETE/TRUNCATE).
    op.execute("GRANT SELECT, INSERT ON public.audit_events TO agentcloud_app")

    # SR-04: Minimal privileges for dedicated NOLOGIN SECURITY DEFINER owner role (owns zero tables).
    op.execute("GRANT SELECT, INSERT, UPDATE ON public.users TO agentcloud_security_definer")
    op.execute("GRANT SELECT, INSERT ON public.workspaces TO agentcloud_security_definer")
    op.execute("GRANT SELECT, INSERT ON public.workspace_memberships TO agentcloud_security_definer")
    op.execute("GRANT INSERT ON public.audit_events TO agentcloud_security_definer")

    # Enable and force RLS on all tenant- and user-scoped tables.
    for table in (
        "users",
        "workspaces",
        "workspace_memberships",
        "agent_entitlements",
        "audit_events",
    ):
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")

    # SR-02 & SR-05: Membership-aware authorization helper owned by agentcloud_security_definer.
    op.execute(
        """
        CREATE FUNCTION public.is_active_workspace_member(p_workspace_id uuid)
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
                   AND w.id = p_workspace_id
                   AND w.status = 'active'
            );
        $$;
        """
    )
    op.execute("REVOKE ALL ON FUNCTION public.is_active_workspace_member(uuid) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.is_active_workspace_member(uuid) TO agentcloud_app")
    op.execute("ALTER FUNCTION public.is_active_workspace_member(uuid) OWNER TO agentcloud_security_definer")

    # FR-02: Active user + active workspace check for pre-workspace membership discovery.
    op.execute(
        """
        CREATE FUNCTION public.is_active_user_and_workspace(p_user_id uuid, p_workspace_id uuid)
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, public, pg_temp
        AS $$
            SELECT EXISTS (
                SELECT 1
                  FROM public.users AS u
                  JOIN public.workspaces AS w ON w.id = p_workspace_id
                 WHERE u.id = p_user_id
                   AND u.status = 'active'
                   AND u.email_verified = true
                   AND w.id = p_workspace_id
                   AND w.status = 'active'
            );
        $$;
        """
    )
    op.execute("REVOKE ALL ON FUNCTION public.is_active_user_and_workspace(uuid, uuid) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.is_active_user_and_workspace(uuid, uuid) TO agentcloud_app")
    op.execute(
        "ALTER FUNCTION public.is_active_user_and_workspace(uuid, uuid) OWNER TO agentcloud_security_definer"
    )

    # FR-03: Owner-only authorization helper for workspace configuration updates.
    op.execute(
        """
        CREATE FUNCTION public.is_active_workspace_owner(p_workspace_id uuid)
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
                   AND m.role = 'owner'
                   AND w.id = p_workspace_id
                   AND w.status = 'active'
            );
        $$;
        """
    )
    op.execute("REVOKE ALL ON FUNCTION public.is_active_workspace_owner(uuid) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.is_active_workspace_owner(uuid) TO agentcloud_app")
    op.execute("ALTER FUNCTION public.is_active_workspace_owner(uuid) OWNER TO agentcloud_security_definer")

    # users policies
    op.execute(
        """
        CREATE POLICY users_self_select ON public.users
        FOR SELECT TO agentcloud_app
        USING (
            id = NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid
        )
        """
    )
    op.execute(
        """
        CREATE POLICY users_self_update ON public.users
        FOR UPDATE TO agentcloud_app
        USING (
            id = NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid
            AND status = 'active'
        )
        WITH CHECK (
            id = NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid
            AND status = 'active'
        )
        """
    )
    op.execute(
        """
        CREATE POLICY users_definer_sync ON public.users
        FOR ALL TO agentcloud_security_definer
        USING (true)
        WITH CHECK (true)
        """
    )
    op.execute(
        """
        CREATE POLICY users_migrator_all ON public.users
        FOR ALL TO agentcloud_migrator
        USING (true)
        WITH CHECK (true)
        """
    )

    # workspaces policies (SR-02 + SR-05 + FR-03)
    op.execute(
        """
        CREATE POLICY workspaces_tenant_select ON public.workspaces
        FOR SELECT TO agentcloud_app
        USING (public.is_active_workspace_member(id))
        """
    )
    op.execute(
        """
        CREATE POLICY workspaces_owner_update ON public.workspaces
        FOR UPDATE TO agentcloud_app
        USING (public.is_active_workspace_owner(id))
        WITH CHECK (public.is_active_workspace_owner(id))
        """
    )
    op.execute(
        """
        CREATE POLICY workspaces_definer_insert ON public.workspaces
        FOR INSERT TO agentcloud_security_definer
        WITH CHECK (
            id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
        )
        """
    )
    op.execute(
        """
        CREATE POLICY workspaces_definer_select ON public.workspaces
        FOR SELECT TO agentcloud_security_definer
        USING (true)
        """
    )
    op.execute(
        """
        CREATE POLICY workspaces_migrator_all ON public.workspaces
        FOR ALL TO agentcloud_migrator
        USING (true)
        WITH CHECK (true)
        """
    )

    # workspace_memberships policies (SR-02 + SR-03 + FR-02):
    # Pre-workspace discovery requires active verified user AND active workspace.
    op.execute(
        """
        CREATE POLICY memberships_select ON public.workspace_memberships
        FOR SELECT TO agentcloud_app
        USING (
            (
                user_id = NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid
                AND status = 'active'
                AND public.is_active_user_and_workspace(user_id, workspace_id)
            )
            OR public.is_active_workspace_member(workspace_id)
        )
        """
    )
    op.execute(
        """
        CREATE POLICY memberships_definer_insert ON public.workspace_memberships
        FOR INSERT TO agentcloud_security_definer
        WITH CHECK (
            workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
        )
        """
    )
    op.execute(
        """
        CREATE POLICY memberships_definer_select ON public.workspace_memberships
        FOR SELECT TO agentcloud_security_definer
        USING (true)
        """
    )
    op.execute(
        """
        CREATE POLICY memberships_migrator_all ON public.workspace_memberships
        FOR ALL TO agentcloud_migrator
        USING (true)
        WITH CHECK (true)
        """
    )

    # agent_entitlements policies (SR-02 + SR-05)
    op.execute(
        """
        CREATE POLICY entitlements_tenant_select ON public.agent_entitlements
        FOR SELECT TO agentcloud_app
        USING (public.is_active_workspace_member(workspace_id))
        """
    )
    op.execute(
        """
        CREATE POLICY entitlements_migrator_all ON public.agent_entitlements
        FOR ALL TO agentcloud_migrator
        USING (true)
        WITH CHECK (true)
        """
    )

    # audit_events policies (SR-02 + SR-05 + SR-06)
    op.execute(
        """
        CREATE POLICY audit_events_select ON public.audit_events
        FOR SELECT TO agentcloud_app
        USING (public.is_active_workspace_member(workspace_id))
        """
    )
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
    op.execute(
        """
        CREATE POLICY audit_events_definer_insert ON public.audit_events
        FOR INSERT TO agentcloud_security_definer
        WITH CHECK (true)
        """
    )
    op.execute(
        """
        CREATE POLICY audit_events_migrator_all ON public.audit_events
        FOR ALL TO agentcloud_migrator
        USING (true)
        WITH CHECK (true)
        """
    )

    # FR-01: upsert_identity_user() executable ONLY by dedicated agentcloud_auth_sync role.
    op.execute(
        """
        CREATE FUNCTION public.upsert_identity_user(
            p_auth_provider text,
            p_provider_subject text,
            p_email text,
            p_full_name text,
            p_email_verified boolean
        )
        RETURNS uuid
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public, pg_temp
        AS $$
        DECLARE
            v_user_id uuid;
            v_status text;
        BEGIN
            IF p_auth_provider IS NULL OR pg_catalog.btrim(p_auth_provider) = '' THEN
                RAISE EXCEPTION 'auth_provider must be non-empty';
            END IF;
            IF p_provider_subject IS NULL OR pg_catalog.btrim(p_provider_subject) = '' THEN
                RAISE EXCEPTION 'provider_subject must be non-empty';
            END IF;
            IF p_email IS NULL OR pg_catalog.btrim(p_email) = '' THEN
                RAISE EXCEPTION 'email must be non-empty';
            END IF;

            v_status := CASE WHEN p_email_verified THEN 'active' ELSE 'pending_verification' END;

            INSERT INTO public.users (
                auth_provider, provider_subject, email, full_name, status, email_verified
            )
            VALUES (
                pg_catalog.btrim(p_auth_provider),
                pg_catalog.btrim(p_provider_subject),
                pg_catalog.lower(pg_catalog.btrim(p_email)),
                NULLIF(pg_catalog.btrim(COALESCE(p_full_name, '')), ''),
                v_status,
                COALESCE(p_email_verified, false)
            )
            ON CONFLICT (auth_provider, provider_subject)
            WHERE auth_provider IS NOT NULL AND provider_subject IS NOT NULL
            DO UPDATE SET
                email = EXCLUDED.email,
                full_name = COALESCE(EXCLUDED.full_name, public.users.full_name),
                email_verified = public.users.email_verified OR EXCLUDED.email_verified,
                -- SR-07: Never reactivate suspended or deleted accounts via identity sync.
                status = CASE
                    WHEN public.users.status IN ('suspended', 'deleted') THEN public.users.status
                    WHEN EXCLUDED.email_verified THEN 'active'
                    ELSE public.users.status
                END,
                updated_at = pg_catalog.now()
            RETURNING id INTO v_user_id;

            RETURN v_user_id;
        END;
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.upsert_identity_user(text, text, text, text, boolean) FROM PUBLIC, agentcloud_app"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.upsert_identity_user(text, text, text, text, boolean) TO agentcloud_auth_sync"
    )
    op.execute(
        "ALTER FUNCTION public.upsert_identity_user(text, text, text, text, boolean) OWNER TO agentcloud_security_definer"
    )

    op.execute(
        """
        CREATE FUNCTION public.create_workspace_with_owner(
            p_name text,
            p_slug text,
            p_country_code char(2) DEFAULT 'IN',
            p_base_currency char(3) DEFAULT 'INR',
            p_timezone text DEFAULT 'Asia/Kolkata',
            p_locale text DEFAULT 'en-IN',
            p_fy_start_month smallint DEFAULT 4
        )
        RETURNS uuid
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public, pg_temp
        AS $$
        DECLARE
            v_actor_user_id uuid;
            v_user_status text;
            v_email_verified boolean;
            v_workspace_id uuid;
        BEGIN
            -- IS-04: Derive actor strictly from transaction-local context, never client payload.
            v_actor_user_id := NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid;
            IF v_actor_user_id IS NULL THEN
                RAISE EXCEPTION 'Authenticated user context (app.current_user_id) is required';
            END IF;

            SELECT status, email_verified
              INTO v_user_status, v_email_verified
              FROM public.users
             WHERE id = v_actor_user_id;

            IF NOT FOUND THEN
                RAISE EXCEPTION 'Authenticated user does not exist';
            END IF;
            IF v_user_status <> 'active' OR NOT v_email_verified THEN
                RAISE EXCEPTION 'User must be active and email-verified to create a workspace';
            END IF;

            v_workspace_id := gen_random_uuid();
            PERFORM pg_catalog.set_config('app.current_workspace_id', v_workspace_id::text, true);

            INSERT INTO public.workspaces (
                id, name, slug, country_code, base_currency, timezone, locale, fy_start_month, created_by_user_id
            )
            VALUES (
                v_workspace_id,
                pg_catalog.btrim(p_name),
                pg_catalog.lower(pg_catalog.btrim(p_slug)),
                pg_catalog.upper(pg_catalog.btrim(p_country_code)),
                pg_catalog.upper(pg_catalog.btrim(p_base_currency)),
                pg_catalog.btrim(p_timezone),
                pg_catalog.btrim(p_locale),
                p_fy_start_month,
                v_actor_user_id
            );

            INSERT INTO public.workspace_memberships (
                workspace_id, user_id, role, status, invited_by_user_id
            )
            VALUES (
                v_workspace_id, v_actor_user_id, 'owner', 'active', v_actor_user_id
            );

            INSERT INTO public.audit_events (
                workspace_id, actor_user_id, actor_type, event_type, target_type, target_id, outcome, metadata_sanitized
            )
            VALUES (
                v_workspace_id,
                v_actor_user_id,
                'user',
                'workspace.created',
                'workspace',
                v_workspace_id,
                'success',
                pg_catalog.jsonb_build_object('base_currency', pg_catalog.upper(pg_catalog.btrim(p_base_currency)))
            );

            RETURN v_workspace_id;
        END;
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.create_workspace_with_owner(text, text, char(2), char(3), text, text, smallint) FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.create_workspace_with_owner(text, text, char(2), char(3), text, text, smallint) TO agentcloud_app"
    )
    op.execute(
        "ALTER FUNCTION public.create_workspace_with_owner(text, text, char(2), char(3), text, text, smallint) OWNER TO agentcloud_security_definer"
    )
    op.execute("REVOKE CREATE ON SCHEMA public FROM agentcloud_security_definer")


def downgrade() -> None:
    op.execute(
        "DROP FUNCTION IF EXISTS public.create_workspace_with_owner(text, text, char(2), char(3), text, text, smallint)"
    )
    op.execute(
        "DROP FUNCTION IF EXISTS public.upsert_identity_user(text, text, text, text, boolean)"
    )

    for table, policies in (
        (
            "audit_events",
            (
                "audit_events_select",
                "audit_events_user_insert",
                "audit_events_definer_insert",
                "audit_events_migrator_all",
            ),
        ),
        ("agent_entitlements", ("entitlements_tenant_select", "entitlements_migrator_all")),
        (
            "workspace_memberships",
            (
                "memberships_select",
                "memberships_definer_insert",
                "memberships_definer_select",
                "memberships_migrator_all",
            ),
        ),
        (
            "workspaces",
            (
                "workspaces_tenant_select",
                "workspaces_owner_update",
                "workspaces_definer_insert",
                "workspaces_definer_select",
                "workspaces_migrator_all",
            ),
        ),
        (
            "users",
            ("users_self_select", "users_self_update", "users_definer_sync", "users_migrator_all"),
        ),
    ):
        for policy in policies:
            op.execute(f"DROP POLICY IF EXISTS {policy} ON public.{table}")
        op.execute(f"ALTER TABLE public.{table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY")

    op.execute("DROP FUNCTION IF EXISTS public.is_active_workspace_owner(uuid)")
    op.execute("DROP FUNCTION IF EXISTS public.is_active_user_and_workspace(uuid, uuid)")
    op.execute("DROP FUNCTION IF EXISTS public.is_active_workspace_member(uuid)")
    op.execute(
        "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM agentcloud_app, agentcloud_auth_sync, agentcloud_security_definer"
    )
    op.execute(
        "REVOKE USAGE ON SCHEMA public FROM agentcloud_app, agentcloud_auth_sync, agentcloud_security_definer"
    )
