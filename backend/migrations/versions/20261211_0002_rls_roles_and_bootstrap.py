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
    # Restrict schema creation and table privileges for the runtime role.
    op.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
    op.execute("GRANT USAGE ON SCHEMA public TO agentcloud_app")
    op.execute("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC, agentcloud_app")

    # agent_catalogue: read-only reference for runtime role.
    op.execute("GRANT SELECT ON public.agent_catalogue TO agentcloud_app")

    # users: runtime role can only SELECT/UPDATE its own row (enforced by RLS);
    # inserts occur exclusively via public.upsert_identity_user().
    op.execute("GRANT SELECT, UPDATE ON public.users TO agentcloud_app")

    # workspaces: runtime role can only SELECT/UPDATE its active workspace (enforced by RLS);
    # inserts occur exclusively via public.create_workspace_with_owner().
    op.execute("GRANT SELECT, UPDATE ON public.workspaces TO agentcloud_app")

    # workspace_memberships: runtime role can SELECT/INSERT/UPDATE/DELETE within RLS scope.
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON public.workspace_memberships TO agentcloud_app"
    )

    # agent_entitlements: runtime role can SELECT only within RLS scope (no self-granting).
    op.execute("GRANT SELECT ON public.agent_entitlements TO agentcloud_app")

    # audit_events: append-only for runtime role (INSERT + SELECT only; no UPDATE/DELETE/TRUNCATE).
    op.execute("GRANT SELECT, INSERT ON public.audit_events TO agentcloud_app")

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
        )
        WITH CHECK (
            id = NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid
        )
        """
    )
    # Allow SECURITY DEFINER owner (agentcloud_migrator) to upsert users during identity sync.
    op.execute(
        """
        CREATE POLICY users_migrator_all ON public.users
        FOR ALL TO agentcloud_migrator
        USING (true)
        WITH CHECK (true)
        """
    )

    # workspaces policies
    op.execute(
        """
        CREATE POLICY workspaces_tenant_select ON public.workspaces
        FOR SELECT TO agentcloud_app
        USING (
            id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
            AND status <> 'deleted'
        )
        """
    )
    op.execute(
        """
        CREATE POLICY workspaces_tenant_update ON public.workspaces
        FOR UPDATE TO agentcloud_app
        USING (
            id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
            AND status = 'active'
        )
        WITH CHECK (
            id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
        )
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

    # workspace_memberships policies:
    # SELECT allows user's own memberships (for GET /workspaces before workspace context is set)
    # OR memberships within the active transaction-local workspace context.
    op.execute(
        """
        CREATE POLICY memberships_select ON public.workspace_memberships
        FOR SELECT TO agentcloud_app
        USING (
            workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
            OR user_id = NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid
        )
        """
    )
    op.execute(
        """
        CREATE POLICY memberships_tenant_write ON public.workspace_memberships
        FOR ALL TO agentcloud_app
        USING (
            workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
        )
        WITH CHECK (
            workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
        )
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

    # agent_entitlements policies
    op.execute(
        """
        CREATE POLICY entitlements_tenant_select ON public.agent_entitlements
        FOR SELECT TO agentcloud_app
        USING (
            workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
        )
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

    # audit_events policies
    op.execute(
        """
        CREATE POLICY audit_events_select ON public.audit_events
        FOR SELECT TO agentcloud_app
        USING (
            workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
        )
        """
    )
    op.execute(
        """
        CREATE POLICY audit_events_insert ON public.audit_events
        FOR INSERT TO agentcloud_app
        WITH CHECK (
            workspace_id IS NULL
            OR workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
        )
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

    # Hardened SECURITY DEFINER bootstrap functions (IS-01, IS-04).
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
        SET search_path = pg_catalog, public
        AS $$
        DECLARE
            v_user_id uuid;
            v_status text;
        BEGIN
            IF p_auth_provider IS NULL OR btrim(p_auth_provider) = '' THEN
                RAISE EXCEPTION 'auth_provider must be non-empty';
            END IF;
            IF p_provider_subject IS NULL OR btrim(p_provider_subject) = '' THEN
                RAISE EXCEPTION 'provider_subject must be non-empty';
            END IF;
            IF p_email IS NULL OR btrim(p_email) = '' THEN
                RAISE EXCEPTION 'email must be non-empty';
            END IF;

            v_status := CASE WHEN p_email_verified THEN 'active' ELSE 'pending_verification' END;

            INSERT INTO public.users (
                auth_provider, provider_subject, email, full_name, status, email_verified
            )
            VALUES (
                btrim(p_auth_provider),
                btrim(p_provider_subject),
                lower(btrim(p_email)),
                NULLIF(btrim(COALESCE(p_full_name, '')), ''),
                v_status,
                COALESCE(p_email_verified, false)
            )
            ON CONFLICT (auth_provider, provider_subject)
            WHERE auth_provider IS NOT NULL AND provider_subject IS NOT NULL
            DO UPDATE SET
                email = EXCLUDED.email,
                full_name = COALESCE(EXCLUDED.full_name, public.users.full_name),
                email_verified = public.users.email_verified OR EXCLUDED.email_verified,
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
        "REVOKE ALL ON FUNCTION public.upsert_identity_user(text, text, text, text, boolean) FROM PUBLIC"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.upsert_identity_user(text, text, text, text, boolean) TO agentcloud_app"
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
        SET search_path = pg_catalog, public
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

            INSERT INTO public.workspaces (
                name, slug, country_code, base_currency, timezone, locale, fy_start_month, created_by_user_id
            )
            VALUES (
                btrim(p_name),
                lower(btrim(p_slug)),
                upper(btrim(p_country_code)),
                upper(btrim(p_base_currency)),
                btrim(p_timezone),
                btrim(p_locale),
                p_fy_start_month,
                v_actor_user_id
            )
            RETURNING id INTO v_workspace_id;

            PERFORM pg_catalog.set_config('app.current_workspace_id', v_workspace_id::text, true);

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
                pg_catalog.jsonb_build_object('base_currency', upper(btrim(p_base_currency)))
            );

            RETURN v_workspace_id;
        END;
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.create_workspace_with_owner(text, text, char(2), char(3), text, text, smallint) FROM PUBLIC"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.create_workspace_with_owner(text, text, char(2), char(3), text, text, smallint) TO agentcloud_app"
    )


def downgrade() -> None:
    op.execute(
        "DROP FUNCTION IF EXISTS public.create_workspace_with_owner(text, text, char(2), char(3), text, text, smallint)"
    )
    op.execute(
        "DROP FUNCTION IF EXISTS public.upsert_identity_user(text, text, text, text, boolean)"
    )

    for table, policies in (
        ("audit_events", ("audit_events_select", "audit_events_insert", "audit_events_migrator_all")),
        ("agent_entitlements", ("entitlements_tenant_select", "entitlements_migrator_all")),
        (
            "workspace_memberships",
            ("memberships_select", "memberships_tenant_write", "memberships_migrator_all"),
        ),
        ("workspaces", ("workspaces_tenant_select", "workspaces_tenant_update", "workspaces_migrator_all")),
        ("users", ("users_self_select", "users_self_update", "users_migrator_all")),
    ):
        for policy in policies:
            op.execute(f"DROP POLICY IF EXISTS {policy} ON public.{table}")
        op.execute(f"ALTER TABLE public.{table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY")

    op.execute("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM agentcloud_app")
    op.execute("REVOKE USAGE ON SCHEMA public FROM agentcloud_app")
