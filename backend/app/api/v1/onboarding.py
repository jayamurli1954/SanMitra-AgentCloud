"""Phase 3B.5 Customer Onboarding API router (/api/v1/onboarding/*)."""

import anyio
from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.auth.request_context import (
    AuthenticatedContext,
    get_active_session_context,
    get_authenticated_db_session,
)
from app.onboarding import service
from app.onboarding.schemas import (
    OnboardingStatusResponse,
    OnboardingWorkspaceCreateResponse,
)
from app.workspaces.schemas import WorkspaceCreateRequest

router = APIRouter(prefix="/v1/onboarding", tags=["onboarding"])


@router.get("/status", response_model=OnboardingStatusResponse)
async def get_onboarding_status(
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    db: Session = Depends(get_authenticated_db_session),
) -> OnboardingStatusResponse:
    """Derive current customer onboarding stage from authoritative database records."""
    return await anyio.to_thread.run_sync(
        lambda: service.get_onboarding_status(db, actor_user_id=ctx.session.user_id)
    )


@router.post("/workspace", response_model=OnboardingWorkspaceCreateResponse)
async def create_or_resume_onboarding_workspace(
    payload: WorkspaceCreateRequest,
    response: Response,
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    db: Session = Depends(get_authenticated_db_session),
) -> OnboardingWorkspaceCreateResponse:
    """
    Idempotent onboarding workspace creation (201 on create, 200 on retry by same member).
    Never auto-grants commercial or trial entitlements.
    """
    result = await anyio.to_thread.run_sync(
        lambda: service.create_or_resume_onboarding_workspace(
            db, actor_user_id=ctx.session.user_id, payload=payload
        )
    )
    response.status_code = status.HTTP_201_CREATED if result.created else status.HTTP_200_OK
    return result
