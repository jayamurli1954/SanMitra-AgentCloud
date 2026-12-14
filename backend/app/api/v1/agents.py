"""Phase 3B.4 read-only Agent Catalogue and Workspace Entitlement discovery endpoints."""

import uuid

import anyio
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.request_context import (
    AuthenticatedContext,
    get_active_session_context,
    get_authenticated_db_session,
)
from app.entitlements import service
from app.entitlements.schemas import (
    AgentCatalogueListResponse,
    WorkspaceAgentListResponse,
)

router = APIRouter(prefix="/v1", tags=["agents"])


@router.get("/agents", response_model=AgentCatalogueListResponse)
async def list_agents(
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    db: Session = Depends(get_authenticated_db_session),
) -> AgentCatalogueListResponse:
    """List registered AgentCloud products (catalogue metadata only; zero self-provisioning)."""
    _ = ctx
    return await anyio.to_thread.run_sync(lambda: service.list_catalogue_agents(db))


@router.get("/workspaces/{workspace_id}/agents", response_model=WorkspaceAgentListResponse)
async def list_workspace_agents(
    workspace_id: uuid.UUID,
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    db: Session = Depends(get_authenticated_db_session),
) -> WorkspaceAgentListResponse:
    """List agents with workspace-specific entitlement and role-derived capability flags."""
    return await anyio.to_thread.run_sync(
        lambda: service.list_workspace_agents(
            db, actor_user_id=ctx.session.user_id, workspace_id=workspace_id
        )
    )
