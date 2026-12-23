"""CFO-07 (Cost & Profitability) & CFO-08 (Strategic Decision Support) API router."""

from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.auth.request_context import AuthenticatedContext, get_active_session_context
from app.cfo.cost_strategy import compute_cvp_analysis, compute_make_or_buy
from app.cfo.planning_performance import parse_optional_decimal
from app.entitlements.service import REPORT_VIEW_ALLOWED_ROLES, require_entitled_agent

router = APIRouter(
    prefix="/v1/workspaces/{workspace_id}/cfo",
    tags=["cfo-cost-strategy"],
)

_NO_STORE_HEADERS = {
    "Cache-Control": "private, no-store",
    "Pragma": "no-cache",
    "X-Content-Type-Options": "nosniff",
}


class CvpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currency: str = Field(default="INR", min_length=3, max_length=8)
    selling_price_per_unit: str
    variable_cost_per_unit: str
    fixed_costs: str
    units_sold: str | None = None


class MakeOrBuyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currency: str = Field(default="INR", min_length=3, max_length=8)
    volume_units: str
    make_fixed_cost: str
    make_variable_cost_per_unit: str
    buy_unit_price: str
    make_opportunity_cost: str | None = None
    buy_fixed_setup_cost: str | None = None
    avoidable_fixed_cost: str | None = None


def _req_dec(raw: str, field: str) -> Decimal:
    val = parse_optional_decimal(raw, field_name=field)
    if val is None:
        raise ValueError(f"{field} is required.")
    return val


@router.post("/cost/cvp")
async def post_cvp_analysis(
    workspace_id: UUID,
    body: CvpRequest,
    _ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
) -> JSONResponse:
    try:
        payload = compute_cvp_analysis(
            selling_price_per_unit=_req_dec(body.selling_price_per_unit, "selling_price_per_unit"),
            variable_cost_per_unit=_req_dec(body.variable_cost_per_unit, "variable_cost_per_unit"),
            fixed_costs=_req_dec(body.fixed_costs, "fixed_costs"),
            units_sold=parse_optional_decimal(body.units_sold, field_name="units_sold"),
            currency=body.currency,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.post("/strategy/make-or-buy")
async def post_make_or_buy(
    workspace_id: UUID,
    body: MakeOrBuyRequest,
    _ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
) -> JSONResponse:
    try:
        payload = compute_make_or_buy(
            volume_units=_req_dec(body.volume_units, "volume_units"),
            make_fixed_cost=_req_dec(body.make_fixed_cost, "make_fixed_cost"),
            make_variable_cost_per_unit=_req_dec(body.make_variable_cost_per_unit, "make_variable_cost_per_unit"),
            buy_unit_price=_req_dec(body.buy_unit_price, "buy_unit_price"),
            make_opportunity_cost=parse_optional_decimal(body.make_opportunity_cost, field_name="make_opportunity_cost") or Decimal("0.00"),
            buy_fixed_setup_cost=parse_optional_decimal(body.buy_fixed_setup_cost, field_name="buy_fixed_setup_cost") or Decimal("0.00"),
            avoidable_fixed_cost=parse_optional_decimal(body.avoidable_fixed_cost, field_name="avoidable_fixed_cost") or Decimal("0.00"),
            currency=body.currency,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)
