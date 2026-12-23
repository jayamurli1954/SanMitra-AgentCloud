"""CFO-09 (CapEx & Investment Appraisal) & CFO-10 (Corporate Finance) API router."""

from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.auth.request_context import AuthenticatedContext, get_active_session_context
from app.cfo.capex_corpfina import compute_capex_appraisal, compute_corporate_finance_summary
from app.cfo.planning_performance import parse_optional_decimal
from app.entitlements.service import REPORT_VIEW_ALLOWED_ROLES, require_entitled_agent

router = APIRouter(
    prefix="/v1/workspaces/{workspace_id}/cfo",
    tags=["cfo-capex-corpfina"],
)

_NO_STORE_HEADERS = {
    "Cache-Control": "private, no-store",
    "Pragma": "no-cache",
    "X-Content-Type-Options": "nosniff",
}


class CapexRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currency: str = Field(default="INR", min_length=3, max_length=8)
    initial_outlay: str
    discount_rate_pct: str
    cash_flows: list[str] = Field(min_length=1, max_length=50)
    terminal_net_cash: str | None = None


class CorpFinRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currency: str = Field(default="INR", min_length=3, max_length=8)
    cash_available_for_debt_service: str | None = None
    principal_due: str | None = None
    interest_due: str | None = None
    equity_value: str | None = None
    debt_value: str | None = None
    cost_of_equity_pct: str | None = None
    pre_tax_cost_of_debt_pct: str | None = None
    effective_tax_rate_pct: str | None = None
    committed_facility_limit: str | None = None
    drawn_amount: str | None = None


def _req_dec(raw: str, field: str) -> Decimal:
    val = parse_optional_decimal(raw, field_name=field)
    if val is None:
        raise ValueError(f"{field} is required.")
    return val


@router.post("/capex/appraisal")
async def post_capex_appraisal(
    workspace_id: UUID,
    body: CapexRequest,
    _ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
) -> JSONResponse:
    try:
        flows = [_req_dec(x, f"cash_flows[{i}]") for i, x in enumerate(body.cash_flows)]
        payload = compute_capex_appraisal(
            initial_outlay=_req_dec(body.initial_outlay, "initial_outlay"),
            discount_rate_pct=_req_dec(body.discount_rate_pct, "discount_rate_pct"),
            cash_flows=flows,
            terminal_net_cash=parse_optional_decimal(body.terminal_net_cash, field_name="terminal_net_cash") or Decimal("0"),
            currency=body.currency,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.post("/corporate-finance/summary")
async def post_corporate_finance_summary(
    workspace_id: UUID,
    body: CorpFinRequest,
    _ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
) -> JSONResponse:
    try:
        payload = compute_corporate_finance_summary(
            cash_available_for_debt_service=parse_optional_decimal(body.cash_available_for_debt_service, field_name="cash_available_for_debt_service"),
            principal_due=parse_optional_decimal(body.principal_due, field_name="principal_due"),
            interest_due=parse_optional_decimal(body.interest_due, field_name="interest_due"),
            equity_value=parse_optional_decimal(body.equity_value, field_name="equity_value"),
            debt_value=parse_optional_decimal(body.debt_value, field_name="debt_value"),
            cost_of_equity_pct=parse_optional_decimal(body.cost_of_equity_pct, field_name="cost_of_equity_pct"),
            pre_tax_cost_of_debt_pct=parse_optional_decimal(body.pre_tax_cost_of_debt_pct, field_name="pre_tax_cost_of_debt_pct"),
            effective_tax_rate_pct=parse_optional_decimal(body.effective_tax_rate_pct, field_name="effective_tax_rate_pct"),
            committed_facility_limit=parse_optional_decimal(body.committed_facility_limit, field_name="committed_facility_limit"),
            drawn_amount=parse_optional_decimal(body.drawn_amount, field_name="drawn_amount"),
            currency=body.currency,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)
