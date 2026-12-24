"""CFO-03 (Planning & Budgeting) & CFO-06 (Performance KPIs) API router."""

from __future__ import annotations

from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.auth.request_context import AuthenticatedContext, get_active_session_context
from app.cfo.planning_performance import (
    BudgetLineInput,
    compute_budget_variance,
    compute_performance_kpis,
    parse_optional_decimal,
    simulate_runway,
)
from app.entitlements.service import REPORT_VIEW_ALLOWED_ROLES, require_entitled_agent

router = APIRouter(
    prefix="/v1/workspaces/{workspace_id}/cfo",
    tags=["cfo-planning-performance"],
)

_NO_STORE_HEADERS = {
    "Cache-Control": "private, no-store",
    "Pragma": "no-cache",
    "X-Content-Type-Options": "nosniff",
}


class BudgetLinePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str = Field(min_length=1, max_length=120)
    direction: Literal["higher_is_better", "lower_is_better"]
    budget_amount: str
    actual_amount: str
    remaining_forecast_amount: str | None = None
    period_label: str = Field(default="FYTD", max_length=40)


class VarianceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currency: str = Field(default="INR", min_length=3, max_length=8)
    lines: list[BudgetLinePayload] = Field(min_length=1, max_length=100)


class KpiRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currency: str = Field(default="INR", min_length=3, max_length=8)
    revenue: str | None = None
    cogs: str | None = None
    opex: str | None = None
    ebitda: str | None = None
    ebit: str | None = None
    interest_expense: str | None = None
    net_profit: str | None = None
    current_assets: str | None = None
    inventory: str | None = None
    current_liabilities: str | None = None
    total_debt: str | None = None
    total_equity: str | None = None


class SimulateRunwayRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: UUID | None = None
    currency: str = Field(default="INR", min_length=3, max_length=8)
    as_of_date: date | None = None
    current_cash: str
    monthly_revenue: str
    monthly_opex: str
    overdue_ar: str = "0"
    delta_monthly_opex: str = "0"
    ar_collection_pct: str = "0"
    mom_revenue_growth_pct: str = "0"
    horizon_months: int = Field(default=12, ge=1, le=24)


@router.post("/planning/variance")
async def post_budget_variance(
    workspace_id: UUID,
    body: VarianceRequest,
    _ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
) -> JSONResponse:
    try:
        parsed_lines = []
        for idx, line in enumerate(body.lines):
            b = parse_optional_decimal(line.budget_amount, field_name=f"lines[{idx}].budget_amount")
            a = parse_optional_decimal(line.actual_amount, field_name=f"lines[{idx}].actual_amount")
            if b is None or a is None:
                raise ValueError(f"lines[{idx}] requires both budget_amount and actual_amount.")
            rem = parse_optional_decimal(
                line.remaining_forecast_amount,
                field_name=f"lines[{idx}].remaining_forecast_amount",
            )
            parsed_lines.append(
                BudgetLineInput(
                    category=line.category,
                    direction=line.direction,
                    budget_amount=b,
                    actual_amount=a,
                    remaining_forecast_amount=rem,
                    period_label=line.period_label,
                )
            )
        payload = compute_budget_variance(parsed_lines, currency=body.currency)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.post("/simulate")
async def post_simulate_runway(
    workspace_id: UUID,
    body: SimulateRunwayRequest,
    _ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
) -> JSONResponse:
    try:
        current_cash = parse_optional_decimal(body.current_cash, field_name="current_cash")
        monthly_revenue = parse_optional_decimal(body.monthly_revenue, field_name="monthly_revenue")
        monthly_opex = parse_optional_decimal(body.monthly_opex, field_name="monthly_opex")
        if current_cash is None or monthly_revenue is None or monthly_opex is None:
            raise ValueError("current_cash, monthly_revenue, and monthly_opex are required.")
        overdue_ar = parse_optional_decimal(body.overdue_ar, field_name="overdue_ar")
        delta_opex = parse_optional_decimal(body.delta_monthly_opex, field_name="delta_monthly_opex")
        ar_pct = parse_optional_decimal(body.ar_collection_pct, field_name="ar_collection_pct")
        growth_pct = parse_optional_decimal(body.mom_revenue_growth_pct, field_name="mom_revenue_growth_pct")
        payload = simulate_runway(
            current_cash=current_cash,
            monthly_revenue=monthly_revenue,
            monthly_opex=monthly_opex,
            overdue_ar=overdue_ar if overdue_ar is not None else parse_optional_decimal("0", field_name="overdue_ar"),
            delta_monthly_opex=delta_opex if delta_opex is not None else parse_optional_decimal("0", field_name="delta_monthly_opex"),
            ar_collection_pct=ar_pct if ar_pct is not None else parse_optional_decimal("0", field_name="ar_collection_pct"),
            mom_revenue_growth_pct=growth_pct if growth_pct is not None else parse_optional_decimal("0", field_name="mom_revenue_growth_pct"),
            horizon_months=body.horizon_months,
            as_of_date=body.as_of_date,
            currency=body.currency,
            snapshot_id=str(body.snapshot_id) if body.snapshot_id else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.post("/performance/kpis")
async def post_performance_kpis(
    workspace_id: UUID,
    body: KpiRequest,
    _ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
) -> JSONResponse:
    try:
        payload = compute_performance_kpis(
            revenue=parse_optional_decimal(body.revenue, field_name="revenue"),
            cogs=parse_optional_decimal(body.cogs, field_name="cogs"),
            opex=parse_optional_decimal(body.opex, field_name="opex"),
            ebitda=parse_optional_decimal(body.ebitda, field_name="ebitda"),
            ebit=parse_optional_decimal(body.ebit, field_name="ebit"),
            interest_expense=parse_optional_decimal(body.interest_expense, field_name="interest_expense"),
            net_profit=parse_optional_decimal(body.net_profit, field_name="net_profit"),
            current_assets=parse_optional_decimal(body.current_assets, field_name="current_assets"),
            inventory=parse_optional_decimal(body.inventory, field_name="inventory"),
            current_liabilities=parse_optional_decimal(body.current_liabilities, field_name="current_liabilities"),
            total_debt=parse_optional_decimal(body.total_debt, field_name="total_debt"),
            total_equity=parse_optional_decimal(body.total_equity, field_name="total_equity"),
            currency=body.currency,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.post("/simulate")
async def post_simulate_runway(
    workspace_id: UUID,
    body: SimulateRunwayRequest,
    _ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
) -> JSONResponse:
    try:
        current_cash = parse_optional_decimal(body.current_cash, field_name="current_cash")
        monthly_revenue = parse_optional_decimal(body.monthly_revenue, field_name="monthly_revenue")
        monthly_opex = parse_optional_decimal(body.monthly_opex, field_name="monthly_opex")
        if current_cash is None or monthly_revenue is None or monthly_opex is None:
            raise ValueError("current_cash, monthly_revenue, and monthly_opex are required.")
        overdue_ar = parse_optional_decimal(body.overdue_ar, field_name="overdue_ar")
        delta_opex = parse_optional_decimal(body.delta_monthly_opex, field_name="delta_monthly_opex")
        ar_pct = parse_optional_decimal(body.ar_collection_pct, field_name="ar_collection_pct")
        growth_pct = parse_optional_decimal(body.mom_revenue_growth_pct, field_name="mom_revenue_growth_pct")
        payload = simulate_runway(
            current_cash=current_cash,
            monthly_revenue=monthly_revenue,
            monthly_opex=monthly_opex,
            overdue_ar=overdue_ar if overdue_ar is not None else parse_optional_decimal("0", field_name="overdue_ar"),
            delta_monthly_opex=delta_opex if delta_opex is not None else parse_optional_decimal("0", field_name="delta_monthly_opex"),
            ar_collection_pct=ar_pct if ar_pct is not None else parse_optional_decimal("0", field_name="ar_collection_pct"),
            mom_revenue_growth_pct=growth_pct if growth_pct is not None else parse_optional_decimal("0", field_name="mom_revenue_growth_pct"),
            horizon_months=body.horizon_months,
            as_of_date=body.as_of_date,
            currency=body.currency,
            snapshot_id=str(body.snapshot_id) if body.snapshot_id else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)
