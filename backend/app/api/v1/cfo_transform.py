"""CFO-14 (Finance Process Transformation) & CFO-15 (Business Partnering) API router."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.auth.request_context import AuthenticatedContext, get_active_session_context
from app.cfo.planning_performance import parse_optional_decimal
from app.cfo.transform_partnering import (
    PartneringMetricInput,
    compute_partnering_scorecard,
    compute_transformation_roi,
)
from app.entitlements.service import REPORT_VIEW_ALLOWED_ROLES, require_entitled_agent

router = APIRouter(
    prefix="/v1/workspaces/{workspace_id}/cfo",
    tags=["cfo-transform-partnering"],
)

_NO_STORE_HEADERS = {
    "Cache-Control": "private, no-store",
    "Pragma": "no-cache",
    "X-Content-Type-Options": "nosniff",
}


class TransformationRoiRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currency: str = Field(default="INR", min_length=3, max_length=8)
    baseline_close_days: str | None = None
    target_close_days: str | None = None
    manual_hours_per_month: str | None = None
    automation_hours_saved_per_month: str | None = None
    hourly_rate: str | None = None
    implementation_cost: str | None = None
    recurring_monthly_cost: str | None = None


class PartneringMetricPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    department: str = Field(min_length=1, max_length=80)
    metric_name: str = Field(min_length=1, max_length=120)
    direction: Literal["higher_is_better", "lower_is_better"]
    target_value: str
    actual_value: str


class PartneringScorecardRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metrics: list[PartneringMetricPayload] = Field(min_length=1, max_length=100)


def _req_dec(raw: str, field: str) -> Decimal:
    val = parse_optional_decimal(raw, field_name=field)
    if val is None:
        raise ValueError(f"{field} is required.")
    return val


@router.post("/transformation/roi")
async def post_transformation_roi(
    workspace_id: UUID,
    body: TransformationRoiRequest,
    _ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
) -> JSONResponse:
    try:
        payload = compute_transformation_roi(
            baseline_close_days=parse_optional_decimal(body.baseline_close_days, field_name="baseline_close_days"),
            target_close_days=parse_optional_decimal(body.target_close_days, field_name="target_close_days"),
            manual_hours_per_month=parse_optional_decimal(body.manual_hours_per_month, field_name="manual_hours_per_month"),
            automation_hours_saved_per_month=parse_optional_decimal(
                body.automation_hours_saved_per_month,
                field_name="automation_hours_saved_per_month",
            ),
            hourly_rate=parse_optional_decimal(body.hourly_rate, field_name="hourly_rate"),
            implementation_cost=parse_optional_decimal(body.implementation_cost, field_name="implementation_cost"),
            recurring_monthly_cost=parse_optional_decimal(body.recurring_monthly_cost, field_name="recurring_monthly_cost"),
            currency=body.currency,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.post("/partnering/scorecard")
async def post_partnering_scorecard(
    workspace_id: UUID,
    body: PartneringScorecardRequest,
    _ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
) -> JSONResponse:
    try:
        items = [
            PartneringMetricInput(
                department=m.department,
                metric_name=m.metric_name,
                direction=m.direction,
                target_value=_req_dec(m.target_value, f"metrics[{i}].target_value"),
                actual_value=_req_dec(m.actual_value, f"metrics[{i}].actual_value"),
            )
            for i, m in enumerate(body.metrics)
        ]
        payload = compute_partnering_scorecard(items)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)
