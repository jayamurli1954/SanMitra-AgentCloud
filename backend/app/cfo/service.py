"""Database-backed service with single-snapshot read consistency (DI-F01) & post-calc authz revalidation (DI-F02)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.cfo.brief import render_business_brief
from app.cfo.engine import (
    SnapshotItemInput,
    UploadSnapshotInput,
    compute_cfo_intelligence,
)
from app.cfo.treasury_wc import compute_treasury_and_working_capital
from app.db.context import set_transaction_tenant_context
from app.entitlements.service import REPORT_VIEW_ALLOWED_ROLES, check_workspace_agent_access


def _load_consistent_snapshot(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    upload_id: UUID,
) -> tuple[UploadSnapshotInput, list[SnapshotItemInput]]:
    """
    DI-F01: Single SQL statement loading BOTH summary and aggregated items from the exact
    same PostgreSQL MVCC snapshot under FORCE RLS + is_active_entitled_cfo_reader.
    Also verifies persisted counts & totals match retrieved items before returning.
    """
    set_transaction_tenant_context(session, user_id=user_id, workspace_id=workspace_id)
    row = session.execute(
        text(
            """
            SELECT u.id, u.workspace_id, u.version_number, u.content_sha256,
                   u.contract_version, u.parser_version, u.status, u.report_eligible,
                   u.company_id, u.company_name, u.as_of_date, u.financial_year_start,
                   u.currency, u.cash_and_bank, u.income_fytd, u.expense_fytd,
                   u.gst_payable, u.gst_registration_type,
                   u.ar_reconciliation_status, u.ap_reconciliation_status,
                   u.ar_item_count, u.ap_item_count,
                   u.ar_detail_total, u.ap_detail_total,
                   u.ar_due_date_unknown_count, u.ap_due_date_unknown_count,
                   u.ar_due_date_unknown_total, u.ap_due_date_unknown_total,
                   COALESCE(
                       (
                           SELECT jsonb_agg(
                               jsonb_build_object(
                                   'side', i.side,
                                   'party', i.party,
                                   'bill_no', i.bill_no,
                                   'bill_date', i.bill_date::text,
                                   'due_date', i.due_date::text,
                                   'due_date_status', i.due_date_status,
                                   'pending_amount', i.pending_amount::text,
                                   'source_sheet', i.source_sheet,
                                   'source_row', i.source_row
                               )
                               ORDER BY i.side ASC, i.source_row ASC
                           )
                           FROM public.financial_snapshot_items AS i
                           WHERE i.upload_id = u.id
                             AND i.workspace_id = u.workspace_id
                       ),
                       '[]'::jsonb
                   ) AS items_json
              FROM public.financial_uploads AS u
             WHERE u.id = :uid AND u.workspace_id = :wid
            """
        ),
        {"uid": upload_id, "wid": workspace_id},
    ).mappings().first()

    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Financial upload not found.")
    if row["status"] != "accepted" or not row["report_eligible"]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Financial upload is not accepted or not report-eligible.",
        )

    raw_items = row["items_json"] or []
    items_in = [
        SnapshotItemInput(
            side=it["side"],
            party=it["party"],
            bill_no=it["bill_no"],
            bill_date=date.fromisoformat(it["bill_date"]),
            due_date=date.fromisoformat(it["due_date"]) if it["due_date"] else None,
            due_date_status=it["due_date_status"],
            pending_amount=Decimal(str(it["pending_amount"])),
            source_sheet=it["source_sheet"],
            source_row=int(it["source_row"]),
        )
        for it in raw_items
    ]

    # DI-F01: Verify retrieved items agree with persisted snapshot summary counts & totals.
    ar_items = [x for x in items_in if x.side == "receivables"]
    ap_items = [x for x in items_in if x.side == "payables"]
    ar_sum = sum((x.pending_amount for x in ar_items), Decimal("0.00"))
    ap_sum = sum((x.pending_amount for x in ap_items), Decimal("0.00"))
    ar_unk = [x for x in ar_items if x.due_date_status == "unknown"]
    ap_unk = [x for x in ap_items if x.due_date_status == "unknown"]
    ar_unk_sum = sum((x.pending_amount for x in ar_unk), Decimal("0.00"))
    ap_unk_sum = sum((x.pending_amount for x in ap_unk), Decimal("0.00"))

    if (
        len(ar_items) != int(row["ar_item_count"])
        or len(ap_items) != int(row["ap_item_count"])
        or ar_sum != Decimal(str(row["ar_detail_total"]))
        or ap_sum != Decimal(str(row["ap_detail_total"]))
        or len(ar_unk) != int(row["ar_due_date_unknown_count"])
        or len(ap_unk) != int(row["ap_due_date_unknown_count"])
        or ar_unk_sum != Decimal(str(row["ar_due_date_unknown_total"]))
        or ap_unk_sum != Decimal(str(row["ap_due_date_unknown_total"]))
    ):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Financial snapshot consistency check failed.",
        )

    upload_in = UploadSnapshotInput(
        workspace_id=str(row["workspace_id"]),
        upload_id=str(row["id"]),
        version_number=int(row["version_number"]),
        content_sha256=row["content_sha256"],
        contract_version=row["contract_version"],
        parser_version=row["parser_version"],
        company_id=row["company_id"],
        company_name=row["company_name"],
        as_of_date=row["as_of_date"],
        financial_year_start=row["financial_year_start"],
        currency=row["currency"],
        cash_and_bank=Decimal(str(row["cash_and_bank"])),
        income_fytd=Decimal(str(row["income_fytd"])) if row["income_fytd"] is not None else None,
        expense_fytd=Decimal(str(row["expense_fytd"])) if row["expense_fytd"] is not None else None,
        gst_payable=Decimal(str(row["gst_payable"])) if row["gst_payable"] is not None else None,
        gst_registration_type=row["gst_registration_type"],
        ar_reconciliation_status=row["ar_reconciliation_status"],
        ap_reconciliation_status=row["ap_reconciliation_status"],
    )
    return upload_in, items_in


def _require_valid_session_ref(session_ref: tuple[str, str, str]) -> tuple[str, str, str]:
    if (
        not isinstance(session_ref, tuple)
        or len(session_ref) != 3
        or not all(isinstance(part, str) and bool(part.strip()) for part in session_ref)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Verified server-derived session reference is required.",
        )
    return session_ref


def _revalidate_delivery_authz(
    session: Session,
    *,
    user_id: UUID,
    session_ref: tuple[str, str, str],
    workspace_id: UUID,
) -> None:
    """DI-P01: Unified single-statement post-calculation session + entitlement authorization snapshot."""
    prov, subj, psid = _require_valid_session_ref(session_ref)
    set_transaction_tenant_context(session, user_id=user_id, workspace_id=workspace_id)
    row = session.execute(
        text(
            """
            SELECT s.session_id,
                   s.user_id,
                   s.user_status,
                   s.email_verified,
                   s.session_status,
                   s.expires_at,
                   s.authenticated_at,
                   s.session_revoked_after,
                   now() AS db_now,
                   public.is_active_entitled_cfo_reader(:wid) AS entitled
              FROM public.resolve_active_session(:p, :s, :sid) AS s
            """
        ),
        {"p": prov, "s": subj, "sid": psid, "wid": workspace_id},
    ).mappings().first()
    if (
        row is None
        or row["user_id"] != user_id
        or row["session_status"] != "active"
        or row["user_status"] != "active"
        or not row["email_verified"]
        or row["expires_at"] <= row["db_now"]
        or (row["session_revoked_after"] is not None and row["authenticated_at"] <= row["session_revoked_after"])
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Active session required.")
    if not row["entitled"]:
        check_workspace_agent_access(
            session,
            user_id=user_id,
            workspace_id=workspace_id,
            agent_key="cfo_agent",
            allowed_roles=REPORT_VIEW_ALLOWED_ROLES,
        )
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access revoked during report generation.")


def get_cfo_intelligence(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    upload_id: UUID,
    session_ref: tuple[str, str, str],
    evaluation_date: date | None = None,
) -> dict[str, Any]:
    validated_ref = _require_valid_session_ref(session_ref)
    upload_in, items_in = _load_consistent_snapshot(
        session, user_id=user_id, workspace_id=workspace_id, upload_id=upload_id
    )
    try:
        intel = compute_cfo_intelligence(upload_in, items_in, evaluation_date=evaluation_date)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    _revalidate_delivery_authz(session, user_id=user_id, session_ref=validated_ref, workspace_id=workspace_id)
    return intel


def get_cfo_business_brief(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    upload_id: UUID,
    session_ref: tuple[str, str, str],
    evaluation_date: date | None = None,
) -> dict[str, Any]:
    validated_ref = _require_valid_session_ref(session_ref)
    intel = get_cfo_intelligence(
        session,
        user_id=user_id,
        workspace_id=workspace_id,
        upload_id=upload_id,
        session_ref=validated_ref,
        evaluation_date=evaluation_date,
    )
    brief = render_business_brief(intel)
    _revalidate_delivery_authz(session, user_id=user_id, session_ref=validated_ref, workspace_id=workspace_id)
    return brief


def get_treasury_working_capital(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    upload_id: UUID,
    session_ref: tuple[str, str, str],
    evaluation_date: date | None = None,
    minimum_cash_buffer: Decimal = Decimal("0.00"),
    period_days: int = 365,
    annual_credit_sales: Decimal | None = None,
    annual_credit_purchases: Decimal | None = None,
    annual_cogs: Decimal | None = None,
    inventory_value: Decimal | None = None,
) -> dict[str, Any]:
    validated_ref = _require_valid_session_ref(session_ref)
    upload_in, items_in = _load_consistent_snapshot(
        session, user_id=user_id, workspace_id=workspace_id, upload_id=upload_id
    )
    try:
        result = compute_treasury_and_working_capital(
            upload_in,
            items_in,
            evaluation_date=evaluation_date,
            minimum_cash_buffer=minimum_cash_buffer,
            period_days=period_days,
            annual_credit_sales=annual_credit_sales,
            annual_credit_purchases=annual_credit_purchases,
            annual_cogs=annual_cogs,
            inventory_value=inventory_value,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    _revalidate_delivery_authz(session, user_id=user_id, session_ref=validated_ref, workspace_id=workspace_id)
    return result
