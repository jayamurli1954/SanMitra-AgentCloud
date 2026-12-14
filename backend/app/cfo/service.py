"""Database-backed service loading accepted snapshots and computing CFO intelligence on demand."""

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
from app.db.context import set_transaction_tenant_context


def _load_eligible_snapshot(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    upload_id: UUID,
) -> tuple[UploadSnapshotInput, list[SnapshotItemInput]]:
    set_transaction_tenant_context(session, user_id=user_id, workspace_id=workspace_id)
    row = session.execute(
        text(
            """
            SELECT id, workspace_id, version_number, content_sha256,
                   contract_version, parser_version, status, report_eligible,
                   company_id, company_name, as_of_date, financial_year_start,
                   currency, cash_and_bank, income_fytd, expense_fytd,
                   gst_payable, gst_registration_type,
                   ar_reconciliation_status, ap_reconciliation_status
              FROM public.financial_uploads
             WHERE id = :uid AND workspace_id = :wid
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

    item_rows = session.execute(
        text(
            """
            SELECT side, party, bill_no, bill_date, due_date, due_date_status,
                   pending_amount, source_sheet, source_row
              FROM public.financial_snapshot_items
             WHERE upload_id = :uid AND workspace_id = :wid
             ORDER BY side ASC, source_row ASC
            """
        ),
        {"uid": upload_id, "wid": workspace_id},
    ).mappings().all()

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
    items_in = [
        SnapshotItemInput(
            side=r["side"],
            party=r["party"],
            bill_no=r["bill_no"],
            bill_date=r["bill_date"],
            due_date=r["due_date"],
            due_date_status=r["due_date_status"],
            pending_amount=Decimal(str(r["pending_amount"])),
            source_sheet=r["source_sheet"],
            source_row=int(r["source_row"]),
        )
        for r in item_rows
    ]
    return upload_in, items_in


def get_cfo_intelligence(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    upload_id: UUID,
    evaluation_date: date | None = None,
) -> dict[str, Any]:
    upload_in, items_in = _load_eligible_snapshot(
        session, user_id=user_id, workspace_id=workspace_id, upload_id=upload_id
    )
    return compute_cfo_intelligence(upload_in, items_in, evaluation_date=evaluation_date)


def get_cfo_business_brief(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    upload_id: UUID,
    evaluation_date: date | None = None,
) -> dict[str, Any]:
    intel = get_cfo_intelligence(
        session,
        user_id=user_id,
        workspace_id=workspace_id,
        upload_id=upload_id,
        evaluation_date=evaluation_date,
    )
    return render_business_brief(intel)
