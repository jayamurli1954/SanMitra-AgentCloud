"""Phase 3D read-only CFO Intelligence & Business Brief API router (ID-01..ID-08)."""

from __future__ import annotations

from datetime import date
from uuid import UUID

import anyio
from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.auth.request_context import (
    AuthenticatedContext,
    get_active_session_context,
    get_authenticated_db_session,
)
from app.cfo import service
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
