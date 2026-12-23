"""Phase R2 Slice 1 — CFO-17 early-warning signals & CFO-18 action management persistence.

Revision ID: 20261224_0011
Revises: 20261214_0010
Create Date: 2026-12-24

Adds three workspace-scoped FORCE RLS tables:
1. public.cfo_warning_signals       (CFO-17 idempotent episode tracking)
2. public.cfo_management_actions    (CFO-18 recommendation/task/outcome lifecycle + CR-18-04 self-approval guard)
3. public.cfo_action_history        (CFO-18 append-only transition & audit trail)

Zero DELETE privileges are granted to agentcloud_app so history remains immutable.
"""

from __future__ import annotations

from alembic import op

revision = "20261224_0011"
down_revision = "20261214_0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE public.cfo_warning_signals (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            workspace_id uuid NOT NULL REFERENCES public.workspaces(id) ON DELETE RESTRICT,
            source_upload_id uuid NOT NULL REFERENCES public.financial_uploads(id) ON DELETE RESTRICT,
            episode_key text NOT NULL,
            signal_code text NOT NULL,
            severity text NOT NULL,
            readiness_state text NOT NULL DEFAULT 'verified',
            status text NOT NULL DEFAULT 'detected',
            observed_value text NOT NULL,
            threshold_rule text NOT NULL,
            risk_policy_version text NOT NULL,
            as_of_date date NOT NULL,
            evaluation_date date NOT NULL,
            rationale text NOT NULL,
            lineage_json jsonb NOT NULL DEFAULT '{}'::jsonb,
            acknowledged_by_user_id uuid NULL REFERENCES public.users(id) ON DELETE RESTRICT,
            acknowledged_at timestamptz NULL,
            created_by_user_id uuid NOT NULL REFERENCES public.users(id) ON DELETE RESTRICT,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_cfo_warning_signals_ws_episode UNIQUE (workspace_id, episode_key),
            CONSTRAINT ck_cfo_ws_episode_nonempty CHECK (btrim(episode_key) <> ''),
            CONSTRAINT ck_cfo_ws_code_nonempty CHECK (btrim(signal_code) <> ''),
            CONSTRAINT ck_cfo_ws_severity CHECK (severity IN ('info', 'low', 'medium', 'high', 'critical')),
            CONSTRAINT ck_cfo_ws_readiness CHECK (readiness_state IN ('verified', 'conditional', 'incomplete', 'blocked')),
            CONSTRAINT ck_cfo_ws_status CHECK (status IN (
                'detected', 'acknowledged', 'in_review', 'actioned',
                'resolved_pending_verification', 'closed', 'reopened'
            )),
            CONSTRAINT ck_cfo_ws_ack_consistency CHECK (
                (acknowledged_by_user_id IS NULL AND acknowledged_at IS NULL)
                OR (acknowledged_by_user_id IS NOT NULL AND acknowledged_at IS NOT NULL)
            )
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_cfo_warning_signals_ws_status_sev "
        "ON public.cfo_warning_signals (workspace_id, status, severity)"
    )
    op.execute(
        "CREATE INDEX ix_cfo_warning_signals_ws_upload "
        "ON public.cfo_warning_signals (workspace_id, source_upload_id)"
    )

    op.execute(
        """
        CREATE TABLE public.cfo_management_actions (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            workspace_id uuid NOT NULL REFERENCES public.workspaces(id) ON DELETE RESTRICT,
            source_upload_id uuid NOT NULL REFERENCES public.financial_uploads(id) ON DELETE RESTRICT,
            warning_signal_id uuid NULL REFERENCES public.cfo_warning_signals(id) ON DELETE RESTRICT,
            action_key text NOT NULL,
            action_code text NOT NULL,
            title text NOT NULL,
            description text NOT NULL,
            priority text NOT NULL,
            recommendation_state text NOT NULL DEFAULT 'awaiting_decision',
            task_state text NOT NULL DEFAULT 'awaiting_acceptance',
            outcome_state text NOT NULL DEFAULT 'immature',
            owner_user_id uuid NULL REFERENCES public.users(id) ON DELETE RESTRICT,
            independent_reviewer_user_id uuid NULL REFERENCES public.users(id) ON DELETE RESTRICT,
            original_due_date date NULL,
            current_due_date date NULL,
            work_completed_date date NULL,
            completion_claimed_at timestamptz NULL,
            evidence_accepted_at timestamptz NULL,
            closed_at timestamptz NULL,
            evidence_reference text NULL,
            outcome_note text NULL,
            expected_impact_amount numeric(18, 2) NULL,
            verified_outcome_amount numeric(18, 2) NULL,
            currency text NOT NULL DEFAULT 'INR',
            lineage_json jsonb NOT NULL DEFAULT '{}'::jsonb,
            created_by_user_id uuid NOT NULL REFERENCES public.users(id) ON DELETE RESTRICT,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_cfo_management_actions_ws_key UNIQUE (workspace_id, action_key),
            CONSTRAINT ck_cfo_ma_key_nonempty CHECK (btrim(action_key) <> ''),
            CONSTRAINT ck_cfo_ma_code_nonempty CHECK (btrim(action_code) <> ''),
            CONSTRAINT ck_cfo_ma_title_nonempty CHECK (btrim(title) <> ''),
            CONSTRAINT ck_cfo_ma_priority CHECK (priority IN ('low', 'medium', 'high', 'critical')),
            CONSTRAINT ck_cfo_ma_rec_state CHECK (recommendation_state IN (
                'awaiting_decision', 'approved', 'deferred', 'rejected'
            )),
            CONSTRAINT ck_cfo_ma_task_state CHECK (task_state IN (
                'awaiting_acceptance', 'active', 'blocked', 'completion_claimed',
                'returned', 'independently_verified', 'closed', 'cancelled', 'reopened'
            )),
            CONSTRAINT ck_cfo_ma_outcome_state CHECK (outcome_state IN (
                'immature', 'unverified', 'verified_favourable',
                'verified_adverse', 'unchanged', 'disputed'
            )),
            CONSTRAINT ck_cfo_ma_expected_finite CHECK (
                expected_impact_amount IS NULL OR expected_impact_amount <> 'NaN'::numeric
            ),
            CONSTRAINT ck_cfo_ma_verified_finite CHECK (
                verified_outcome_amount IS NULL OR verified_outcome_amount <> 'NaN'::numeric
            ),
            CONSTRAINT ck_cfo_ma_rejected_not_completed CHECK (
                recommendation_state <> 'rejected'
                OR task_state IN ('awaiting_acceptance', 'cancelled')
            ),
            CONSTRAINT ck_cfo_ma_independent_closure CHECK (
                task_state NOT IN ('independently_verified', 'closed')
                OR (
                    independent_reviewer_user_id IS NOT NULL
                    AND (owner_user_id IS NULL OR independent_reviewer_user_id <> owner_user_id)
                )
            ),
            CONSTRAINT ck_cfo_ma_currency_nonempty CHECK (btrim(currency) <> '')
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_cfo_management_actions_ws_task "
        "ON public.cfo_management_actions (workspace_id, task_state, priority)"
    )
    op.execute(
        "CREATE INDEX ix_cfo_management_actions_ws_upload "
        "ON public.cfo_management_actions (workspace_id, source_upload_id)"
    )

    op.execute(
        """
        CREATE TABLE public.cfo_action_history (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            workspace_id uuid NOT NULL REFERENCES public.workspaces(id) ON DELETE RESTRICT,
            action_id uuid NOT NULL REFERENCES public.cfo_management_actions(id) ON DELETE RESTRICT,
            actor_user_id uuid NOT NULL REFERENCES public.users(id) ON DELETE RESTRICT,
            transition_type text NOT NULL,
            old_value_json jsonb NOT NULL DEFAULT '{}'::jsonb,
            new_value_json jsonb NOT NULL DEFAULT '{}'::jsonb,
            reason text NOT NULL,
            effective_at timestamptz NOT NULL DEFAULT now(),
            recorded_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_cfo_ah_reason_nonempty CHECK (btrim(reason) <> ''),
            CONSTRAINT ck_cfo_ah_transition_type CHECK (transition_type IN (
                'created', 'recommendation_decided', 'owner_assigned',
                'task_state_changed', 'outcome_recorded', 'due_date_revised',
                'warning_linked'
            ))
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_cfo_action_history_ws_action "
        "ON public.cfo_action_history (workspace_id, action_id, recorded_at DESC)"
    )

    # Enable and FORCE Row-Level Security on all 3 tables.
    for tbl in ("cfo_warning_signals", "cfo_management_actions", "cfo_action_history"):
        op.execute(f"ALTER TABLE public.{tbl} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE public.{tbl} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {tbl}_tenant_select ON public.{tbl}
                FOR SELECT TO agentcloud_app
                USING (
                    workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
                    AND public.is_active_entitled_cfo_reader(workspace_id)
                )
            """
        )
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

    for tbl in ("cfo_warning_signals", "cfo_management_actions"):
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

    # Grants: least privilege, no DELETE granted to agentcloud_app.
    op.execute(
        "REVOKE ALL ON TABLE public.cfo_warning_signals, public.cfo_management_actions, public.cfo_action_history "
        "FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON TABLE public.cfo_warning_signals, public.cfo_management_actions "
        "TO agentcloud_app"
    )
    op.execute(
        "GRANT SELECT, INSERT ON TABLE public.cfo_action_history TO agentcloud_app"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS public.cfo_action_history")
    op.execute("DROP TABLE IF EXISTS public.cfo_management_actions")
    op.execute("DROP TABLE IF EXISTS public.cfo_warning_signals")
