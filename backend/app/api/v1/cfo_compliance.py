"""CFO-12 Statutory Compliance Oversight API router."""

from __future__ import annotations

from datetime import date
from uuid import UUID

import anyio
from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.auth.request_context import (
    AuthenticatedContext,
    get_active_session_context,
    get_authenticated_db_session,
)
from app.cfo import compliance as compliance_service
from app.entitlements.service import (
    EXECUTION_ALLOWED_ROLES,
    REPORT_VIEW_ALLOWED_ROLES,
    require_entitled_agent,
)

router = APIRouter(
    prefix="/v1/workspaces/{workspace_id}/cfo/compliance",
    tags=["cfo-compliance"],
)

_NO_STORE_HEADERS = {
    "Cache-Control": "private, no-store",
    "Pragma": "no-cache",
    "X-Content-Type-Options": "nosniff",
}


class CreateObligationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str = Field(pattern="^(gst|tds_tcs|income_tax|payroll_labour|corporate_mca|msme|fema|customs|other)$")
    title: str = Field(min_length=1, max_length=200)
    period_label: str = Field(min_length=1, max_length=60)
    authority_or_form: str | None = Field(default=None, max_length=120)
    applicability_status: str = Field(default="pending_qualification", pattern="^(applicable|not_applicable|pending_qualification)$")
    due_date: date | None = None
    estimated_exposure_amount: str | None = None
    qualified_reviewer_note: str | None = Field(default=None, max_length=1000)
    evidence_reference: str | None = Field(default=None, max_length=500)


class UpdateObligationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str | None = Field(
        default=None,
        pattern="^(open|in_preparation|pending_ca_review|filed_verified|waived_documented|not_applicable)$",
    )
    due_date: date | None = None
    estimated_exposure_amount: str | None = None
    qualified_reviewer_note: str | None = Field(default=None, max_length=1000)
    evidence_reference: str | None = Field(default=None, max_length=500)


@router.get("/obligations")
async def get_obligations(
    workspace_id: UUID,
    category: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
    db: Session = Depends(get_authenticated_db_session),
) -> JSONResponse:
    payload = await anyio.to_thread.run_sync(
        lambda: compliance_service.list_obligations(
            db,
            user_id=ctx.session.user_id,
            workspace_id=workspace_id,
            category_filter=category,
            status_filter=status_filter,
        )
    )
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.post("/obligations")
async def post_create_obligation(
    workspace_id: UUID,
    body: CreateObligationRequest,
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=EXECUTION_ALLOWED_ROLES)),
    db: Session = Depends(get_authenticated_db_session),
) -> JSONResponse:
    payload = await anyio.to_thread.run_sync(
        lambda: compliance_service.create_obligation(
            db,
            user_id=ctx.session.user_id,
            workspace_id=workspace_id,
            category=body.category,
            title=body.title,
            period_label=body.period_label,
            authority_or_form=body.authority_or_form,
            applicability_status=body.applicability_status,
            due_date=body.due_date,
            estimated_exposure_amount=body.estimated_exposure_amount,
            qualified_reviewer_note=body.qualified_reviewer_note,
            evidence_reference=body.evidence_reference,
        )
    )
    return JSONResponse(content=payload, status_code=201, headers=_NO_STORE_HEADERS)


@router.patch("/obligations/{obligation_id}")
async def patch_update_obligation(
    workspace_id: UUID,
    obligation_id: UUID,
    body: UpdateObligationRequest,
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=EXECUTION_ALLOWED_ROLES)),
    db: Session = Depends(get_authenticated_db_session),
) -> JSONResponse:
    payload = await anyio.to_thread.run_sync(
        lambda: compliance_service.update_obligation(
            db,
            user_id=ctx.session.user_id,
            workspace_id=workspace_id,
            obligation_id=obligation_id,
            new_status=body.status,
            due_date=body.due_date,
            estimated_exposure_amount=body.estimated_exposure_amount,
            qualified_reviewer_note=body.qualified_reviewer_note,
            evidence_reference=body.evidence_reference,
        )
    )
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)
