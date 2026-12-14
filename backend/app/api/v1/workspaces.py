"""Phase 3B.3B Workspace Management and RBAC API router (/api/v1/workspaces/*)."""

import uuid

import anyio
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.auth.provider import AuthConfigurationError
from app.auth.request_context import (
    AuthenticatedContext,
    get_active_session_context,
    get_app_engine,
    get_authenticated_db_session,
)
from app.workspaces import service
from app.workspaces.schemas import (
    MemberAddRequest,
    MemberListResponse,
    MemberResponse,
    MemberRevokeResponse,
    MemberRoleUpdateRequest,
    OwnershipTransferRequest,
    OwnershipTransferResponse,
    WorkspaceArchiveRequest,
    WorkspaceArchiveResponse,
    WorkspaceCreateRequest,
    WorkspaceListResponse,
    WorkspaceResponse,
    WorkspaceUpdateRequest,
)


def require_workspace_db_compatible(
    app_engine: Engine = Depends(get_app_engine),
) -> Engine:
    try:
        service.verify_workspace_database_compatibility(app_engine)
    except AuthConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Workspace service unavailable.",
        ) from exc
    return app_engine


router = APIRouter(
    prefix="/v1/workspaces",
    tags=["workspaces"],
    dependencies=[Depends(require_workspace_db_compatible)],
)


@router.post("", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    payload: WorkspaceCreateRequest,
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    db: Session = Depends(get_authenticated_db_session),
) -> WorkspaceResponse:
    return await anyio.to_thread.run_sync(
        lambda: service.create_workspace(db, actor_user_id=ctx.session.user_id, payload=payload)
    )


@router.get("", response_model=WorkspaceListResponse)
async def list_workspaces(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    db: Session = Depends(get_authenticated_db_session),
) -> WorkspaceListResponse:
    return await anyio.to_thread.run_sync(
        lambda: service.list_workspaces(
            db, actor_user_id=ctx.session.user_id, limit=limit, offset=offset
        )
    )


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
async def get_workspace(
    workspace_id: uuid.UUID,
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    db: Session = Depends(get_authenticated_db_session),
) -> WorkspaceResponse:
    return await anyio.to_thread.run_sync(
        lambda: service.get_workspace(
            db, actor_user_id=ctx.session.user_id, workspace_id=workspace_id
        )
    )


@router.patch("/{workspace_id}", response_model=WorkspaceResponse)
async def update_workspace(
    workspace_id: uuid.UUID,
    payload: WorkspaceUpdateRequest,
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    db: Session = Depends(get_authenticated_db_session),
) -> WorkspaceResponse:
    return await anyio.to_thread.run_sync(
        lambda: service.update_workspace(
            db,
            actor_user_id=ctx.session.user_id,
            workspace_id=workspace_id,
            payload=payload,
        )
    )


@router.post("/{workspace_id}/archive", response_model=WorkspaceArchiveResponse)
async def archive_workspace(
    workspace_id: uuid.UUID,
    payload: WorkspaceArchiveRequest,
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    db: Session = Depends(get_authenticated_db_session),
) -> WorkspaceArchiveResponse:
    _ = (ctx, payload)
    return await anyio.to_thread.run_sync(
        lambda: service.archive_workspace(db, workspace_id=workspace_id)
    )


@router.get("/{workspace_id}/members", response_model=MemberListResponse)
async def list_workspace_members(
    workspace_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    include_revoked: bool = Query(default=False),
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    db: Session = Depends(get_authenticated_db_session),
) -> MemberListResponse:
    return await anyio.to_thread.run_sync(
        lambda: service.list_members(
            db,
            actor_user_id=ctx.session.user_id,
            workspace_id=workspace_id,
            limit=limit,
            offset=offset,
            include_revoked=include_revoked,
        )
    )


@router.post(
    "/{workspace_id}/members",
    response_model=MemberResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_workspace_member(
    workspace_id: uuid.UUID,
    payload: MemberAddRequest,
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    db: Session = Depends(get_authenticated_db_session),
) -> MemberResponse:
    _ = ctx
    return await anyio.to_thread.run_sync(
        lambda: service.add_member(db, workspace_id=workspace_id, payload=payload)
    )


@router.patch("/{workspace_id}/members/{member_id}", response_model=MemberResponse)
async def update_workspace_member_role(
    workspace_id: uuid.UUID,
    member_id: uuid.UUID,
    payload: MemberRoleUpdateRequest,
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    db: Session = Depends(get_authenticated_db_session),
) -> MemberResponse:
    _ = ctx
    return await anyio.to_thread.run_sync(
        lambda: service.update_member_role(
            db, workspace_id=workspace_id, member_id=member_id, payload=payload
        )
    )


@router.delete("/{workspace_id}/members/{member_id}", response_model=MemberRevokeResponse)
async def revoke_workspace_member(
    workspace_id: uuid.UUID,
    member_id: uuid.UUID,
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    db: Session = Depends(get_authenticated_db_session),
) -> MemberRevokeResponse:
    _ = ctx
    return await anyio.to_thread.run_sync(
        lambda: service.revoke_member(db, workspace_id=workspace_id, member_id=member_id)
    )


@router.post("/{workspace_id}/transfer-ownership", response_model=OwnershipTransferResponse)
async def transfer_workspace_ownership(
    workspace_id: uuid.UUID,
    payload: OwnershipTransferRequest,
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    db: Session = Depends(get_authenticated_db_session),
) -> OwnershipTransferResponse:
    _ = ctx
    return await anyio.to_thread.run_sync(
        lambda: service.transfer_ownership(
            db, workspace_id=workspace_id, target_member_id=payload.target_member_id
        )
    )
