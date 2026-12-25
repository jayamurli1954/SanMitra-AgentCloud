"""Forward migration — CFO writer RLS guard, Infinity CHECK guards, and migrator policies.

Revision ID: 20261225_0013
Revises: 20261224_0012
Create Date: 2026-12-25

Hardens migrations 20261224_0011 and 20261224_0012 without rewriting merged history:
1. Adds SECURITY DEFINER helper public.is_active_entitled_cfo_writer(uuid) restricting
   writes to owner/admin/analyst (excluding viewer) under identical active/entitled checks.
2. Tightens INSERT and UPDATE RLS policies for agentcloud_app on all 4 CFO tables
   (cfo_warning_signals, cfo_management_actions, cfo_action_history, cfo_compliance_obligations)
   to require is_active_entitled_cfo_writer(workspace_id).
3. Adds migrator_all policies matching migration 20261214_0009 so agentcloud_migrator
   maintenance/cleanup works cleanly while keeping agentcloud_app at zero DELETE privilege.
4. Strengthens finite monetary CHECK constraints on cfo_management_actions and
   cfo_compliance_obligations to reject 'NaN', 'Infinity', and '-Infinity'.
"""

from __future__ import annotations

from alembic import op

revision = "20261225_0013"
down_revision = "20261224_0012"
branch_labels = None
depends_on = None

_INSERT_TABLES = (
    "cfo_warning_signals",
    "cfo_management_actions",
    "cfo_action_history",
    "cfo_compliance_obligations",
)
_UPDATE_TABLES = (
    "cfo_warning_signals",
    "cfo_management_actions",
    "cfo_compliance_obligations",
)


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION public.is_active_entitled_cfo_writer(p_workspace_id uuid)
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
                  JOIN public.agent_catalogue AS c ON c.agent_key = 'cfo_agent' AND c.status = 'active'
                  JOIN public.agent_entitlements AS e ON e.workspace_id = w.id AND e.agent_id = c.id
                 WHERE p_workspace_id IS NOT NULL
                   AND p_workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
                   AND u.id = NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid
                   AND u.status = 'active'
                   AND u.email_verified = true
                   AND w.id = p_workspace_id
                   AND w.status = 'active'
                   AND m.workspace_id = p_workspace_id
                   AND m.status = 'active'
                   AND m.role IN ('owner', 'admin', 'analyst')
                   AND e.status IN ('trial', 'active')
                   AND e.valid_from <= pg_catalog.now()
                   AND (e.valid_until IS NULL OR e.valid_until > pg_catalog.now())
            );
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.is_active_entitled_cfo_writer(uuid) "
        "FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.is_active_entitled_cfo_writer(uuid) "
        "TO agentcloud_app"
    )
    op.execute(
        "GRANT CREATE ON SCHEMA public TO agentcloud_security_definer"
    )
    op.execute(
        "ALTER FUNCTION public.is_active_entitled_cfo_writer(uuid) "
        "OWNER TO agentcloud_security_definer"
    )
    op.execute(
        "REVOKE CREATE ON SCHEMA public FROM agentcloud_security_definer"
    )

    for tbl in _INSERT_TABLES:
        op.execute(f"DROP POLICY IF EXISTS {tbl}_tenant_insert ON public.{tbl}")
        op.execute(
            f"""
            CREATE POLICY {tbl}_tenant_insert ON public.{tbl}
                FOR INSERT TO agentcloud_app
                WITH CHECK (
                    workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
                    AND public.is_active_entitled_cfo_writer(workspace_id)
                )
            """
        )
        op.execute(f"DROP POLICY IF EXISTS {tbl}_migrator_all ON public.{tbl}")
        op.execute(
            f"""
            CREATE POLICY {tbl}_migrator_all ON public.{tbl}
                FOR ALL TO agentcloud_migrator
                USING (true)
                WITH CHECK (true)
            """
        )

    for tbl in _UPDATE_TABLES:
        op.execute(f"DROP POLICY IF EXISTS {tbl}_tenant_update ON public.{tbl}")
        op.execute(
            f"""
            CREATE POLICY {tbl}_tenant_update ON public.{tbl}
                FOR UPDATE TO agentcloud_app
                USING (
                    workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
                    AND public.is_active_entitled_cfo_writer(workspace_id)
                )
                WITH CHECK (
                    workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
                    AND public.is_active_entitled_cfo_writer(workspace_id)
                )
            """
        )

    # Strengthen finite numeric CHECK constraints to reject Infinity and -Infinity alongside NaN.
    op.execute("ALTER TABLE public.cfo_management_actions DROP CONSTRAINT ck_cfo_ma_expected_finite")
    op.execute(
        "ALTER TABLE public.cfo_management_actions ADD CONSTRAINT ck_cfo_ma_expected_finite CHECK ("
        "expected_impact_amount IS NULL OR expected_impact_amount NOT IN "
        "('NaN'::numeric, 'Infinity'::numeric, '-Infinity'::numeric))"
    )
    op.execute("ALTER TABLE public.cfo_management_actions DROP CONSTRAINT ck_cfo_ma_verified_finite")
    op.execute(
        "ALTER TABLE public.cfo_management_actions ADD CONSTRAINT ck_cfo_ma_verified_finite CHECK ("
        "verified_outcome_amount IS NULL OR verified_outcome_amount NOT IN "
        "('NaN'::numeric, 'Infinity'::numeric, '-Infinity'::numeric))"
    )
    op.execute("ALTER TABLE public.cfo_compliance_obligations DROP CONSTRAINT ck_cfo_co_exposure_finite")
    op.execute(
        "ALTER TABLE public.cfo_compliance_obligations ADD CONSTRAINT ck_cfo_co_exposure_finite CHECK ("
        "estimated_exposure_amount IS NULL OR estimated_exposure_amount NOT IN "
        "('NaN'::numeric, 'Infinity'::numeric, '-Infinity'::numeric))"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE public.cfo_compliance_obligations DROP CONSTRAINT ck_cfo_co_exposure_finite")
    op.execute(
        "ALTER TABLE public.cfo_compliance_obligations ADD CONSTRAINT ck_cfo_co_exposure_finite CHECK ("
        "estimated_exposure_amount IS NULL OR estimated_exposure_amount <> 'NaN'::numeric)"
    )
    op.execute("ALTER TABLE public.cfo_management_actions DROP CONSTRAINT ck_cfo_ma_verified_finite")
    op.execute(
        "ALTER TABLE public.cfo_management_actions ADD CONSTRAINT ck_cfo_ma_verified_finite CHECK ("
        "verified_outcome_amount IS NULL OR verified_outcome_amount <> 'NaN'::numeric)"
    )
    op.execute("ALTER TABLE public.cfo_management_actions DROP CONSTRAINT ck_cfo_ma_expected_finite")
    op.execute(
        "ALTER TABLE public.cfo_management_actions ADD CONSTRAINT ck_cfo_ma_expected_finite CHECK ("
        "expected_impact_amount IS NULL OR expected_impact_amount <> 'NaN'::numeric)"
    )

    for tbl in _UPDATE_TABLES:
        op.execute(f"DROP POLICY IF EXISTS {tbl}_tenant_update ON public.{tbl}")
        op.execute(
            f"""
            CREATE POLICY {tbl}_tenant_update ON public.{tbl}
                FOR UPDATE TO agentcloud_app
                USING (
                    workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
                    AND public.is_active_entitled_cfo_reader(workspace_id)
                )
                WITH CHECK (
                    workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
                    AND public.is_active_entitled_cfo_reader(workspace_id)
                )
            """
        )

    for tbl in _INSERT_TABLES:
        op.execute(f"DROP POLICY IF EXISTS {tbl}_migrator_all ON public.{tbl}")
        op.execute(f"DROP POLICY IF EXISTS {tbl}_tenant_insert ON public.{tbl}")
        op.execute(
            f"""
            CREATE POLICY {tbl}_tenant_insert ON public.{tbl}
                FOR INSERT TO agentcloud_app
                WITH CHECK (
                    workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
                    AND public.is_active_entitled_cfo_reader(workspace_id)
                )
            """
        )

    op.execute("DROP FUNCTION IF EXISTS public.is_active_entitled_cfo_writer(uuid)")
