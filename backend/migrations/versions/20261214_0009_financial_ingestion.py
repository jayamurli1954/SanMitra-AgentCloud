"""Phase 3C.2 financial ingestion tables, FORCE RLS, and audited SECURITY DEFINER write path.

Revision ID: 20261214_0009
Revises: 20261214_0008
Create Date: 2026-12-14

Implements CD-03, CD-04, CD-05, CD-06, CD-07:
- Three new FORCE RLS tables (total 9 FORCE RLS tables):
  - public.financial_uploads (immutable accepted snapshots, metadata, lineage, C-02 reconciliation)
  - public.financial_snapshot_items (tenant-safe composite FK, C-01 due_date_status, NUMERIC(18,2))
  - public.financial_validation_issues (tenant-safe composite FK, structured errors/warnings)
- Zero direct INSERT/UPDATE/DELETE grants for agentcloud_app (SELECT only).
- Narrow SECURITY DEFINER public.record_financial_upload(...) owned by agentcloud_security_definer
  (rolbypassrls=False, search_path=pg_catalog, public, pg_temp) that locks workspaces FOR UPDATE,
  re-validates active/verified user + active workspace + active membership (owner/admin/analyst) +
  active cfo_agent catalogue + valid trial/active entitlement, enforces workspace-scoped SHA-256
  idempotency for accepted uploads, inserts normalized records & issues, and writes mandatory
  same-transaction audit_events (no raw financial values in audit metadata).
- Extends audit_events_user_insert to block fabricated financial.* events from agentcloud_app.
- Downgrade refuses if accepted financial snapshots exist (no silent destruction).
"""

from alembic import op

revision = "20261214_0009"
down_revision = "20261214_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Create financial_uploads (immutable snapshots + Summary + reconciliation metadata).
    op.execute(
        """
        CREATE TABLE public.financial_uploads (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            workspace_id uuid NOT NULL REFERENCES public.workspaces(id) ON DELETE RESTRICT,
            uploaded_by_user_id uuid NOT NULL REFERENCES public.users(id) ON DELETE RESTRICT,
            version_number integer NOT NULL CHECK (version_number >= 1),
            content_sha256 text NOT NULL CHECK (content_sha256 ~ '^[0-9a-f]{64}$'),
            sanitized_filename text NOT NULL CHECK (char_length(btrim(sanitized_filename)) BETWEEN 1 AND 255),
            contract_version text NOT NULL CHECK (char_length(btrim(contract_version)) BETWEEN 1 AND 32),
            parser_version text NOT NULL CHECK (char_length(btrim(parser_version)) BETWEEN 1 AND 32),
            status text NOT NULL CHECK (status IN ('accepted', 'rejected')),
            report_eligible boolean NOT NULL DEFAULT false,
            company_id text CHECK (company_id IS NULL OR char_length(btrim(company_id)) BETWEEN 1 AND 80),
            company_name text CHECK (company_name IS NULL OR char_length(btrim(company_name)) BETWEEN 1 AND 160),
            as_of_date date,
            financial_year_start date,
            currency text CHECK (currency IS NULL OR currency = 'INR'),
            cash_and_bank numeric(18, 2) CHECK (cash_and_bank IS NULL OR cash_and_bank >= 0),
            income_fytd numeric(18, 2) CHECK (income_fytd IS NULL OR income_fytd >= 0),
            expense_fytd numeric(18, 2) CHECK (expense_fytd IS NULL OR expense_fytd >= 0),
            gst_payable numeric(18, 2) CHECK (gst_payable IS NULL OR gst_payable >= 0),
            gst_registration_type text CHECK (
                gst_registration_type IS NULL
                OR gst_registration_type IN ('regular', 'composition', 'unregistered')
            ),
            ar_control_total numeric(18, 2) CHECK (ar_control_total IS NULL OR ar_control_total >= 0),
            ap_control_total numeric(18, 2) CHECK (ap_control_total IS NULL OR ap_control_total >= 0),
            ar_detail_total numeric(18, 2) NOT NULL DEFAULT 0 CHECK (ar_detail_total >= 0),
            ap_detail_total numeric(18, 2) NOT NULL DEFAULT 0 CHECK (ap_detail_total >= 0),
            ar_reconciliation_status text NOT NULL CHECK (
                ar_reconciliation_status IN (
                    'reconciled', 'not_independently_reconciled', 'reconciliation_failed', 'not_evaluated'
                )
            ),
            ap_reconciliation_status text NOT NULL CHECK (
                ap_reconciliation_status IN (
                    'reconciled', 'not_independently_reconciled', 'reconciliation_failed', 'not_evaluated'
                )
            ),
            ar_item_count integer NOT NULL DEFAULT 0 CHECK (ar_item_count >= 0),
            ap_item_count integer NOT NULL DEFAULT 0 CHECK (ap_item_count >= 0),
            ar_due_date_unknown_count integer NOT NULL DEFAULT 0 CHECK (ar_due_date_unknown_count >= 0),
            ar_due_date_unknown_total numeric(18, 2) NOT NULL DEFAULT 0 CHECK (ar_due_date_unknown_total >= 0),
            ap_due_date_unknown_count integer NOT NULL DEFAULT 0 CHECK (ap_due_date_unknown_count >= 0),
            ap_due_date_unknown_total numeric(18, 2) NOT NULL DEFAULT 0 CHECK (ap_due_date_unknown_total >= 0),
            summary_lineage jsonb NOT NULL DEFAULT '{}'::jsonb,
            raw_file_retained boolean NOT NULL DEFAULT false CHECK (raw_file_retained = false),
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_financial_uploads_id_workspace UNIQUE (id, workspace_id),
            CONSTRAINT uq_financial_uploads_workspace_version UNIQUE (workspace_id, version_number),
            CONSTRAINT ck_financial_uploads_accepted_required CHECK (
                status <> 'accepted'
                OR (
                    company_id IS NOT NULL
                    AND company_name IS NOT NULL
                    AND as_of_date IS NOT NULL
                    AND currency = 'INR'
                    AND cash_and_bank IS NOT NULL
                    AND ar_reconciliation_status <> 'not_evaluated'
                    AND ap_reconciliation_status <> 'not_evaluated'
                )
            ),
            CONSTRAINT ck_financial_uploads_report_eligible CHECK (
                report_eligible = (
                    status = 'accepted'
                    AND ar_reconciliation_status <> 'reconciliation_failed'
                    AND ap_reconciliation_status <> 'reconciliation_failed'
                )
            )
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX ux_financial_uploads_ws_sha256_accepted
        ON public.financial_uploads (workspace_id, content_sha256)
        WHERE status = 'accepted'
        """
    )
    op.execute(
        "CREATE INDEX ix_financial_uploads_workspace_created "
        "ON public.financial_uploads (workspace_id, created_at DESC)"
    )

    # 2. Create financial_snapshot_items (tenant-safe composite FK).
    op.execute(
        """
        CREATE TABLE public.financial_snapshot_items (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            upload_id uuid NOT NULL,
            workspace_id uuid NOT NULL,
            side text NOT NULL CHECK (side IN ('receivables', 'payables')),
            party text NOT NULL CHECK (char_length(btrim(party)) BETWEEN 1 AND 160),
            bill_no text NOT NULL CHECK (char_length(btrim(bill_no)) BETWEEN 1 AND 80),
            bill_date date NOT NULL,
            due_date date,
            due_date_status text NOT NULL CHECK (due_date_status IN ('known', 'unknown')),
            pending_amount numeric(18, 2) NOT NULL CHECK (pending_amount >= 0),
            original_amount numeric(18, 2) CHECK (original_amount IS NULL OR original_amount >= 0),
            paid_amount numeric(18, 2) CHECK (paid_amount IS NULL OR paid_amount >= 0),
            source_sheet text NOT NULL CHECK (char_length(btrim(source_sheet)) BETWEEN 1 AND 64),
            source_row integer NOT NULL CHECK (source_row >= 1),
            raw_amount_text text CHECK (raw_amount_text IS NULL OR char_length(raw_amount_text) <= 100),
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT fk_financial_items_upload_workspace
                FOREIGN KEY (upload_id, workspace_id)
                REFERENCES public.financial_uploads(id, workspace_id)
                ON DELETE RESTRICT,
            CONSTRAINT ck_financial_items_due_date_status CHECK ((due_date IS NULL) = (due_date_status = 'unknown')),
            CONSTRAINT ck_financial_items_original_paid_pair CHECK ((original_amount IS NULL) = (paid_amount IS NULL)),
            CONSTRAINT ck_financial_items_arithmetic CHECK (
                original_amount IS NULL OR original_amount - paid_amount = pending_amount
            ),
            CONSTRAINT uq_financial_items_upload_side_party_bill UNIQUE (upload_id, side, party, bill_no)
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_financial_items_upload_side "
        "ON public.financial_snapshot_items (upload_id, side)"
    )

    # 3. Create financial_validation_issues (tenant-safe composite FK).
    op.execute(
        """
        CREATE TABLE public.financial_validation_issues (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            upload_id uuid NOT NULL,
            workspace_id uuid NOT NULL,
            severity text NOT NULL CHECK (severity IN ('error', 'warning')),
            code text NOT NULL CHECK (char_length(btrim(code)) BETWEEN 1 AND 64),
            message text NOT NULL CHECK (char_length(btrim(message)) BETWEEN 1 AND 500),
            source_sheet text CHECK (source_sheet IS NULL OR char_length(source_sheet) <= 64),
            source_row integer CHECK (source_row IS NULL OR source_row >= 1),
            field_name text CHECK (field_name IS NULL OR char_length(field_name) <= 80),
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT fk_financial_issues_upload_workspace
                FOREIGN KEY (upload_id, workspace_id)
                REFERENCES public.financial_uploads(id, workspace_id)
                ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_financial_issues_upload "
        "ON public.financial_validation_issues (upload_id, severity)"
    )

    # 4. Enable & FORCE RLS on all three tables.
    # FI-R06: Narrow SECURITY DEFINER reader helper enforcing user + workspace + membership + active cfo_agent entitlement.
    op.execute("GRANT CREATE ON SCHEMA public TO agentcloud_security_definer")
    op.execute("GRANT SELECT ON public.agent_catalogue TO agentcloud_security_definer")
    op.execute("GRANT SELECT ON public.agent_entitlements TO agentcloud_security_definer")
    op.execute(
        """
        CREATE FUNCTION public.is_active_entitled_cfo_reader(p_workspace_id uuid)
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
                   AND m.role IN ('owner', 'admin', 'analyst', 'viewer')
                   AND e.status IN ('trial', 'active')
                   AND e.valid_from <= pg_catalog.now()
                   AND (e.valid_until IS NULL OR e.valid_until > pg_catalog.now())
            );
        $$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION public.is_active_entitled_cfo_reader(uuid) "
        "FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.is_active_entitled_cfo_reader(uuid) "
        "TO agentcloud_app"
    )
    op.execute(
        "ALTER FUNCTION public.is_active_entitled_cfo_reader(uuid) "
        "OWNER TO agentcloud_security_definer"
    )

    for table_name in (
        "financial_uploads",
        "financial_snapshot_items",
        "financial_validation_issues",
    ):
        op.execute(f"ALTER TABLE public.{table_name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE public.{table_name} FORCE ROW LEVEL SECURITY")

        # agentcloud_app: SELECT only (no INSERT/UPDATE/DELETE).
        op.execute(f"REVOKE ALL ON public.{table_name} FROM PUBLIC, agentcloud_auth_sync")
        op.execute(f"GRANT SELECT ON public.{table_name} TO agentcloud_app")
        op.execute(
            f"""
            CREATE POLICY {table_name}_app_select ON public.{table_name}
            FOR SELECT TO agentcloud_app
            USING (
                workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
                AND public.is_active_entitled_cfo_reader(workspace_id)
            )
            """
        )

        # agentcloud_security_definer: SELECT + INSERT only (immutable snapshots).
        op.execute(f"GRANT SELECT, INSERT ON public.{table_name} TO agentcloud_security_definer")
        op.execute(
            f"""
            CREATE POLICY {table_name}_definer_select ON public.{table_name}
            FOR SELECT TO agentcloud_security_definer
            USING (
                workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
            )
            """
        )
        op.execute(
            f"""
            CREATE POLICY {table_name}_definer_insert ON public.{table_name}
            FOR INSERT TO agentcloud_security_definer
            WITH CHECK (
                workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid
            )
            """
        )

        # agentcloud_migrator: administrative/maintenance access.
        op.execute(
            f"""
            CREATE POLICY {table_name}_migrator_all ON public.{table_name}
            FOR ALL TO agentcloud_migrator
            USING (true)
            WITH CHECK (true)
            """
        )

    # 5. Extend audit_events_user_insert to block fabricated financial.* events.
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
            AND event_type NOT LIKE 'financial.%'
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

    # 6. Definer needs SELECT on agent_catalogue / agent_entitlements for fresh authorization check.
    op.execute("GRANT SELECT ON public.agent_catalogue TO agentcloud_security_definer")
    op.execute("GRANT SELECT ON public.agent_entitlements TO agentcloud_security_definer")

    # 7. Narrow SECURITY DEFINER function: public.record_financial_upload(...) with FI-R05 & FI-R07.
    op.execute(
        """
        CREATE FUNCTION public.record_financial_upload(
            p_workspace_id uuid,
            p_session_id uuid,
            p_content_sha256 text,
            p_sanitized_filename text,
            p_contract_version text,
            p_parser_version text,
            p_status text,
            p_summary jsonb,
            p_items jsonb,
            p_issues jsonb
        )
        RETURNS TABLE (
            upload_id uuid,
            version_number integer,
            status text,
            report_eligible boolean,
            is_duplicate boolean
        )
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public, pg_temp
        AS $$
        DECLARE
            v_actor_id uuid := NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid;
            v_sess_status text;
            v_sess_expires timestamptz;
            v_ws_status text;
            v_user_status text;
            v_user_verified boolean;
            v_role text;
            v_mem_status text;
            v_entitled boolean;
            v_existing record;
            v_next_version integer;
            v_upload_id uuid;
            v_report_eligible boolean;
            v_ar_recon text;
            v_ap_recon text;
            v_ar_ctrl numeric(18, 2);
            v_ap_ctrl numeric(18, 2);
            v_items_len integer := 0;
            v_issues_len integer := 0;
            v_error_count integer := 0;
            v_calc_ar_cnt integer := 0;
            v_calc_ap_cnt integer := 0;
            v_calc_ar_tot numeric(18, 2) := 0;
            v_calc_ap_tot numeric(18, 2) := 0;
            v_calc_ar_unk_cnt integer := 0;
            v_calc_ar_unk_tot numeric(18, 2) := 0;
            v_calc_ap_unk_cnt integer := 0;
            v_calc_ap_unk_tot numeric(18, 2) := 0;
            v_dup_exists boolean := false;
            v_item jsonb;
            v_issue jsonb;
        BEGIN
            IF v_actor_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '28000', MESSAGE = 'AUTH_CONTEXT_REQUIRED';
            END IF;
            IF p_session_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '28000', MESSAGE = 'SESSION_CONTEXT_REQUIRED';
            END IF;
            IF p_workspace_id IS NULL THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_WORKSPACE_ID';
            END IF;
            IF p_status IS NULL OR p_status NOT IN ('accepted', 'rejected') THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_UPLOAD_STATUS';
            END IF;
            IF p_content_sha256 IS NULL OR p_content_sha256 !~ '^[0-9a-f]{64}$' THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_CONTENT_HASH';
            END IF;
            IF p_summary IS NULL OR pg_catalog.jsonb_typeof(p_summary) <> 'object' THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_FINANCIAL_INVARIANT';
            END IF;
            IF p_items IS NOT NULL THEN
                IF pg_catalog.jsonb_typeof(p_items) <> 'array' THEN
                    RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_FINANCIAL_INVARIANT';
                END IF;
                v_items_len := pg_catalog.jsonb_array_length(p_items);
                IF v_items_len > 10000 THEN
                    RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_FINANCIAL_INVARIANT';
                END IF;
            END IF;
            IF p_issues IS NOT NULL THEN
                IF pg_catalog.jsonb_typeof(p_issues) <> 'array' THEN
                    RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_FINANCIAL_INVARIANT';
                END IF;
                v_issues_len := pg_catalog.jsonb_array_length(p_issues);
                IF v_issues_len > 10000 THEN
                    RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_FINANCIAL_INVARIANT';
                END IF;
                SELECT count(*) INTO v_error_count
                  FROM pg_catalog.jsonb_array_elements(p_issues) AS i
                 WHERE i->>'severity' = 'error';
            END IF;

            -- Deterministic lock ordering: workspaces FOR UPDATE -> users FOR SHARE -> auth_sessions FOR SHARE -> memberships FOR SHARE.
            PERFORM pg_catalog.set_config('app.current_workspace_id', p_workspace_id::text, true);

            SELECT w.status INTO v_ws_status
              FROM public.workspaces AS w
             WHERE w.id = p_workspace_id
             FOR UPDATE;
            IF NOT FOUND THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;
            IF v_ws_status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'WORKSPACE_NOT_ACTIVE';
            END IF;

            SELECT u.status, u.email_verified INTO v_user_status, v_user_verified
              FROM public.users AS u
             WHERE u.id = v_actor_id
             FOR SHARE;
            IF NOT FOUND OR v_user_status <> 'active' OR NOT COALESCE(v_user_verified, false) THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'ACCOUNT_NOT_ELIGIBLE';
            END IF;

            -- FI-R07: Fresh session revocation check at the persistence boundary.
            SELECT s.status, s.expires_at INTO v_sess_status, v_sess_expires
              FROM public.auth_sessions AS s
             WHERE s.id = p_session_id
               AND s.user_id = v_actor_id
             FOR SHARE;
            IF NOT FOUND OR v_sess_status <> 'active' OR v_sess_expires <= pg_catalog.now() THEN
                RAISE EXCEPTION USING ERRCODE = '28000', MESSAGE = 'SESSION_REVOKED';
            END IF;

            SELECT m.role, m.status INTO v_role, v_mem_status
              FROM public.workspace_memberships AS m
             WHERE m.workspace_id = p_workspace_id
               AND m.user_id = v_actor_id
             FOR SHARE;
            IF NOT FOUND OR v_mem_status <> 'active' THEN
                RAISE EXCEPTION USING ERRCODE = 'P0002', MESSAGE = 'WORKSPACE_NOT_FOUND';
            END IF;
            IF v_role NOT IN ('owner', 'admin', 'analyst') THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'ROLE_NOT_PERMITTED';
            END IF;

            -- Fresh entitlement check inside the same transaction after workspace lock.
            SELECT EXISTS (
                SELECT 1
                  FROM public.agent_catalogue AS c
                  JOIN public.agent_entitlements AS e ON e.agent_id = c.id
                 WHERE c.agent_key = 'cfo_agent'
                   AND c.status = 'active'
                   AND e.workspace_id = p_workspace_id
                   AND e.status IN ('trial', 'active')
                   AND e.valid_from <= pg_catalog.now()
                   AND (e.valid_until IS NULL OR e.valid_until > pg_catalog.now())
            ) INTO v_entitled;
            IF NOT v_entitled THEN
                RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'AGENT_NOT_ENTITLED';
            END IF;

            -- FI-R05: Server-side financial invariant checks inside the trusted write boundary.
            v_ar_recon := COALESCE(p_summary->>'ar_reconciliation_status', 'not_evaluated');
            v_ap_recon := COALESCE(p_summary->>'ap_reconciliation_status', 'not_evaluated');
            v_ar_ctrl := NULLIF(p_summary->>'ar_control_total', '')::numeric(18, 2);
            v_ap_ctrl := NULLIF(p_summary->>'ap_control_total', '')::numeric(18, 2);

            IF p_status = 'rejected' THEN
                IF v_items_len > 0 THEN
                    RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_FINANCIAL_INVARIANT';
                END IF;
            ELSE
                IF v_error_count > 0 THEN
                    RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_FINANCIAL_INVARIANT';
                END IF;
                IF NULLIF(p_summary->>'company_id', '') IS NULL
                   OR NULLIF(p_summary->>'company_name', '') IS NULL
                   OR NULLIF(p_summary->>'as_of_date', '') IS NULL
                   OR COALESCE(p_summary->>'currency', '') <> 'INR'
                   OR NULLIF(p_summary->>'cash_and_bank', '') IS NULL THEN
                    RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_FINANCIAL_INVARIANT';
                END IF;

                IF v_items_len > 0 THEN
                    SELECT EXISTS (
                        SELECT 1
                          FROM pg_catalog.jsonb_array_elements(p_items) AS it
                         GROUP BY it->>'side', pg_catalog.lower(pg_catalog.btrim(it->>'party')), pg_catalog.lower(pg_catalog.btrim(it->>'bill_no'))
                        HAVING count(*) > 1
                    ) INTO v_dup_exists;
                    IF v_dup_exists THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_FINANCIAL_INVARIANT';
                    END IF;

                    SELECT
                        COALESCE(count(*) FILTER (WHERE it->>'side' = 'receivables'), 0),
                        COALESCE(count(*) FILTER (WHERE it->>'side' = 'payables'), 0),
                        COALESCE(sum((it->>'pending_amount')::numeric(18, 2)) FILTER (WHERE it->>'side' = 'receivables'), 0),
                        COALESCE(sum((it->>'pending_amount')::numeric(18, 2)) FILTER (WHERE it->>'side' = 'payables'), 0),
                        COALESCE(count(*) FILTER (WHERE it->>'side' = 'receivables' AND it->>'due_date_status' = 'unknown'), 0),
                        COALESCE(sum((it->>'pending_amount')::numeric(18, 2)) FILTER (WHERE it->>'side' = 'receivables' AND it->>'due_date_status' = 'unknown'), 0),
                        COALESCE(count(*) FILTER (WHERE it->>'side' = 'payables' AND it->>'due_date_status' = 'unknown'), 0),
                        COALESCE(sum((it->>'pending_amount')::numeric(18, 2)) FILTER (WHERE it->>'side' = 'payables' AND it->>'due_date_status' = 'unknown'), 0)
                      INTO
                        v_calc_ar_cnt, v_calc_ap_cnt,
                        v_calc_ar_tot, v_calc_ap_tot,
                        v_calc_ar_unk_cnt, v_calc_ar_unk_tot,
                        v_calc_ap_unk_cnt, v_calc_ap_unk_tot
                      FROM pg_catalog.jsonb_array_elements(p_items) AS it;
                END IF;

                IF v_calc_ar_cnt <> COALESCE(NULLIF(p_summary->>'ar_item_count', '')::integer, 0)
                   OR v_calc_ap_cnt <> COALESCE(NULLIF(p_summary->>'ap_item_count', '')::integer, 0)
                   OR v_calc_ar_tot <> COALESCE(NULLIF(p_summary->>'ar_detail_total', '')::numeric(18, 2), 0)
                   OR v_calc_ap_tot <> COALESCE(NULLIF(p_summary->>'ap_detail_total', '')::numeric(18, 2), 0)
                   OR v_calc_ar_unk_cnt <> COALESCE(NULLIF(p_summary->>'ar_due_date_unknown_count', '')::integer, 0)
                   OR v_calc_ar_unk_tot <> COALESCE(NULLIF(p_summary->>'ar_due_date_unknown_total', '')::numeric(18, 2), 0)
                   OR v_calc_ap_unk_cnt <> COALESCE(NULLIF(p_summary->>'ap_due_date_unknown_count', '')::integer, 0)
                   OR v_calc_ap_unk_tot <> COALESCE(NULLIF(p_summary->>'ap_due_date_unknown_total', '')::numeric(18, 2), 0) THEN
                    RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_FINANCIAL_INVARIANT';
                END IF;

                IF (v_ar_ctrl IS NULL AND v_ar_recon <> 'not_independently_reconciled')
                   OR (v_ar_ctrl IS NOT NULL AND v_ar_ctrl = v_calc_ar_tot AND v_ar_recon <> 'reconciled')
                   OR (v_ar_ctrl IS NOT NULL AND v_ar_ctrl <> v_calc_ar_tot AND v_ar_recon <> 'reconciliation_failed')
                   OR (v_ap_ctrl IS NULL AND v_ap_recon <> 'not_independently_reconciled')
                   OR (v_ap_ctrl IS NOT NULL AND v_ap_ctrl = v_calc_ap_tot AND v_ap_recon <> 'reconciled')
                   OR (v_ap_ctrl IS NOT NULL AND v_ap_ctrl <> v_calc_ap_tot AND v_ap_recon <> 'reconciliation_failed') THEN
                    RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_FINANCIAL_INVARIANT';
                END IF;

                -- Accepted uploads cannot have reconciliation_failed.
                IF v_ar_recon = 'reconciliation_failed' OR v_ap_recon = 'reconciliation_failed' THEN
                    RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_FINANCIAL_INVARIANT';
                END IF;
            END IF;

            -- CD-07: Idempotent accepted upload retry (protected by workspace lock + partial unique index).
            IF p_status = 'accepted' THEN
                SELECT fu.id, fu.version_number, fu.status, fu.report_eligible
                  INTO v_existing
                  FROM public.financial_uploads AS fu
                 WHERE fu.workspace_id = p_workspace_id
                   AND fu.content_sha256 = p_content_sha256
                   AND fu.status = 'accepted'
                 LIMIT 1;
                IF FOUND THEN
                    RETURN QUERY SELECT v_existing.id, v_existing.version_number, v_existing.status, v_existing.report_eligible, true;
                    RETURN;
                END IF;
            END IF;

            SELECT COALESCE(MAX(fu.version_number), 0) + 1
              INTO v_next_version
              FROM public.financial_uploads AS fu
             WHERE fu.workspace_id = p_workspace_id;

            v_report_eligible := (
                p_status = 'accepted'
                AND v_ar_recon <> 'reconciliation_failed'
                AND v_ap_recon <> 'reconciliation_failed'
            );

            INSERT INTO public.financial_uploads (
                workspace_id,
                uploaded_by_user_id,
                version_number,
                content_sha256,
                sanitized_filename,
                contract_version,
                parser_version,
                status,
                report_eligible,
                company_id,
                company_name,
                as_of_date,
                financial_year_start,
                currency,
                cash_and_bank,
                income_fytd,
                expense_fytd,
                gst_payable,
                gst_registration_type,
                ar_control_total,
                ap_control_total,
                ar_detail_total,
                ap_detail_total,
                ar_reconciliation_status,
                ap_reconciliation_status,
                ar_item_count,
                ap_item_count,
                ar_due_date_unknown_count,
                ar_due_date_unknown_total,
                ap_due_date_unknown_count,
                ap_due_date_unknown_total,
                summary_lineage,
                raw_file_retained
            ) VALUES (
                p_workspace_id,
                v_actor_id,
                v_next_version,
                p_content_sha256,
                pg_catalog.btrim(p_sanitized_filename),
                pg_catalog.btrim(p_contract_version),
                pg_catalog.btrim(p_parser_version),
                p_status,
                v_report_eligible,
                NULLIF(p_summary->>'company_id', ''),
                NULLIF(p_summary->>'company_name', ''),
                NULLIF(p_summary->>'as_of_date', '')::date,
                NULLIF(p_summary->>'financial_year_start', '')::date,
                NULLIF(p_summary->>'currency', ''),
                NULLIF(p_summary->>'cash_and_bank', '')::numeric(18, 2),
                NULLIF(p_summary->>'income_fytd', '')::numeric(18, 2),
                NULLIF(p_summary->>'expense_fytd', '')::numeric(18, 2),
                NULLIF(p_summary->>'gst_payable', '')::numeric(18, 2),
                NULLIF(p_summary->>'gst_registration_type', ''),
                v_ar_ctrl,
                v_ap_ctrl,
                v_calc_ar_tot,
                v_calc_ap_tot,
                v_ar_recon,
                v_ap_recon,
                v_calc_ar_cnt,
                v_calc_ap_cnt,
                v_calc_ar_unk_cnt,
                v_calc_ar_unk_tot,
                v_calc_ap_unk_cnt,
                v_calc_ap_unk_tot,
                COALESCE(p_summary->'summary_lineage', '{}'::jsonb),
                false
            )
            RETURNING id INTO v_upload_id;

            IF p_status = 'accepted' AND p_items IS NOT NULL THEN
                FOR v_item IN SELECT * FROM pg_catalog.jsonb_array_elements(p_items)
                LOOP
                    INSERT INTO public.financial_snapshot_items (
                        upload_id,
                        workspace_id,
                        side,
                        party,
                        bill_no,
                        bill_date,
                        due_date,
                        due_date_status,
                        pending_amount,
                        original_amount,
                        paid_amount,
                        source_sheet,
                        source_row,
                        raw_amount_text
                    ) VALUES (
                        v_upload_id,
                        p_workspace_id,
                        v_item->>'side',
                        v_item->>'party',
                        v_item->>'bill_no',
                        (v_item->>'bill_date')::date,
                        NULLIF(v_item->>'due_date', '')::date,
                        v_item->>'due_date_status',
                        (v_item->>'pending_amount')::numeric(18, 2),
                        NULLIF(v_item->>'original_amount', '')::numeric(18, 2),
                        NULLIF(v_item->>'paid_amount', '')::numeric(18, 2),
                        v_item->>'source_sheet',
                        (v_item->>'source_row')::integer,
                        NULLIF(v_item->>'raw_amount_text', '')
                    );
                END LOOP;
            END IF;

            IF p_issues IS NOT NULL THEN
                FOR v_issue IN SELECT * FROM pg_catalog.jsonb_array_elements(p_issues)
                LOOP
                    INSERT INTO public.financial_validation_issues (
                        upload_id,
                        workspace_id,
                        severity,
                        code,
                        message,
                        source_sheet,
                        source_row,
                        field_name
                    ) VALUES (
                        v_upload_id,
                        p_workspace_id,
                        v_issue->>'severity',
                        v_issue->>'code',
                        pg_catalog.left(v_issue->>'message', 500),
                        NULLIF(v_issue->>'source_sheet', ''),
                        NULLIF(v_issue->>'source_row', '')::integer,
                        NULLIF(v_issue->>'field_name', '')
                    );
                END LOOP;
            END IF;

            -- Mandatory same-transaction audit (NO financial figures or PII in metadata_sanitized).
            INSERT INTO public.audit_events (
                workspace_id,
                actor_user_id,
                actor_type,
                event_type,
                target_type,
                target_id,
                outcome,
                metadata_sanitized
            ) VALUES (
                p_workspace_id,
                v_actor_id,
                'user',
                CASE WHEN p_status = 'accepted' THEN 'financial.upload.accepted' ELSE 'financial.upload.rejected' END,
                'financial_upload',
                v_upload_id,
                CASE WHEN p_status = 'accepted' THEN 'success' ELSE 'failure' END,
                pg_catalog.jsonb_build_object(
                    'version_number', v_next_version,
                    'contract_version', pg_catalog.btrim(p_contract_version),
                    'parser_version', pg_catalog.btrim(p_parser_version),
                    'report_eligible', v_report_eligible,
                    'ar_reconciliation_status', v_ar_recon,
                    'ap_reconciliation_status', v_ap_recon,
                    'issue_count', v_issues_len
                )
            );

            RETURN QUERY SELECT v_upload_id, v_next_version, p_status, v_report_eligible, false;
        END;
        $$;
        """
    )

    # IMPORTANT: GRANT EXECUTE BEFORE transferring ownership to agentcloud_security_definer.
    op.execute(
        "REVOKE ALL ON FUNCTION public.record_financial_upload("
        "uuid, uuid, text, text, text, text, text, jsonb, jsonb, jsonb"
        ") FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.record_financial_upload("
        "uuid, uuid, text, text, text, text, text, jsonb, jsonb, jsonb"
        ") TO agentcloud_app"
    )
    op.execute(
        "ALTER FUNCTION public.record_financial_upload("
        "uuid, uuid, text, text, text, text, text, jsonb, jsonb, jsonb"
        ") OWNER TO agentcloud_security_definer"
    )
    op.execute("REVOKE CREATE ON SCHEMA public FROM agentcloud_security_definer")


def downgrade() -> None:
    # Refuse downgrade if accepted financial snapshots exist (CD-06: no silent destruction).
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM public.financial_uploads WHERE status = 'accepted') THEN
                RAISE EXCEPTION USING
                    ERRCODE = '2BP01',
                    MESSAGE = 'Cannot downgrade 20261214_0009 while accepted financial uploads exist';
            END IF;
        END $$;
        """
    )

    op.execute(
        "DROP FUNCTION IF EXISTS public.record_financial_upload("
        "uuid, uuid, text, text, text, text, text, jsonb, jsonb, jsonb)"
    )

    # Restore exact 20261214_0007 audit_events_user_insert policy.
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

    for table_name in (
        "financial_validation_issues",
        "financial_snapshot_items",
        "financial_uploads",
    ):
        op.execute(f"DROP TABLE IF EXISTS public.{table_name}")

    op.execute("DROP FUNCTION IF EXISTS public.is_active_entitled_cfo_reader(uuid)")
