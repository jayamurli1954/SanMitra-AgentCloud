"""Service layer for Phase 3C financial workbook ingestion."""

from __future__ import annotations

import hashlib
import json
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.db.context import set_transaction_tenant_context
from app.ingestion import CONTRACT_VERSION, PARSER_VERSION
from app.ingestion.isolated_parser import parse_workbook_isolated
from app.ingestion.schemas import (
    FinancialItemsListResponse,
    FinancialSnapshotItemResponse,
    FinancialUploadListResponse,
    FinancialUploadSummary,
    ValidationIssueResponse,
    decimal_str,
)
from app.ingestion.workbook_security import sanitize_filename


def _map_pg_error(exc: DBAPIError) -> HTTPException:
    orig = getattr(exc, "orig", exc)
    sqlstate = getattr(orig, "sqlstate", None)
    raw = str(orig)
    if "AUTH_CONTEXT_REQUIRED" in raw or "SESSION_CONTEXT_REQUIRED" in raw or "SESSION_REVOKED" in raw:
        return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Active authenticated session required.")
    if "INVALID_FINANCIAL_INVARIANT" in raw:
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Financial payload failed consistency checks.")
    if "WORKSPACE_NOT_FOUND" in raw:
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")
    if "WORKSPACE_NOT_ACTIVE" in raw:
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Workspace is not active.")
    if "ACCOUNT_NOT_ELIGIBLE" in raw:
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is not eligible.")
    if "ROLE_NOT_PERMITTED" in raw:
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient workspace role.")
    if "AGENT_NOT_ENTITLED" in raw:
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Workspace is not entitled to cfo_agent.")
    if sqlstate == "53300" or "53300" in raw or "SIMULATED_AUDIT_DOWN" in raw:
        return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Audit service unavailable.")
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to persist financial upload.")


def _fetch_issues(session: Session, upload_id: UUID) -> list[ValidationIssueResponse]:
    rows = session.execute(
        text(
            """
            SELECT severity, code, message, source_sheet, source_row, field_name
              FROM public.financial_validation_issues
             WHERE upload_id = :uid
             ORDER BY severity ASC, source_sheet ASC NULLS FIRST, source_row ASC NULLS FIRST, id ASC
            """
        ),
        {"uid": upload_id},
    ).mappings().all()
    return [
        ValidationIssueResponse(
            severity=r["severity"],
            code=r["code"],
            message=r["message"],
            source_sheet=r["source_sheet"],
            source_row=r["source_row"],
            field_name=r["field_name"],
        )
        for r in rows
    ]


def _row_to_summary(row: dict, *, is_duplicate: bool = False, issues: list[ValidationIssueResponse] | None = None) -> FinancialUploadSummary:
    return FinancialUploadSummary(
        upload_id=row["id"],
        workspace_id=row["workspace_id"],
        version_number=int(row["version_number"]),
        content_sha256=row["content_sha256"],
        sanitized_filename=row["sanitized_filename"],
        contract_version=row["contract_version"],
        parser_version=row["parser_version"],
        status=row["status"],
        report_eligible=bool(row["report_eligible"]),
        is_duplicate=is_duplicate,
        raw_file_retained=bool(row["raw_file_retained"]),
        company_id=row["company_id"],
        company_name=row["company_name"],
        as_of_date=row["as_of_date"],
        financial_year_start=row["financial_year_start"],
        currency=row["currency"],
        cash_and_bank=decimal_str(row["cash_and_bank"]),
        income_fytd=decimal_str(row["income_fytd"]),
        expense_fytd=decimal_str(row["expense_fytd"]),
        gst_payable=decimal_str(row["gst_payable"]),
        gst_registration_type=row["gst_registration_type"],
        ar_control_total=decimal_str(row["ar_control_total"]),
        ap_control_total=decimal_str(row["ap_control_total"]),
        ar_detail_total=decimal_str(row["ar_detail_total"]) or "0.00",
        ap_detail_total=decimal_str(row["ap_detail_total"]) or "0.00",
        ar_reconciliation_status=row["ar_reconciliation_status"],
        ap_reconciliation_status=row["ap_reconciliation_status"],
        ar_item_count=int(row["ar_item_count"]),
        ap_item_count=int(row["ap_item_count"]),
        ar_due_date_unknown_count=int(row["ar_due_date_unknown_count"]),
        ar_due_date_unknown_total=decimal_str(row["ar_due_date_unknown_total"]) or "0.00",
        ap_due_date_unknown_count=int(row["ap_due_date_unknown_count"]),
        ap_due_date_unknown_total=decimal_str(row["ap_due_date_unknown_total"]) or "0.00",
        uploaded_by_user_id=row["uploaded_by_user_id"],
        created_at=row["created_at"],
        ingestion_engine_available=True,
        cfo_execution_engine_available=False,
        issues=issues or [],
    )


def submit_financial_workbook(
    session: Session,
    *,
    user_id: UUID,
    session_id: UUID,
    workspace_id: UUID,
    content: bytes,
    filename: str | None,
) -> tuple[FinancialUploadSummary, int]:
    safe_name = sanitize_filename(filename)
    sha256_hex = hashlib.sha256(content).hexdigest()
    parsed = parse_workbook_isolated(content, filename=safe_name)

    set_transaction_tenant_context(session, user_id=user_id, workspace_id=workspace_id)
    try:
        res = session.execute(
            text(
                """
                SELECT upload_id, version_number, status, report_eligible, is_duplicate
                  FROM public.record_financial_upload(
                      :wid, :sid, :sha, :fname, :cver, :pver, :status,
                      CAST(:summary AS jsonb), CAST(:items AS jsonb), CAST(:issues AS jsonb)
                  )
                """
            ),
            {
                "wid": workspace_id,
                "sid": session_id,
                "sha": sha256_hex,
                "fname": safe_name,
                "cver": CONTRACT_VERSION,
                "pver": PARSER_VERSION,
                "status": parsed.status,
                "summary": json.dumps(parsed.summary, separators=(",", ":")),
                "items": json.dumps(parsed.items, separators=(",", ":")),
                "issues": json.dumps([i.to_dict() for i in parsed.issues], separators=(",", ":")),
            },
        ).mappings().one()
    except DBAPIError as exc:
        session.rollback()
        raise _map_pg_error(exc) from None

    upload_id = res["upload_id"]
    is_dup = bool(res["is_duplicate"])
    upload_row = session.execute(
        text("SELECT * FROM public.financial_uploads WHERE id = :uid AND workspace_id = :wid"),
        {"uid": upload_id, "wid": workspace_id},
    ).mappings().one()
    issues = _fetch_issues(session, upload_id)
    session.commit()

    summary = _row_to_summary(dict(upload_row), is_duplicate=is_dup, issues=issues)
    if parsed.status == "rejected":
        return summary, status.HTTP_422_UNPROCESSABLE_CONTENT
    return summary, (status.HTTP_200_OK if is_dup else status.HTTP_201_CREATED)


def list_financial_uploads(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    limit: int = 50,
    offset: int = 0,
) -> FinancialUploadListResponse:
    set_transaction_tenant_context(session, user_id=user_id, workspace_id=workspace_id)
    total = int(
        session.execute(
            text("SELECT count(*) FROM public.financial_uploads WHERE workspace_id = :wid"),
            {"wid": workspace_id},
        ).scalar()
        or 0
    )
    rows = session.execute(
        text(
            """
            SELECT *
              FROM public.financial_uploads
             WHERE workspace_id = :wid
             ORDER BY version_number DESC
             LIMIT :lim OFFSET :off
            """
        ),
        {"wid": workspace_id, "lim": limit, "off": offset},
    ).mappings().all()
    uploads = [_row_to_summary(dict(r), issues=_fetch_issues(session, r["id"])) for r in rows]
    return FinancialUploadListResponse(uploads=uploads, total=total)


def get_financial_upload(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    upload_id: UUID,
) -> FinancialUploadSummary:
    set_transaction_tenant_context(session, user_id=user_id, workspace_id=workspace_id)
    row = session.execute(
        text("SELECT * FROM public.financial_uploads WHERE id = :uid AND workspace_id = :wid"),
        {"uid": upload_id, "wid": workspace_id},
    ).mappings().first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Financial upload not found.")
    return _row_to_summary(dict(row), issues=_fetch_issues(session, upload_id))


def list_financial_upload_items(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    upload_id: UUID,
    side: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> FinancialItemsListResponse:
    set_transaction_tenant_context(session, user_id=user_id, workspace_id=workspace_id)
    exists = session.execute(
        text("SELECT 1 FROM public.financial_uploads WHERE id = :uid AND workspace_id = :wid"),
        {"uid": upload_id, "wid": workspace_id},
    ).first()
    if exists is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Financial upload not found.")

    params: dict = {
        "uid": upload_id,
        "wid": workspace_id,
        "side": side or None,
        "lim": limit,
        "off": offset,
    }

    total = int(
        session.execute(
            text(
                "SELECT count(*) FROM public.financial_snapshot_items "
                "WHERE upload_id = :uid AND workspace_id = :wid "
                "AND (CAST(:side AS text) IS NULL OR side = CAST(:side AS text))"
            ),
            params,
        ).scalar()
        or 0
    )
    rows = session.execute(
        text(
            """
            SELECT id, side, party, bill_no, bill_date, due_date, due_date_status,
                   pending_amount, original_amount, paid_amount, source_sheet, source_row
              FROM public.financial_snapshot_items
             WHERE upload_id = :uid AND workspace_id = :wid
               AND (CAST(:side AS text) IS NULL OR side = CAST(:side AS text))
             ORDER BY side ASC, source_row ASC
             LIMIT :lim OFFSET :off
            """
        ),
        params,
    ).mappings().all()
    items = [
        FinancialSnapshotItemResponse(
            id=r["id"],
            side=r["side"],
            party=r["party"],
            bill_no=r["bill_no"],
            bill_date=r["bill_date"],
            due_date=r["due_date"],
            due_date_status=r["due_date_status"],
            pending_amount=decimal_str(r["pending_amount"]) or "0.00",
            original_amount=decimal_str(r["original_amount"]),
            paid_amount=decimal_str(r["paid_amount"]),
            source_sheet=r["source_sheet"],
            source_row=int(r["source_row"]),
        )
        for r in rows
    ]
    return FinancialItemsListResponse(upload_id=upload_id, items=items, total=total)
