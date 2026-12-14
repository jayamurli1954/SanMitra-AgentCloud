"""Phase 3C.2 financial workbook ingestion API router."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

import anyio
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.auth.request_context import (
    AuthenticatedContext,
    get_active_session_context,
    get_authenticated_db_session,
)
from app.entitlements.service import (
    EXECUTION_ALLOWED_ROLES,
    REPORT_VIEW_ALLOWED_ROLES,
    require_entitled_agent,
)
from app.ingestion import service
from app.ingestion.schemas import (
    FinancialItemsListResponse,
    FinancialUploadListResponse,
    FinancialUploadSummary,
)
from app.ingestion.template import build_values_only_template
from app.ingestion.workbook_security import MAX_UPLOAD_BYTES, sanitize_filename

_XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

router = APIRouter(
    prefix="/v1/workspaces/{workspace_id}/financial-ingestion",
    tags=["financial-ingestion"],
)


async def _read_streamed_body(request: Request) -> bytes:
    """Stream upload body while enforcing MAX_UPLOAD_BYTES before buffering."""
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > MAX_UPLOAD_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail="Uploaded workbook exceeds the 5 MiB limit.",
                )
        except ValueError:
            pass

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        if not chunk:
            continue
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Uploaded workbook exceeds the 5 MiB limit.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


@router.get("/template")
async def download_template(
    workspace_id: UUID,
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
) -> Response:
    content = await anyio.to_thread.run_sync(build_values_only_template)
    return Response(
        content=content,
        media_type=_XLSX_MEDIA_TYPE,
        headers={
            "Content-Disposition": 'attachment; filename="sanmitra_cfo_snapshot_template.xlsx"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/uploads", response_model=FinancialUploadSummary)
async def upload_workbook(
    workspace_id: UUID,
    request: Request,
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=EXECUTION_ALLOWED_ROLES)),
    db: Session = Depends(get_authenticated_db_session),
) -> JSONResponse:
    raw_bytes = await _read_streamed_body(request)
    filename = sanitize_filename(request.headers.get("x-filename"))

    def _run() -> tuple[FinancialUploadSummary, int]:
        return service.submit_financial_workbook(
            db,
            user_id=ctx.session.user_id,
            session_id=ctx.session.session_id,
            workspace_id=workspace_id,
            content=raw_bytes,
            filename=filename,
        )

    summary, http_status = await anyio.to_thread.run_sync(_run)
    return JSONResponse(status_code=http_status, content=summary.model_dump(mode="json"))


@router.get("/uploads", response_model=FinancialUploadListResponse)
async def list_uploads(
    workspace_id: UUID,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
    db: Session = Depends(get_authenticated_db_session),
) -> FinancialUploadListResponse:
    return await anyio.to_thread.run_sync(
        lambda: service.list_financial_uploads(
            db, user_id=ctx.session.user_id, workspace_id=workspace_id, limit=limit, offset=offset
        )
    )


@router.get("/uploads/{upload_id}", response_model=FinancialUploadSummary)
async def get_upload(
    workspace_id: UUID,
    upload_id: UUID,
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
    db: Session = Depends(get_authenticated_db_session),
) -> FinancialUploadSummary:
    return await anyio.to_thread.run_sync(
        lambda: service.get_financial_upload(
            db, user_id=ctx.session.user_id, workspace_id=workspace_id, upload_id=upload_id
        )
    )


@router.get("/uploads/{upload_id}/items", response_model=FinancialItemsListResponse)
async def list_upload_items(
    workspace_id: UUID,
    upload_id: UUID,
    side: Literal["receivables", "payables"] | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    ctx: AuthenticatedContext = Depends(get_active_session_context),
    _entitled=Depends(require_entitled_agent("cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES)),
    db: Session = Depends(get_authenticated_db_session),
) -> FinancialItemsListResponse:
    return await anyio.to_thread.run_sync(
        lambda: service.list_financial_upload_items(
            db,
            user_id=ctx.session.user_id,
            workspace_id=workspace_id,
            upload_id=upload_id,
            side=side,
            limit=limit,
            offset=offset,
        )
    )
