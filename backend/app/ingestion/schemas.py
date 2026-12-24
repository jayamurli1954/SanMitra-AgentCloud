"""Pydantic schemas for Phase 3C financial ingestion APIs."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

SnapshotSourceType = Literal["manual_xlsx", "csv_import", "api_sync"]


def _coerce_exact_decimal(value: Any) -> Decimal:
    """Coerce int, str, or Decimal into finite Decimal without binary float drift."""
    if isinstance(value, bool):
        raise ValueError("Boolean is not a valid decimal value.")
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("Decimal value must be finite.")
        return value
    try:
        dec = Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Invalid decimal value.") from exc
    if not dec.is_finite():
        raise ValueError("Decimal value must be finite.")
    return dec


ExactDecimal = Annotated[Decimal, BeforeValidator(_coerce_exact_decimal)]


class ApAgingItemSchemaV1(BaseModel):
    model_config = ConfigDict(extra="forbid")

    party: str = Field(min_length=1, max_length=200)
    bill_no: str = Field(min_length=1, max_length=100)
    bill_date: date
    due_date: date | None = None
    pending_amount: ExactDecimal
    is_msme: bool = False


class GstSummarySchemaV1(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filing_period: str | None = Field(default=None, max_length=32)
    gstr1_taxable_value: ExactDecimal | None = None
    gstr2b_itc_available: ExactDecimal | None = None
    gst_payable: ExactDecimal | None = None


class SnapshotSchemaV1(BaseModel):
    """Canonical frozen ingestion contract shared by .xlsx, CSV, and API sync."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["v1"] = "v1"
    source_type: SnapshotSourceType = "manual_xlsx"
    company_name: str = Field(min_length=1, max_length=200)
    as_of_date: date
    financial_year_start: date
    currency: str = Field(default="INR", min_length=3, max_length=8)
    cash_and_bank: ExactDecimal | None = None
    income_fytd: ExactDecimal | None = None
    expense_fytd: ExactDecimal | None = None
    ap_aging: list[ApAgingItemSchemaV1] = Field(default_factory=list)
    gst_summary: GstSummarySchemaV1 | None = None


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
    source_type: SnapshotSourceType = "manual_xlsx"
    ingestion_engine_available: bool = True
    cfo_execution_engine_available: bool = False
    ai_narrative_enabled: bool = False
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
