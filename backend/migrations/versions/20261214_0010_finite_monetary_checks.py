"""Phase 3F.2 — Finite monetary CHECK constraints & pre-conversion precision guard (FI-P02-NAN / FI-P02-PREC).

Revision ID: 20261214_0010
Revises: 20261214_0009
Create Date: 2026-12-14

Founder-authorized narrowly scoped forward migration:
1. Pre-migration read-only integrity preflight rejecting any existing 'NaN'::numeric values.
2. 13 explicitly named CHECK (... <> 'NaN'::numeric) constraints across financial_uploads (10)
   and financial_snapshot_items (3).
3. Strict pre-conversion monetary JSON validation in public.record_financial_upload() rejecting
   NaN, Infinity, -Infinity, >2 decimal places, scientific notation, invalid strings, and wrong
   JSON value types before casting to NUMERIC(18, 2).
   Note: downgrade() restores the exact 20261214_0009 definition and reintroduces the known
   NaN / precision-rounding exposure.
"""

from __future__ import annotations

from alembic import op

revision = "20261214_0010"
down_revision = "20261214_0009"
branch_labels = None
depends_on = None

_FU_CONSTRAINTS: list[tuple[str, str, bool]] = [
    ("ck_fu_cash_and_bank_finite", "cash_and_bank", False),
    ("ck_fu_income_fytd_finite", "income_fytd", True),
    ("ck_fu_expense_fytd_finite", "expense_fytd", True),
    ("ck_fu_gst_payable_finite", "gst_payable", True),
    ("ck_fu_ar_control_total_finite", "ar_control_total", True),
    ("ck_fu_ap_control_total_finite", "ap_control_total", True),
    ("ck_fu_ar_detail_total_finite", "ar_detail_total", False),
    ("ck_fu_ap_detail_total_finite", "ap_detail_total", False),
    ("ck_fu_ar_due_date_unknown_total_finite", "ar_due_date_unknown_total", False),
    ("ck_fu_ap_due_date_unknown_total_finite", "ap_due_date_unknown_total", False),
]

_FSI_CONSTRAINTS: list[tuple[str, str, bool]] = [
    ("ck_fsi_pending_amount_finite", "pending_amount", False),
    ("ck_fsi_original_amount_finite", "original_amount", True),
    ("ck_fsi_paid_amount_finite", "paid_amount", True),
]

_FN_SIG = (
    "uuid, uuid, text, text, text, text, text, jsonb, jsonb, jsonb"
)

_RECORD_FN_0010_SQL = """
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
    v_key text;
    v_jval jsonb;
    v_jtxt text;
    v_money_re CONSTANT text := '^[0-9]+(\\.[0-9]{1,2})?$';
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

    -- FI-P02-NAN / FI-P02-PREC: Strict pre-conversion validation of all summary monetary fields.
    -- Rejects NaN, Infinity, -Infinity, >2 decimal places, scientific notation, and wrong JSON types.
    FOREACH v_key IN ARRAY ARRAY[
        'cash_and_bank', 'income_fytd', 'expense_fytd', 'gst_payable',
        'ar_control_total', 'ap_control_total', 'ar_detail_total', 'ap_detail_total',
        'ar_due_date_unknown_total', 'ap_due_date_unknown_total'
    ]
    LOOP
        IF p_summary ? v_key THEN
            v_jval := p_summary -> v_key;
            IF pg_catalog.jsonb_typeof(v_jval) NOT IN ('null', 'string', 'number') THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_FINANCIAL_INVARIANT';
            END IF;
            IF pg_catalog.jsonb_typeof(v_jval) <> 'null' THEN
                v_jtxt := pg_catalog.btrim(p_summary ->> v_key);
                IF v_jtxt <> '' AND v_jtxt !~ v_money_re THEN
                    RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_FINANCIAL_INVARIANT';
                END IF;
            END IF;
        END IF;
    END LOOP;

    -- Validate all item monetary fields before numeric(18,2) casting.
    IF p_items IS NOT NULL AND v_items_len > 0 THEN
        FOR v_item IN SELECT * FROM pg_catalog.jsonb_array_elements(p_items)
        LOOP
            IF pg_catalog.jsonb_typeof(v_item) <> 'object' THEN
                RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_FINANCIAL_INVARIANT';
            END IF;
            FOREACH v_key IN ARRAY ARRAY['pending_amount', 'original_amount', 'paid_amount']
            LOOP
                IF v_item ? v_key THEN
                    v_jval := v_item -> v_key;
                    IF pg_catalog.jsonb_typeof(v_jval) NOT IN ('null', 'string', 'number') THEN
                        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_FINANCIAL_INVARIANT';
                    END IF;
                    IF pg_catalog.jsonb_typeof(v_jval) <> 'null' THEN
                        v_jtxt := pg_catalog.btrim(v_item ->> v_key);
                        IF v_jtxt <> '' AND v_jtxt !~ v_money_re THEN
                            RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_FINANCIAL_INVARIANT';
                        END IF;
                    END IF;
                END IF;
            END LOOP;
        END LOOP;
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

        IF v_ar_recon = 'reconciliation_failed' OR v_ap_recon = 'reconciliation_failed' THEN
            RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'INVALID_FINANCIAL_INVARIANT';
        END IF;
    END IF;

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

# Exact 20261214_0009 body used strictly for clean downgrade restoration.
_RECORD_FN_0009_SQL = _RECORD_FN_0010_SQL.replace(
    "    v_key text;\n    v_jval jsonb;\n    v_jtxt text;\n    v_money_re CONSTANT text := '^[0-9]+(\\\\.[0-9]{1,2})?$';\n",
    "",
)
_PRE_CAST_BLOCK_START = "    -- FI-P02-NAN / FI-P02-PREC: Strict pre-conversion validation"
_PRE_CAST_BLOCK_END = "    -- FI-R05: Server-side financial invariant checks inside the trusted write boundary."
_s_idx = _RECORD_FN_0009_SQL.index(_PRE_CAST_BLOCK_START)
_e_idx = _RECORD_FN_0009_SQL.index(_PRE_CAST_BLOCK_END)
_RECORD_FN_0009_SQL = _RECORD_FN_0009_SQL[:_s_idx] + _RECORD_FN_0009_SQL[_e_idx:]


def _install_record_fn(sql_body: str) -> None:
    op.execute("GRANT CREATE ON SCHEMA public TO agentcloud_security_definer")
    op.execute(f"DROP FUNCTION public.record_financial_upload({_FN_SIG})")
    op.execute(sql_body)
    op.execute(
        f"REVOKE ALL ON FUNCTION public.record_financial_upload({_FN_SIG}) "
        "FROM PUBLIC, agentcloud_auth_sync"
    )
    op.execute(
        f"GRANT EXECUTE ON FUNCTION public.record_financial_upload({_FN_SIG}) "
        "TO agentcloud_app"
    )
    op.execute(
        f"ALTER FUNCTION public.record_financial_upload({_FN_SIG}) "
        "OWNER TO agentcloud_security_definer"
    )
    op.execute("REVOKE CREATE ON SCHEMA public FROM agentcloud_security_definer")


def upgrade() -> None:
    # 1. Read-only integrity preflight: abort cleanly if any NaN exists (no sensitive data logged).
    op.execute(
        """
        DO $$
        DECLARE
            v_fu_nan integer := 0;
            v_fsi_nan integer := 0;
        BEGIN
            SELECT count(*) INTO v_fu_nan
              FROM public.financial_uploads
             WHERE cash_and_bank = 'NaN'::numeric
                OR income_fytd = 'NaN'::numeric
                OR expense_fytd = 'NaN'::numeric
                OR gst_payable = 'NaN'::numeric
                OR ar_control_total = 'NaN'::numeric
                OR ap_control_total = 'NaN'::numeric
                OR ar_detail_total = 'NaN'::numeric
                OR ap_detail_total = 'NaN'::numeric
                OR ar_due_date_unknown_total = 'NaN'::numeric
                OR ap_due_date_unknown_total = 'NaN'::numeric;

            SELECT count(*) INTO v_fsi_nan
              FROM public.financial_snapshot_items
             WHERE pending_amount = 'NaN'::numeric
                OR original_amount = 'NaN'::numeric
                OR paid_amount = 'NaN'::numeric;

            IF v_fu_nan > 0 OR v_fsi_nan > 0 THEN
                RAISE EXCEPTION USING
                    ERRCODE = '22023',
                    MESSAGE = format(
                        'EXISTING_NONFINITE_MONETARY_DATA: financial_uploads=%s financial_snapshot_items=%s',
                        v_fu_nan, v_fsi_nan
                    );
            END IF;
        END $$;
        """
    )

    # 2. Add all 13 explicitly named finite monetary CHECK constraints.
    for cname, col, nullable in _FU_CONSTRAINTS:
        expr = f"({col} IS NULL OR {col} <> 'NaN'::numeric)" if nullable else f"({col} <> 'NaN'::numeric)"
        op.execute(f"ALTER TABLE public.financial_uploads ADD CONSTRAINT {cname} CHECK {expr}")

    for cname, col, nullable in _FSI_CONSTRAINTS:
        expr = f"({col} IS NULL OR {col} <> 'NaN'::numeric)" if nullable else f"({col} <> 'NaN'::numeric)"
        op.execute(f"ALTER TABLE public.financial_snapshot_items ADD CONSTRAINT {cname} CHECK {expr}")

    # 3. Install hardened public.record_financial_upload() with pre-conversion precision guard.
    _install_record_fn(_RECORD_FN_0010_SQL)


def downgrade() -> None:
    # Restores exact 20261214_0009 definition (reintroduces known NaN / precision exposure).
    _install_record_fn(_RECORD_FN_0009_SQL)

    for cname, _col, _nullable in reversed(_FSI_CONSTRAINTS):
        op.execute(f"ALTER TABLE public.financial_snapshot_items DROP CONSTRAINT {cname}")
    for cname, _col, _nullable in reversed(_FU_CONSTRAINTS):
        op.execute(f"ALTER TABLE public.financial_uploads DROP CONSTRAINT {cname}")
