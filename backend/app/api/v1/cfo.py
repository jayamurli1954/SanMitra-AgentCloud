"""Phase 3D read-only CFO Intelligence & Business Brief API router (ID-01..ID-08)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
from uuid import UUID

import anyio
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.auth.request_context import (
    AuthenticatedContext,
    get_active_session_context,
    get_authenticated_db_session,
)
from app.cfo import board_pack, service
from app.entitlements.service import REPORT_VIEW_ALLOWED_ROLES, require_entitled_agent

router = APIRouter(
    prefix="/v1/workspaces/{workspace_id}/cfo",
    tags=["cfo"],
)

_NO_STORE_HEADERS = {
    "Cache-Control": "private, no-store",
    "Pragma": "no-cache",
    "X-Content-Type-Options": "nosniff",
}


@router.get("/uploads/{upload_id}/intelligence")
async def get_upload_intelligence(
    workspace_id: UUID,
    upload_id: UUID,
    evaluation_date: date | None = Query(default=None),
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
    db: Session = Depends(get_authenticated_db_session),
) -> JSONResponse:
    payload = await anyio.to_thread.run_sync(
        lambda: service.get_cfo_intelligence(
            db,
            user_id=ctx.session.user_id,
            workspace_id=workspace_id,
            upload_id=upload_id,
            session_ref=(ctx.session.provider, ctx.session.subject, ctx.session.provider_session_id),
            evaluation_date=evaluation_date,
        )
    )
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.get("/uploads/{upload_id}/business-brief")
async def get_upload_business_brief(
    workspace_id: UUID,
    upload_id: UUID,
    evaluation_date: date | None = Query(default=None),
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
    db: Session = Depends(get_authenticated_db_session),
) -> JSONResponse:
    payload = await anyio.to_thread.run_sync(
        lambda: service.get_cfo_business_brief(
            db,
            user_id=ctx.session.user_id,
            workspace_id=workspace_id,
            upload_id=upload_id,
            session_ref=(ctx.session.provider, ctx.session.subject, ctx.session.provider_session_id),
            evaluation_date=evaluation_date,
        )
    )
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


def _opt_decimal(raw: str | None, field: str) -> Decimal | None:
    if raw is None or not raw.strip():
        return None
    try:
        val = Decimal(raw.strip())
    except (InvalidOperation, ValueError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"{field} must be a finite decimal value.",
        ) from None
    if not val.is_finite():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"{field} must be a finite decimal value.",
        )
    return val


@router.get("/uploads/{upload_id}/treasury-working-capital")
async def get_upload_treasury_working_capital(
    workspace_id: UUID,
    upload_id: UUID,
    evaluation_date: date | None = Query(default=None),
    minimum_cash_buffer: str | None = Query(default=None),
    period_days: int = Query(default=365, ge=1, le=366),
    annual_credit_sales: str | None = Query(default=None),
    annual_credit_purchases: str | None = Query(default=None),
    annual_cogs: str | None = Query(default=None),
    inventory_value: str | None = Query(default=None),
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
    db: Session = Depends(get_authenticated_db_session),
) -> JSONResponse:
    buf = _opt_decimal(minimum_cash_buffer, "minimum_cash_buffer") or Decimal("0.00")
    sales = _opt_decimal(annual_credit_sales, "annual_credit_sales")
    purchases = _opt_decimal(annual_credit_purchases, "annual_credit_purchases")
    cogs = _opt_decimal(annual_cogs, "annual_cogs")
    inv = _opt_decimal(inventory_value, "inventory_value")

    payload = await anyio.to_thread.run_sync(
        lambda: service.get_treasury_working_capital(
            db,
            user_id=ctx.session.user_id,
            workspace_id=workspace_id,
            upload_id=upload_id,
            session_ref=(ctx.session.provider, ctx.session.subject, ctx.session.provider_session_id),
            evaluation_date=evaluation_date,
            minimum_cash_buffer=buf,
            period_days=period_days,
            annual_credit_sales=sales,
            annual_credit_purchases=purchases,
            annual_cogs=cogs,
            inventory_value=inv,
        )
    )
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.get("/uploads/{upload_id}/board-pack")
async def get_upload_board_pack(
    workspace_id: UUID,
    upload_id: UUID,
    evaluation_date: date | None = Query(default=None),
    minimum_cash_buffer: str | None = Query(default=None),
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
    db: Session = Depends(get_authenticated_db_session),
) -> JSONResponse:
    buf = _opt_decimal(minimum_cash_buffer, "minimum_cash_buffer") or Decimal("0.00")
    payload = await anyio.to_thread.run_sync(
        lambda: board_pack.build_board_pack(
            db,
            user_id=ctx.session.user_id,
            workspace_id=workspace_id,
            upload_id=upload_id,
            session_ref=(ctx.session.provider, ctx.session.subject, ctx.session.provider_session_id),
            evaluation_date=evaluation_date,
            minimum_cash_buffer=buf,
        )
    )
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)
