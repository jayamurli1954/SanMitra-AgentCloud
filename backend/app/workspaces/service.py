"""Phase 3B.3B Workspace Management & RBAC service layer (real PG16 SECURITY DEFINER calls)."""

from datetime import datetime
import uuid

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.auth.provider import AuthConfigurationError
from app.auth.sessions import _verify_session_runtime_role_on_session
from app.db.context import set_transaction_tenant_context
from app.workspaces.schemas import (
    MemberAddRequest,
    MemberListResponse,
    MemberResponse,
    MemberRevokeResponse,
    MemberRoleUpdateRequest,
    OwnershipTransferResponse,
    WorkspaceArchiveResponse,
    WorkspaceCreateRequest,
    WorkspaceListResponse,
    WorkspaceResponse,
    WorkspaceUpdateRequest,
)


def verify_workspace_database_compatibility(app_engine: Engine) -> None:
    """Fail-closed compatibility gate verifying migration 20261214_0007 security contracts."""
    required_funcs = (
        "public.create_workspace_with_owner(text,text,character,character,text,text,smallint)",
        "public.is_active_workspace_admin_or_owner(uuid)",
        "public.update_workspace_details(uuid,text,text,text,smallint)",
        "public.archive_workspace(uuid)",
        "public.add_workspace_member(uuid,text,text)",
        "public.update_workspace_member_role(uuid,uuid,text)",
        "public.revoke_workspace_member(uuid,uuid)",
        "public.transfer_workspace_ownership(uuid,uuid)",
        "public.list_workspace_members(uuid,boolean,integer,integer)",
        "public.get_workspace_member(uuid,uuid)",
        "public.count_workspace_members(uuid,boolean)",
    )
    with Session(app_engine) as session:
        try:
            _verify_session_runtime_role_on_session(session)
            missing_exec: list[str] = []
            for sig in required_funcs:
                has_exec = session.execute(
                    text(
                        "SELECT pg_catalog.has_function_privilege(current_user, :sig, 'EXECUTE')"
                    ).bindparams(sig=sig)
                ).scalar_one()
                if not has_exec:
                    missing_exec.append(sig)
            has_direct_ws_update = session.execute(
                text(
                    "SELECT pg_catalog.has_column_privilege(current_user, 'public.workspaces', 'name', 'UPDATE')"
                )
            ).scalar_one()
            session.rollback()
        except (DBAPIError, AuthConfigurationError) as exc:
            session.rollback()
            raise AuthConfigurationError("Workspace database compatibility check failed.") from exc

    if missing_exec:
        raise AuthConfigurationError(f"Missing required workspace security functions: {missing_exec}")
    if has_direct_ws_update:
        raise AuthConfigurationError(
            "Direct UPDATE privilege on public.workspaces must not be granted to agentcloud_app."
        )


def _extract_pg_error(exc: DBAPIError) -> tuple[str | None, str]:
    orig = getattr(exc, "orig", None)
    sqlstate = getattr(orig, "sqlstate", None)
    msg = str(orig) if orig is not None else ""
    return sqlstate, msg


def _map_workspace_db_error(exc: DBAPIError) -> HTTPException:
    sqlstate, msg = _extract_pg_error(exc)

    if sqlstate == "53300":
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Audit storage unavailable; operation rolled back.",
        )

    if "SLUG_ALREADY_EXISTS" in msg or (sqlstate == "23505" and "uq_workspaces_slug" in msg):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A workspace with that slug already exists.",
        )
    if "MEMBER_ALREADY_EXISTS" in msg:
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already an active member of this workspace.",
        )
    if "MEMBER_SUSPENDED" in msg:
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Membership is suspended and cannot be reactivated via add.",
        )
    if "SELF_TRANSFER_NOT_ALLOWED" in msg:
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Cannot transfer ownership to yourself.",
        )
    if "TARGET_MEMBER_NOT_ELIGIBLE" in msg or "TARGET_USER_NOT_ELIGIBLE" in msg:
        if sqlstate == "P0002":
            return HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No eligible verified user found for the supplied email.",
            )
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Target member is not eligible for ownership transfer.",
        )
    if "INVALID_OWNERSHIP_STATE" in msg:
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Workspace ownership state is inconsistent; operation refused.",
        )
    if "USE_TRANSFER_OWNERSHIP" in msg:
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Owner memberships must be changed via transfer-ownership.",
        )
    if "SELF_ROLE_CHANGE_NOT_ALLOWED" in msg:
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self role change is not permitted.",
        )
    if "OWNER_ROLE_REQUIRED" in msg:
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Owner role is required for this action.",
        )
    if "INSUFFICIENT_ROLE" in msg:
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient workspace role for this action.",
        )
    if "ACCOUNT_NOT_ELIGIBLE" in msg:
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Authenticated account is not eligible for this action.",
        )
    if "AUTH_CONTEXT_REQUIRED" in msg:
        return HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated context is required.",
        )
    if sqlstate == "P0002":
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace or resource not found.",
        )
    if sqlstate == "42501":
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden.",
        )
    if sqlstate == "22023":
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid request value.",
        )
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Workspace service temporarily unavailable.",
    )


def _fetch_workspace_response(
    session: Session, *, workspace_id: uuid.UUID, actor_user_id: uuid.UUID
) -> WorkspaceResponse:
    row = session.execute(
        text(
            """
            SELECT w.id, w.name, w.slug, w.country_code, w.base_currency,
                   w.timezone, w.locale, w.fy_start_month, w.status,
                   m.role AS my_role, w.created_at, w.updated_at
              FROM public.workspaces AS w
              JOIN public.workspace_memberships AS m
                ON m.workspace_id = w.id AND m.user_id = :uid AND m.status = 'active'
             WHERE w.id = :wid AND w.status = 'active'
            """
        ),
        {"wid": workspace_id, "uid": actor_user_id},
    ).mappings().one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found.",
        )
    return WorkspaceResponse(
        id=row["id"],
        name=row["name"],
        slug=row["slug"],
        country_code=row["country_code"].strip(),
        base_currency=row["base_currency"].strip(),
        timezone=row["timezone"],
        locale=row["locale"],
        fy_start_month=int(row["fy_start_month"]),
        status=row["status"],
        my_role=row["my_role"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _get_actor_membership_role(
    session: Session, *, workspace_id: uuid.UUID, actor_user_id: uuid.UUID
) -> str:
    set_transaction_tenant_context(session, user_id=actor_user_id, workspace_id=workspace_id)
    role = session.execute(
        text(
            """
            SELECT m.role
              FROM public.workspace_memberships AS m
              JOIN public.workspaces AS w ON w.id = m.workspace_id
             WHERE m.workspace_id = :wid
               AND m.user_id = :uid
               AND m.status = 'active'
               AND w.status = 'active'
            """
        ),
        {"wid": workspace_id, "uid": actor_user_id},
    ).scalar_one_or_none()
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found.",
        )
    return str(role)


def create_workspace(
    session: Session, *, actor_user_id: uuid.UUID, payload: WorkspaceCreateRequest
) -> WorkspaceResponse:
    try:
        ws_id = session.execute(
            text(
                """
                SELECT public.create_workspace_with_owner(
                    :name, :slug, :country_code, :base_currency, :timezone, :locale, :fy_start_month
                )
                """
            ),
            {
                "name": payload.name,
                "slug": payload.slug,
                "country_code": payload.country_code,
                "base_currency": payload.base_currency,
                "timezone": payload.timezone,
                "locale": payload.locale,
                "fy_start_month": payload.fy_start_month,
            },
        ).scalar_one()
    except DBAPIError as exc:
        raise _map_workspace_db_error(exc) from exc
    return _fetch_workspace_response(session, workspace_id=ws_id, actor_user_id=actor_user_id)


def list_workspaces(
    session: Session, *, actor_user_id: uuid.UUID, limit: int, offset: int
) -> WorkspaceListResponse:
    rows = session.execute(
        text(
            """
            SELECT w.id, w.name, w.slug, w.country_code, w.base_currency,
                   w.timezone, w.locale, w.fy_start_month, w.status,
                   m.role AS my_role, w.created_at, w.updated_at
              FROM public.workspace_memberships AS m
              JOIN public.workspaces AS w ON w.id = m.workspace_id
             WHERE m.user_id = :uid
               AND m.status = 'active'
               AND w.status = 'active'
             ORDER BY w.created_at ASC, w.id ASC
             LIMIT :lim OFFSET :off
            """
        ),
        {"uid": actor_user_id, "lim": limit + 1, "off": offset},
    ).mappings().all()
    has_more = len(rows) > limit
    page = rows[:limit]
    items = [
        WorkspaceResponse(
            id=r["id"],
            name=r["name"],
            slug=r["slug"],
            country_code=r["country_code"].strip(),
            base_currency=r["base_currency"].strip(),
            timezone=r["timezone"],
            locale=r["locale"],
            fy_start_month=int(r["fy_start_month"]),
            status=r["status"],
            my_role=r["my_role"],
            created_at=r["created_at"],
            updated_at=r["updated_at"],
        )
        for r in page
    ]
    return WorkspaceListResponse(items=items, next_offset=(offset + limit) if has_more else None)


def get_workspace(
    session: Session, *, actor_user_id: uuid.UUID, workspace_id: uuid.UUID
) -> WorkspaceResponse:
    set_transaction_tenant_context(session, user_id=actor_user_id, workspace_id=workspace_id)
    return _fetch_workspace_response(session, workspace_id=workspace_id, actor_user_id=actor_user_id)


def update_workspace(
    session: Session,
    *,
    actor_user_id: uuid.UUID,
    workspace_id: uuid.UUID,
    payload: WorkspaceUpdateRequest,
) -> WorkspaceResponse:
    try:
        session.execute(
            text(
                """
                SELECT public.update_workspace_details(
                    :wid, :name, :timezone, :locale, :fy_start_month
                )
                """
            ),
            {
                "wid": workspace_id,
                "name": payload.name,
                "timezone": payload.timezone,
                "locale": payload.locale,
                "fy_start_month": payload.fy_start_month,
            },
        )
    except DBAPIError as exc:
        raise _map_workspace_db_error(exc) from exc
    return _fetch_workspace_response(session, workspace_id=workspace_id, actor_user_id=actor_user_id)


def archive_workspace(
    session: Session, *, workspace_id: uuid.UUID
) -> WorkspaceArchiveResponse:
    try:
        archived_at: datetime = session.execute(
            text("SELECT public.archive_workspace(:wid)"),
            {"wid": workspace_id},
        ).scalar_one()
    except DBAPIError as exc:
        raise _map_workspace_db_error(exc) from exc
    return WorkspaceArchiveResponse(id=workspace_id, status="archived", archived_at=archived_at)


def list_members(
    session: Session,
    *,
    actor_user_id: uuid.UUID,
    workspace_id: uuid.UUID,
    limit: int,
    offset: int,
    include_revoked: bool,
) -> MemberListResponse:
    set_transaction_tenant_context(session, user_id=actor_user_id, workspace_id=workspace_id)
    try:
        rows = session.execute(
            text(
                """
                SELECT id, user_id, role, status, display_name, email, joined_at, updated_at, total_count
                  FROM public.list_workspace_members(:wid, :inc_rev, :lim, :off)
                """
            ),
            {"wid": workspace_id, "inc_rev": include_revoked, "lim": limit, "off": offset},
        ).mappings().all()
        if rows:
            total = int(rows[0]["total_count"])
        else:
            # WR-C02: Fetch authoritative authorized total when offset yields an empty page.
            total = int(
                session.execute(
                    text("SELECT public.count_workspace_members(:wid, :inc_rev)"),
                    {"wid": workspace_id, "inc_rev": include_revoked},
                ).scalar_one()
            )
    except DBAPIError as exc:
        raise _map_workspace_db_error(exc) from exc
    items = [
        MemberResponse(
            id=r["id"],
            user_id=r["user_id"],
            role=r["role"],
            status=r["status"],
            display_name=r["display_name"],
            email=r["email"],
            joined_at=r["joined_at"],
            updated_at=r["updated_at"],
        )
        for r in rows
    ]
    return MemberListResponse(items=items, total=total)


def _fetch_member_response(
    session: Session, *, workspace_id: uuid.UUID, member_id: uuid.UUID, include_email: bool
) -> MemberResponse:
    _ = include_email
    # WR-C01: Direct authorized member-by-ID lookup (no 100-row pagination cap).
    try:
        row = session.execute(
            text(
                """
                SELECT id, user_id, role, status, display_name, email, joined_at, updated_at
                  FROM public.get_workspace_member(:wid, :mid)
                """
            ),
            {"wid": workspace_id, "mid": member_id},
        ).mappings().one_or_none()
    except DBAPIError as exc:
        raise _map_workspace_db_error(exc) from exc
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace member not found.",
        )
    return MemberResponse(
        id=row["id"],
        user_id=row["user_id"],
        role=row["role"],
        status=row["status"],
        display_name=row["display_name"],
        email=row["email"],
        joined_at=row["joined_at"],
        updated_at=row["updated_at"],
    )


def add_member(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    payload: MemberAddRequest,
) -> MemberResponse:
    try:
        member_id: uuid.UUID = session.execute(
            text("SELECT public.add_workspace_member(:wid, :email, :role)"),
            {"wid": workspace_id, "email": payload.email, "role": payload.role},
        ).scalar_one()
    except DBAPIError as exc:
        raise _map_workspace_db_error(exc) from exc
    return _fetch_member_response(
        session, workspace_id=workspace_id, member_id=member_id, include_email=True
    )


def update_member_role(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    member_id: uuid.UUID,
    payload: MemberRoleUpdateRequest,
) -> MemberResponse:
    try:
        updated_id: uuid.UUID = session.execute(
            text("SELECT public.update_workspace_member_role(:wid, :mid, :role)"),
            {"wid": workspace_id, "mid": member_id, "role": payload.role},
        ).scalar_one()
    except DBAPIError as exc:
        raise _map_workspace_db_error(exc) from exc
    return _fetch_member_response(
        session, workspace_id=workspace_id, member_id=updated_id, include_email=True
    )


def revoke_member(
    session: Session, *, workspace_id: uuid.UUID, member_id: uuid.UUID
) -> MemberRevokeResponse:
    try:
        revoked_id: uuid.UUID = session.execute(
            text("SELECT public.revoke_workspace_member(:wid, :mid)"),
            {"wid": workspace_id, "mid": member_id},
        ).scalar_one()
    except DBAPIError as exc:
        raise _map_workspace_db_error(exc) from exc
    return MemberRevokeResponse(id=revoked_id, status="revoked")


def transfer_ownership(
    session: Session, *, workspace_id: uuid.UUID, target_member_id: uuid.UUID
) -> OwnershipTransferResponse:
    try:
        previous_owner_member_id: uuid.UUID = session.execute(
            text("SELECT public.transfer_workspace_ownership(:wid, :tmid)"),
            {"wid": workspace_id, "tmid": target_member_id},
        ).scalar_one()
    except DBAPIError as exc:
        raise _map_workspace_db_error(exc) from exc
    return OwnershipTransferResponse(
        workspace_id=workspace_id,
        new_owner_member_id=target_member_id,
        previous_owner_member_id=previous_owner_member_id,
        previous_owner_role="admin",
    )
