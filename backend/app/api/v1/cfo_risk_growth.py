"""CFO-11 (Risk Concentration HHI & Expected Loss) & CFO-16 (Growth & Enterprise Value) API router."""

from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.auth.request_context import AuthenticatedContext, get_active_session_context
from app.cfo.planning_performance import parse_optional_decimal
from app.cfo.risk_growth import (
    ExposureItem,
    LossScenario,
    compute_concentration_hhi,
    compute_expected_loss,
    compute_growth_and_value,
)
from app.entitlements.service import REPORT_VIEW_ALLOWED_ROLES, require_entitled_agent

router = APIRouter(
    prefix="/v1/workspaces/{workspace_id}/cfo",
    tags=["cfo-risk-growth"],
)

_NO_STORE_HEADERS = {
    "Cache-Control": "private, no-store",
    "Pragma": "no-cache",
    "X-Content-Type-Options": "nosniff",
}


class ExposurePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    counterparty: str = Field(min_length=1, max_length=120)
    amount: str


class HhiRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currency: str = Field(default="INR", min_length=3, max_length=8)
    exposures: list[ExposurePayload] = Field(min_length=1, max_length=200)


class ScenarioPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: str = Field(min_length=1, max_length=120)
    probability: str
    loss_amount: str


class ExpectedLossRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currency: str = Field(default="INR", min_length=3, max_length=8)
    scenarios: list[ScenarioPayload] = Field(min_length=1, max_length=50)


class GrowthValueRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currency: str = Field(default="INR", min_length=3, max_length=8)
    prior_revenue: str | None = None
    current_revenue: str | None = None
    ebitda: str | None = None
    nopat: str | None = None
    invested_capital: str | None = None
    wacc_pct: str | None = None
    ev_ebitda_multiple: str | None = None
    net_debt: str | None = None


def _req_dec(raw: str, field: str) -> Decimal:
    val = parse_optional_decimal(raw, field_name=field)
    if val is None:
        raise ValueError(f"{field} is required.")
    return val


@router.post("/risk/concentration-hhi")
async def post_concentration_hhi(
    workspace_id: UUID,
    body: HhiRequest,
    _ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
) -> JSONResponse:
    try:
        items = [
            ExposureItem(counterparty=e.counterparty, amount=_req_dec(e.amount, f"exposures[{i}].amount"))
            for i, e in enumerate(body.exposures)
        ]
        payload = compute_concentration_hhi(items, currency=body.currency)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.post("/risk/expected-loss")
async def post_expected_loss(
    workspace_id: UUID,
    body: ExpectedLossRequest,
    _ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
) -> JSONResponse:
    try:
        scenarios = [
            LossScenario(
                scenario=s.scenario,
                probability=_req_dec(s.probability, f"scenarios[{i}].probability"),
                loss_amount=_req_dec(s.loss_amount, f"scenarios[{i}].loss_amount"),
            )
            for i, s in enumerate(body.scenarios)
        ]
        payload = compute_expected_loss(scenarios, currency=body.currency)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.post("/growth/value")
async def post_growth_value(
    workspace_id: UUID,
    body: GrowthValueRequest,
    _ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
) -> JSONResponse:
    try:
        payload = compute_growth_and_value(
            prior_revenue=parse_optional_decimal(body.prior_revenue, field_name="prior_revenue"),
            current_revenue=parse_optional_decimal(body.current_revenue, field_name="current_revenue"),
            ebitda=parse_optional_decimal(body.ebitda, field_name="ebitda"),
            nopat=parse_optional_decimal(body.nopat, field_name="nopat"),
            invested_capital=parse_optional_decimal(body.invested_capital, field_name="invested_capital"),
            wacc_pct=parse_optional_decimal(body.wacc_pct, field_name="wacc_pct"),
            ev_ebitda_multiple=parse_optional_decimal(body.ev_ebitda_multiple, field_name="ev_ebitda_multiple"),
            net_debt=parse_optional_decimal(body.net_debt, field_name="net_debt"),
            currency=body.currency,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)
