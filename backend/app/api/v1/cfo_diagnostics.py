"""CFO-01 (Diagnostic Readiness) & CFO-02 (Accounting Oversight) API router."""

from __future__ import annotations

from decimal import Decimal
import io
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from openpyxl import load_workbook
from pydantic import BaseModel, ConfigDict, Field

from app.api.v1.financial_ingestion import _read_streamed_body
from app.auth.request_context import AuthenticatedContext, get_active_session_context
from app.cfo.diagnostics_accounting import (
    DatasetReadinessInput,
    TrialBalanceLineInput,
    check_trial_balance_integrity,
    evaluate_diagnostic_readiness,
    reconcile_bank_to_book,
)
from app.cfo.financial_statements import StatementAccountLine, compute_financial_statements
from app.cfo.planning_performance import parse_optional_decimal
from app.entitlements.service import REPORT_VIEW_ALLOWED_ROLES, require_entitled_agent
from app.ingestion.workbook_security import WorkbookSecurityError, validate_xlsx_bytes

router = APIRouter(
    prefix="/v1/workspaces/{workspace_id}/cfo",
    tags=["cfo-diagnostics-accounting"],
)

_NO_STORE_HEADERS = {
    "Cache-Control": "private, no-store",
    "Pragma": "no-cache",
    "X-Content-Type-Options": "nosniff",
}


class DatasetItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_name: str = Field(min_length=1, max_length=120)
    has_source_evidence: bool
    reconciled: bool
    is_fresh: bool
    has_critical_blocker: bool = False
    notes: str | None = Field(default=None, max_length=500)


class ReadinessRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_name: str = Field(min_length=1, max_length=160)
    diagnostic_depth: Literal["essential", "comprehensive", "strategic"] = "essential"
    datasets: list[DatasetItem] = Field(min_length=1, max_length=50)


class TrialBalanceLinePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_code: str = Field(min_length=1, max_length=40)
    account_name: str = Field(min_length=1, max_length=160)
    debit: str
    credit: str
    account_type: str | None = Field(default=None, max_length=60)
    prior_closing_net: str | None = None
    current_opening_net: str | None = None


class TrialBalanceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currency: str = Field(default="INR", min_length=3, max_length=8)
    lines: list[TrialBalanceLinePayload] = Field(min_length=1, max_length=1000)


class BankReconRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currency: str = Field(default="INR", min_length=3, max_length=8)
    book_balance: str
    bank_statement_balance: str
    deposits_in_transit: str | None = None
    unpresented_cheques: str | None = None
    bank_charges_unrecorded: str | None = None
    direct_credits_unrecorded: str | None = None


def _req_dec(raw: str, field: str) -> Decimal:
    val = parse_optional_decimal(raw, field_name=field)
    if val is None:
        raise ValueError(f"{field} is required.")
    return val


@router.post("/diagnostics/readiness")
async def post_diagnostic_readiness(
    workspace_id: UUID,
    body: ReadinessRequest,
    _ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
) -> JSONResponse:
    try:
        items = [
            DatasetReadinessInput(
                dataset_name=d.dataset_name,
                has_source_evidence=d.has_source_evidence,
                reconciled=d.reconciled,
                is_fresh=d.is_fresh,
                has_critical_blocker=d.has_critical_blocker,
                notes=d.notes,
            )
            for d in body.datasets
        ]
        payload = evaluate_diagnostic_readiness(
            company_name=body.company_name,
            diagnostic_depth=body.diagnostic_depth,
            datasets=items,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.post("/accounting/trial-balance-check")
async def post_trial_balance_check(
    workspace_id: UUID,
    body: TrialBalanceRequest,
    _ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
) -> JSONResponse:
    try:
        lines = [
            TrialBalanceLineInput(
                account_code=ln.account_code,
                account_name=ln.account_name,
                debit=_req_dec(ln.debit, f"lines[{i}].debit"),
                credit=_req_dec(ln.credit, f"lines[{i}].credit"),
                account_type=ln.account_type,
                prior_closing_net=parse_optional_decimal(ln.prior_closing_net, field_name=f"lines[{i}].prior_closing_net"),
                current_opening_net=parse_optional_decimal(ln.current_opening_net, field_name=f"lines[{i}].current_opening_net"),
            )
            for i, ln in enumerate(body.lines)
        ]
        payload = check_trial_balance_integrity(lines, currency=body.currency)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.post("/accounting/bank-reconciliation")
async def post_bank_reconciliation(
    workspace_id: UUID,
    body: BankReconRequest,
    _ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
) -> JSONResponse:
    try:
        payload = reconcile_bank_to_book(
            book_balance=_req_dec(body.book_balance, "book_balance"),
            bank_statement_balance=_req_dec(body.bank_statement_balance, "bank_statement_balance"),
            deposits_in_transit=parse_optional_decimal(body.deposits_in_transit, field_name="deposits_in_transit") or Decimal("0.00"),
            unpresented_cheques=parse_optional_decimal(body.unpresented_cheques, field_name="unpresented_cheques") or Decimal("0.00"),
            bank_charges_unrecorded=parse_optional_decimal(body.bank_charges_unrecorded, field_name="bank_charges_unrecorded") or Decimal("0.00"),
            direct_credits_unrecorded=parse_optional_decimal(body.direct_credits_unrecorded, field_name="direct_credits_unrecorded") or Decimal("0.00"),
            currency=body.currency,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


class StatementLinePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_code: str = Field(min_length=1, max_length=40)
    account_name: str = Field(min_length=1, max_length=160)
    account_type: str = Field(min_length=1, max_length=40)
    subtype: str = Field(default="", max_length=60)
    debit: str
    credit: str


class FinancialStatementsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_name: str = Field(default="Entity", min_length=1, max_length=160)
    as_of_date: str | None = Field(default=None, max_length=32)
    currency: str = Field(default="INR", min_length=3, max_length=8)
    lines: list[StatementLinePayload] = Field(min_length=1, max_length=2000)


@router.post("/accounting/financial-statements")
async def post_financial_statements(
    workspace_id: UUID,
    body: FinancialStatementsRequest,
    _ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
) -> JSONResponse:
    try:
        lines = [
            StatementAccountLine(
                account_code=ln.account_code,
                account_name=ln.account_name,
                account_type=ln.account_type,
                subtype=ln.subtype,
                debit=_req_dec(ln.debit, f"lines[{i}].debit"),
                credit=_req_dec(ln.credit, f"lines[{i}].credit"),
            )
            for i, ln in enumerate(body.lines)
        ]
        payload = compute_financial_statements(
            lines,
            company_name=body.company_name,
            as_of_date=body.as_of_date,
            currency=body.currency,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.post("/accounting/financial-statements-upload")
async def post_financial_statements_upload(
    workspace_id: UUID,
    request: Request,
    _ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
) -> JSONResponse:
    raw = await _read_streamed_body(request)
    filename = request.headers.get("x-filename", "workbook.xlsx")
    try:
        validate_xlsx_bytes(raw, filename=filename)
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        tb_sheet = next((s for s in wb.sheetnames if s.strip().lower().replace(" ", "") == "trialbalance"), None)
        if tb_sheet is None:
            raise ValueError("Workbook does not contain a 'TrialBalance' sheet.")

        company_name = "Entity"
        as_of_date = None
        sum_sheet = next((s for s in wb.sheetnames if s.strip().lower() == "summary"), None)
        if sum_sheet:
            for row in wb[sum_sheet].iter_rows(max_row=25, max_col=2, values_only=True):
                if not row or row[0] is None:
                    continue
                k = str(row[0]).strip().lower()
                v = str(row[1]).strip() if row[1] is not None else ""
                if k == "company name" and v:
                    company_name = v
                elif k == "as of date" and v:
                    as_of_date = v

        ws = wb[tb_sheet]
        rows_iter = ws.iter_rows(values_only=True)
        hdr = [str(c).strip().lower() if c is not None else "" for c in (next(rows_iter, None) or [])]
        col_idx = {h: i for i, h in enumerate(hdr)}
        required_cols = ("account code", "account name", "account type", "debit", "credit")
        if not all(c in col_idx for c in required_cols):
            raise ValueError(
                "TrialBalance sheet must include columns: Account Code, Account Name, Account Type, Debit, Credit."
            )

        lines: list[StatementAccountLine] = []
        sub_i = col_idx.get("subtype")
        for r_idx, row in enumerate(rows_iter, start=2):
            if not row or all(c is None or str(c).strip() == "" for c in row):
                continue
            code = str(row[col_idx["account code"]] or "").strip()
            name = str(row[col_idx["account name"]] or "").strip()
            atype = str(row[col_idx["account type"]] or "").strip()
            sub = str(row[sub_i] or "").strip() if sub_i is not None and sub_i < len(row) else ""
            d_val = parse_optional_decimal(
                str(row[col_idx["debit"]]) if row[col_idx["debit"]] is not None else "0",
                field_name=f"TrialBalance row {r_idx} debit",
            )
            c_val = parse_optional_decimal(
                str(row[col_idx["credit"]]) if row[col_idx["credit"]] is not None else "0",
                field_name=f"TrialBalance row {r_idx} credit",
            )
            lines.append(
                StatementAccountLine(
                    account_code=code,
                    account_name=name,
                    account_type=atype,
                    subtype=sub,
                    debit=d_val or Decimal("0.00"),
                    credit=c_val or Decimal("0.00"),
                )
            )
        wb.close()
        payload = compute_financial_statements(lines, company_name=company_name, as_of_date=as_of_date)
    except WorkbookSecurityError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)
