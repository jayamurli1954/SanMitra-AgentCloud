"""Phase 3B.4 Agent Catalogue & Workspace Entitlements service and FastAPI guard.

Reuses existing public.agent_catalogue and public.agent_entitlements tables (FORCE RLS,
agentcloud_app SELECT-only). Zero self-provisioning; customer owners/admins cannot grant
themselves commercial entitlements.
"""

from collections.abc import Callable
import uuid

import anyio
from fastapi import Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth.request_context import (
    AuthenticatedContext,
    get_active_session_context,
    get_authenticated_db_session,
)
from app.db.context import set_transaction_tenant_context
from app.entitlements.schemas import (
    AgentAccessContext,
    AgentCatalogueItem,
    AgentCatalogueListResponse,
    WorkspaceAgentItem,
    WorkspaceAgentListResponse,
)

EXECUTION_ALLOWED_ROLES: frozenset[str] = frozenset({"owner", "admin", "analyst"})
REPORT_VIEW_ALLOWED_ROLES: frozenset[str] = frozenset({"owner", "admin", "analyst", "viewer"})


def list_catalogue_agents(session: Session) -> AgentCatalogueListResponse:
    rows = session.execute(
        text(
            """
            SELECT id, agent_key, display_name, description, status, is_default_enabled
              FROM public.agent_catalogue
             ORDER BY agent_key ASC
            """
        )
    ).mappings().all()
    return AgentCatalogueListResponse(
        items=[
            AgentCatalogueItem(
                id=r["id"],
                agent_key=r["agent_key"],
                display_name=r["display_name"],
                description=r["description"],
                status=r["status"],
                is_default_enabled=bool(r["is_default_enabled"]),
                execution_engine_available=False,
            )
            for r in rows
        ]
    )


def list_workspace_agents(
    session: Session, *, actor_user_id: uuid.UUID, workspace_id: uuid.UUID
) -> WorkspaceAgentListResponse:
    set_transaction_tenant_context(session, user_id=actor_user_id, workspace_id=workspace_id)

    role_row = session.execute(
        text(
            """
            SELECT m.role
              FROM public.users AS u
              JOIN public.workspace_memberships AS m ON m.user_id = u.id
              JOIN public.workspaces AS w ON w.id = m.workspace_id
             WHERE u.id = :uid
               AND u.status = 'active'
               AND u.email_verified = true
               AND w.id = :wid
               AND w.status = 'active'
               AND m.workspace_id = :wid
               AND m.status = 'active'
            """
        ),
        {"uid": actor_user_id, "wid": workspace_id},
    ).scalar_one_or_none()
    if role_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found.",
        )

    my_role = str(role_row)
    rows = session.execute(
        text(
            """
            SELECT c.id AS agent_id,
                   c.agent_key,
                   c.display_name,
                   c.description,
                   c.status AS catalogue_status,
                   e.status AS entitlement_status,
                   e.valid_from,
                   e.valid_until,
                   (
                       c.status = 'active'
                       AND e.id IS NOT NULL
                       AND e.status IN ('trial', 'active')
                       AND e.valid_from <= pg_catalog.now()
                       AND (e.valid_until IS NULL OR e.valid_until > pg_catalog.now())
                   ) AS is_entitled
              FROM public.agent_catalogue AS c
              LEFT JOIN LATERAL (
                  SELECT ae.id, ae.status, ae.valid_from, ae.valid_until
                    FROM public.agent_entitlements AS ae
                   WHERE ae.workspace_id = :wid
                     AND ae.agent_id = c.id
                   ORDER BY
                     CASE WHEN ae.status IN ('trial', 'active') THEN 0 ELSE 1 END ASC,
                     ae.valid_from DESC,
                     ae.created_at DESC
                   LIMIT 1
              ) AS e ON true
             ORDER BY c.agent_key ASC
            """
        ),
        {"wid": workspace_id},
    ).mappings().all()

    items: list[WorkspaceAgentItem] = []
    for r in rows:
        entitled = bool(r["is_entitled"])
        execution_permitted = entitled and my_role in EXECUTION_ALLOWED_ROLES
        engine_available = False
        items.append(
            WorkspaceAgentItem(
                agent_id=r["agent_id"],
                agent_key=r["agent_key"],
                display_name=r["display_name"],
                description=r["description"],
                catalogue_status=r["catalogue_status"],
                entitled=entitled,
                entitlement_status=r["entitlement_status"],
                valid_from=r["valid_from"],
                valid_until=r["valid_until"],
                execution_permitted=execution_permitted,
                execution_engine_available=engine_available,
                can_execute=execution_permitted and engine_available,
                can_view_reports=entitled and my_role in REPORT_VIEW_ALLOWED_ROLES,
            )
        )
    return WorkspaceAgentListResponse(workspace_id=workspace_id, my_role=my_role, items=items)


def check_workspace_agent_access(
    session: Session,
    *,
    actor_user_id: uuid.UUID,
    workspace_id: uuid.UUID,
    agent_key: str,
    allowed_roles: frozenset[str] = EXECUTION_ALLOWED_ROLES,
) -> AgentAccessContext:
    """
    Fail-closed server-side authorization enforcing all 7 required checks:
    1. Verified authenticated user_id (supplied from VerifiedClaims + active session).
    2. Active, email-verified user account.
    3. Active workspace.
    4. Active workspace membership.
    5. Authorized workspace role (default: owner/admin/analyst for execution).
    6. Eligible agent catalogue status ('active').
    7. Valid active/trial workspace entitlement within its validity window.
    """
    set_transaction_tenant_context(session, user_id=actor_user_id, workspace_id=workspace_id)

    # ED-R02: Evaluate all authorization checks against ONE consistent PostgreSQL statement snapshot.
    row = session.execute(
        text(
            """
            SELECT m.role AS workspace_role,
                   c.id AS agent_id,
                   c.agent_key AS agent_key,
                   c.status AS catalogue_status,
                   e.id AS entitlement_id,
                   e.status AS entitlement_status
              FROM public.users AS u
              JOIN public.workspace_memberships AS m ON m.user_id = u.id
              JOIN public.workspaces AS w ON w.id = m.workspace_id
              LEFT JOIN public.agent_catalogue AS c ON c.agent_key = :key
              LEFT JOIN LATERAL (
                  SELECT ae.id, ae.status
                    FROM public.agent_entitlements AS ae
                   WHERE ae.workspace_id = :wid
                     AND ae.agent_id = c.id
                     AND ae.status IN ('trial', 'active')
                     AND ae.valid_from <= pg_catalog.now()
                     AND (ae.valid_until IS NULL OR ae.valid_until > pg_catalog.now())
                   LIMIT 1
              ) AS e ON true
             WHERE u.id = :uid
               AND u.status = 'active'
               AND u.email_verified = true
               AND w.id = :wid
               AND w.status = 'active'
               AND m.workspace_id = :wid
               AND m.status = 'active'
            """
        ),
        {"uid": actor_user_id, "wid": workspace_id, "key": agent_key},
    ).mappings().one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found.",
        )

    ws_role = str(row["workspace_role"])
    if ws_role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient workspace role for this agent action.",
        )
    if row["agent_id"] is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Requested agent was not found.",
        )
    if row["catalogue_status"] != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Requested agent is not currently available.",
        )
    if row["entitlement_id"] is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Workspace does not have an active entitlement for this agent.",
        )

    return AgentAccessContext(
        user_id=actor_user_id,
        workspace_id=workspace_id,
        workspace_role=ws_role,
        agent_id=row["agent_id"],
        agent_key=row["agent_key"],
        entitlement_id=row["entitlement_id"],
        entitlement_status=row["entitlement_status"],
    )


def require_entitled_agent(
    agent_key: str,
    *,
    allowed_roles: frozenset[str] = EXECUTION_ALLOWED_ROLES,
) -> Callable[..., object]:
    """Reusable FastAPI dependency factory enforcing all 7 entitlement authorization checks."""

    async def _dependency(
        workspace_id: uuid.UUID,
        ctx: AuthenticatedContext = Depends(get_active_session_context),
        db: Session = Depends(get_authenticated_db_session),
    ) -> AgentAccessContext:
        return await anyio.to_thread.run_sync(
            lambda: check_workspace_agent_access(
                db,
                actor_user_id=ctx.session.user_id,
                workspace_id=workspace_id,
                agent_key=agent_key,
                allowed_roles=allowed_roles,
            )
        )

    return _dependency
