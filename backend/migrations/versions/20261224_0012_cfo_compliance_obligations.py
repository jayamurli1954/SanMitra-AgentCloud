"""Phase R2 Slice 8 — CFO-12 statutory compliance obligations tracker.

Revision ID: 20261224_0012
Revises: 20261224_0011
Create Date: 2026-12-24

Adds workspace-scoped FORCE RLS table public.cfo_compliance_obligations.
Zero invented statutory deadlines or tax amounts; unknown due dates stay NULL
and are excluded from confirmed overdue counts. Zero DELETE granted to agentcloud_app.
"""

from __future__ import annotations

from alembic import op

revision = "20261224_0012"
down_revision = "20261224_0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE public.cfo_compliance_obligations (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            workspace_id uuid NOT NULL REFERENCES public.workspaces(id) ON DELETE RESTRICT,
            obligation_key text NOT NULL,
            category text NOT NULL,
            title text NOT NULL,
            authority_or_form text NULL,
            period_label text NOT NULL,
            applicability_status text NOT NULL DEFAULT 'pending_qualification',
            due_date date NULL,
            status text NOT NULL DEFAULT 'open',
            estimated_exposure_amount numeric(18, 2) NULL,
            currency text NOT NULL DEFAULT 'INR',
            qualified_reviewer_note text NULL,
            evidence_reference text NULL,
            created_by_user_id uuid NOT NULL REFERENCES public.users(id) ON DELETE RESTRICT,
            verified_by_user_id uuid NULL REFERENCES public.users(id) ON DELETE RESTRICT,
            verified_at timestamptz NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_cfo_compliance_ws_key UNIQUE (workspace_id, obligation_key),
            CONSTRAINT ck_cfo_co_key_nonempty CHECK (btrim(obligation_key) <> ''),
            CONSTRAINT ck_cfo_co_title_nonempty CHECK (btrim(title) <> ''),
            CONSTRAINT ck_cfo_co_category CHECK (category IN (
                'gst', 'tds_tcs', 'income_tax', 'payroll_labour',
                'corporate_mca', 'msme', 'fema', 'customs', 'other'
            )),
            CONSTRAINT ck_cfo_co_applicability CHECK (applicability_status IN (
                'applicable', 'not_applicable', 'pending_qualification'
            )),
            CONSTRAINT ck_cfo_co_status CHECK (status IN (
                'open', 'in_preparation', 'pending_ca_review',
                'filed_verified', 'waived_documented', 'not_applicable'
            )),
            CONSTRAINT ck_cfo_co_exposure_finite CHECK (
                estimated_exposure_amount IS NULL OR estimated_exposure_amount <> 'NaN'::numeric
            ),
            CONSTRAINT ck_cfo_co_currency_nonempty CHECK (btrim(currency) <> ''),
            CONSTRAINT ck_cfo_co_verified_consistency CHECK (
                status <> 'filed_verified'
                OR (verified_by_user_id IS NOT NULL AND verified_at IS NOT NULL)
            )
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_cfo_compliance_ws_status_due "
        "ON public.cfo_compliance_obligations (workspace_id, status, due_date)"
    )

    op.execute("ALTER TABLE public.cfo_compliance_obligations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.cfo_compliance_obligations FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY cfo_compliance_obligations_tenant_select ON public.cfo_compliance_obligations
            FOR SELECT TO agentcloud_app
            USING (
                workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
                AND public.is_active_entitled_cfo_reader(workspace_id)
            )
        """
    )
    op.execute(
        """
        CREATE POLICY cfo_compliance_obligations_tenant_insert ON public.cfo_compliance_obligations
            FOR INSERT TO agentcloud_app
            WITH CHECK (
                workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
                AND public.is_active_entitled_cfo_reader(workspace_id)
            )
        """
    )
    op.execute(
        """
        CREATE POLICY cfo_compliance_obligations_tenant_update ON public.cfo_compliance_obligations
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

    op.execute(
        "REVOKE ALL ON TABLE public.cfo_compliance_obligations FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON TABLE public.cfo_compliance_obligations TO agentcloud_app"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS public.cfo_compliance_obligations")
