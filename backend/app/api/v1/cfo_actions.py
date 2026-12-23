"""CFO-17 early-warning signals & CFO-18 action management API router."""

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
from app.cfo import actions as actions_service
from app.entitlements.service import (
    EXECUTION_ALLOWED_ROLES,
    REPORT_VIEW_ALLOWED_ROLES,
    require_entitled_agent,
)

router = APIRouter(
    prefix="/v1/workspaces/{workspace_id}/cfo",
    tags=["cfo-warnings-actions"],
)

_NO_STORE_HEADERS = {
    "Cache-Control": "private, no-store",
    "Pragma": "no-cache",
    "X-Content-Type-Options": "nosniff",
}


class CreateActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_upload_id: UUID
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=2000)
    priority: str = Field(pattern="^(low|medium|high|critical)$")
    due_date: date | None = None
    warning_signal_id: UUID | None = None
    expected_impact_amount: str | None = None
    owner_user_id: UUID | None = None


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recommendation_state: str = Field(pattern="^(awaiting_decision|approved|deferred|rejected)$")
    reason: str = Field(min_length=1, max_length=500)


class TransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_state: str = Field(
        pattern="^(awaiting_acceptance|active|blocked|completion_claimed|returned|independently_verified|closed|cancelled|reopened)$"
    )
    reason: str = Field(min_length=1, max_length=500)
    owner_user_id: UUID | None = None
    work_completed_date: date | None = None
    evidence_reference: str | None = Field(default=None, max_length=500)
    current_due_date: date | None = None


class OutcomeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome_state: str = Field(
        pattern="^(immature|unverified|verified_favourable|verified_adverse|unchanged|disputed)$"
    )
    verified_outcome_amount: str | None = None
    outcome_note: str | None = Field(default=None, max_length=1000)
    evidence_reference: str | None = Field(default=None, max_length=500)
    reason: str = Field(default="Outcome updated.", min_length=1, max_length=500)


@router.post("/uploads/{upload_id}/sync-warnings-actions")
async def sync_upload_warnings_actions(
    workspace_id: UUID,
    upload_id: UUID,
    evaluation_date: date | None = Query(default=None),
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=EXECUTION_ALLOWED_ROLES)),
    db: Session = Depends(get_authenticated_db_session),
) -> JSONResponse:
    payload = await anyio.to_thread.run_sync(
        lambda: actions_service.sync_warnings_and_actions(
            db,
            user_id=ctx.session.user_id,
            workspace_id=workspace_id,
            upload_id=upload_id,
            session_ref=(ctx.session.provider, ctx.session.subject, ctx.session.provider_session_id),
            evaluation_date=evaluation_date,
        )
    )
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.get("/warnings")
async def get_warnings(
    workspace_id: UUID,
    status_filter: str | None = Query(default=None, alias="status"),
    severity_filter: str | None = Query(default=None, alias="severity"),
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
    db: Session = Depends(get_authenticated_db_session),
) -> JSONResponse:
    payload = await anyio.to_thread.run_sync(
        lambda: actions_service.list_warnings(
            db,
            user_id=ctx.session.user_id,
            workspace_id=workspace_id,
            status_filter=status_filter,
            severity_filter=severity_filter,
        )
    )
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.post("/warnings/{warning_id}/acknowledge")
async def post_acknowledge_warning(
    workspace_id: UUID,
    warning_id: UUID,
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=EXECUTION_ALLOWED_ROLES)),
    db: Session = Depends(get_authenticated_db_session),
) -> JSONResponse:
    payload = await anyio.to_thread.run_sync(
        lambda: actions_service.acknowledge_warning(
            db,
            user_id=ctx.session.user_id,
            workspace_id=workspace_id,
            warning_id=warning_id,
        )
    )
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.get("/actions")
async def get_actions(
    workspace_id: UUID,
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
    db: Session = Depends(get_authenticated_db_session),
) -> JSONResponse:
    payload = await anyio.to_thread.run_sync(
        lambda: actions_service.list_actions(
            db,
            user_id=ctx.session.user_id,
            workspace_id=workspace_id,
        )
    )
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.post("/actions")
async def post_create_action(
    workspace_id: UUID,
    body: CreateActionRequest,
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=EXECUTION_ALLOWED_ROLES)),
    db: Session = Depends(get_authenticated_db_session),
) -> JSONResponse:
    payload = await anyio.to_thread.run_sync(
        lambda: actions_service.create_custom_action(
            db,
            user_id=ctx.session.user_id,
            workspace_id=workspace_id,
            source_upload_id=body.source_upload_id,
            title=body.title,
            description=body.description,
            priority=body.priority,
            due_date=body.due_date,
            warning_signal_id=body.warning_signal_id,
            expected_impact_amount=body.expected_impact_amount,
            owner_user_id=body.owner_user_id,
        )
    )
    return JSONResponse(content=payload, status_code=201, headers=_NO_STORE_HEADERS)


@router.patch("/actions/{action_id}/decision")
async def patch_action_decision(
    workspace_id: UUID,
    action_id: UUID,
    body: DecisionRequest,
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=EXECUTION_ALLOWED_ROLES)),
    db: Session = Depends(get_authenticated_db_session),
) -> JSONResponse:
    payload = await anyio.to_thread.run_sync(
        lambda: actions_service.decide_recommendation(
            db,
            user_id=ctx.session.user_id,
            workspace_id=workspace_id,
            action_id=action_id,
            recommendation_state=body.recommendation_state,
            reason=body.reason,
        )
    )
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.patch("/actions/{action_id}/transition")
async def patch_action_transition(
    workspace_id: UUID,
    action_id: UUID,
    body: TransitionRequest,
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=EXECUTION_ALLOWED_ROLES)),
    db: Session = Depends(get_authenticated_db_session),
) -> JSONResponse:
    payload = await anyio.to_thread.run_sync(
        lambda: actions_service.transition_action_task(
            db,
            user_id=ctx.session.user_id,
            workspace_id=workspace_id,
            action_id=action_id,
            new_task_state=body.task_state,
            reason=body.reason,
            owner_user_id=body.owner_user_id,
            work_completed_date=body.work_completed_date,
            evidence_reference=body.evidence_reference,
            current_due_date=body.current_due_date,
        )
    )
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.patch("/actions/{action_id}/outcome")
async def patch_action_outcome(
    workspace_id: UUID,
    action_id: UUID,
    body: OutcomeRequest,
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=EXECUTION_ALLOWED_ROLES)),
    db: Session = Depends(get_authenticated_db_session),
) -> JSONResponse:
    payload = await anyio.to_thread.run_sync(
        lambda: actions_service.record_action_outcome(
            db,
            user_id=ctx.session.user_id,
            workspace_id=workspace_id,
            action_id=action_id,
            outcome_state=body.outcome_state,
            verified_outcome_amount=body.verified_outcome_amount,
            outcome_note=body.outcome_note,
            evidence_reference=body.evidence_reference,
            reason=body.reason,
        )
    )
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.get("/actions/{action_id}/history")
async def get_action_history(
    workspace_id: UUID,
    action_id: UUID,
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
    db: Session = Depends(get_authenticated_db_session),
) -> JSONResponse:
    payload = await anyio.to_thread.run_sync(
        lambda: actions_service.get_action_history(
            db,
            user_id=ctx.session.user_id,
            workspace_id=workspace_id,
            action_id=action_id,
        )
    )
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)
