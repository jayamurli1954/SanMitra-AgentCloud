"""Pydantic schemas for Phase 3C financial ingestion APIs."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ValidationIssueResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    severity: Literal["error", "warning"]
    code: str
    message: str
    source_sheet: str | None = None
    source_row: int | None = None
    field_name: str | None = None


class FinancialUploadSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upload_id: UUID
    workspace_id: UUID
    version_number: int
    content_sha256: str
    sanitized_filename: str
    contract_version: str
    parser_version: str
    status: Literal["accepted", "rejected"]
    report_eligible: bool
    is_duplicate: bool = False
    raw_file_retained: bool = False
    company_id: str | None = None
    company_name: str | None = None
    as_of_date: date | None = None
    financial_year_start: date | None = None
    currency: str | None = None
    cash_and_bank: str | None = None
    income_fytd: str | None = None
    expense_fytd: str | None = None
    gst_payable: str | None = None
    gst_registration_type: str | None = None
    ar_control_total: str | None = None
    ap_control_total: str | None = None
    ar_detail_total: str
    ap_detail_total: str
    ar_reconciliation_status: str
    ap_reconciliation_status: str
    ar_item_count: int
    ap_item_count: int
    ar_due_date_unknown_count: int
    ar_due_date_unknown_total: str
    ap_due_date_unknown_count: int
    ap_due_date_unknown_total: str
    uploaded_by_user_id: UUID
    created_at: datetime
    ingestion_engine_available: bool = True
    cfo_execution_engine_available: bool = False
    issues: list[ValidationIssueResponse] = []


class FinancialSnapshotItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    side: Literal["receivables", "payables"]
    party: str
    bill_no: str
    bill_date: date
    due_date: date | None = None
    due_date_status: Literal["known", "unknown"]
    pending_amount: str
    original_amount: str | None = None
    paid_amount: str | None = None
    source_sheet: str
    source_row: int


class FinancialUploadListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    uploads: list[FinancialUploadSummary]
    total: int


class FinancialItemsListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upload_id: UUID
    items: list[FinancialSnapshotItemResponse]
    total: int


def decimal_str(val: Decimal | str | None) -> str | None:
    if val is None:
        return None
    if isinstance(val, Decimal):
        return f"{val:.2f}"
    return f"{Decimal(str(val)):.2f}"
