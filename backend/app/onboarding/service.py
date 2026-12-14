"""Phase 3B.5 Customer Onboarding service (zero new tables; derives state authoritatively)."""

import uuid

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.db.context import set_transaction_tenant_context
from app.entitlements.schemas import WorkspaceAgentItem
from app.entitlements.service import list_workspace_agents
from app.onboarding.schemas import (
    OnboardingAgentSummary,
    OnboardingStage,
    OnboardingStatusResponse,
    OnboardingWorkspaceCreateResponse,
    OnboardingWorkspaceSummary,
)
from app.workspaces.schemas import WorkspaceCreateRequest
from app.workspaces.service import _map_workspace_db_error


def _agent_items_to_summary(items: list[WorkspaceAgentItem]) -> list[OnboardingAgentSummary]:
    return [
        OnboardingAgentSummary(
            agent_key=i.agent_key,
            display_name=i.display_name,
            catalogue_status=i.catalogue_status,
            entitled=i.entitled,
            entitlement_status=i.entitlement_status,
            execution_permitted=i.execution_permitted,
            execution_engine_available=i.execution_engine_available,
            can_execute=i.can_execute,
        )
        for i in items
    ]


def _derive_stage(has_workspace: bool, has_entitled_agent: bool) -> OnboardingStage:
    if not has_workspace:
        return "workspace_required"
    if not has_entitled_agent:
        return "pending_entitlement"
    return "ready_for_agent_setup"


def get_onboarding_status(session: Session, *, actor_user_id: uuid.UUID) -> OnboardingStatusResponse:
    # Verify caller is active & email-verified before deriving onboarding state.
    user_ok = session.execute(
        text(
            """
            SELECT 1 FROM public.users
             WHERE id = :uid AND status = 'active' AND email_verified = true
            """
        ),
        {"uid": actor_user_id},
    ).scalar_one_or_none()
    if user_ok is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Authenticated account is not eligible for onboarding.",
        )

    # Pre-workspace discovery: find caller's active workspace IDs via memberships_select RLS,
    # then bind app.current_workspace_id per workspace to load details under workspaces_tenant_select.
    set_transaction_tenant_context(session, user_id=actor_user_id)
    candidate_ids = [
        r[0]
        for r in session.execute(
            text(
                """
                SELECT m.workspace_id
                  FROM public.workspace_memberships AS m
                 WHERE m.user_id = :uid
                   AND m.status = 'active'
                 ORDER BY m.created_at ASC, m.id ASC
                """
            ),
            {"uid": actor_user_id},
        ).all()
    ]

    ws_rows = []
    for cand_wid in candidate_ids:
        set_transaction_tenant_context(session, user_id=actor_user_id, workspace_id=cand_wid)
        r = session.execute(
            text(
                """
                SELECT w.id, w.name, w.slug, w.country_code, w.base_currency,
                       w.timezone, w.locale, w.fy_start_month, m.role AS my_role, w.created_at
                  FROM public.workspaces AS w
                  JOIN public.workspace_memberships AS m
                    ON m.workspace_id = w.id AND m.user_id = :uid AND m.status = 'active'
                 WHERE w.id = :wid
                   AND w.status = 'active'
                """
            ),
            {"uid": actor_user_id, "wid": cand_wid},
        ).mappings().one_or_none()
        if r is not None:
            ws_rows.append(r)

    summaries: list[OnboardingWorkspaceSummary] = []
    any_entitled = False
    for r in ws_rows:
        # ON-R02: Skip workspaces that become archived/revoked between discovery and agent lookup.
        try:
            ws_agents = list_workspace_agents(session, actor_user_id=actor_user_id, workspace_id=r["id"])
        except HTTPException as exc:
            if exc.status_code == status.HTTP_404_NOT_FOUND:
                continue
            raise
        agent_summaries = _agent_items_to_summary(ws_agents.items)
        if any(a.entitled for a in agent_summaries):
            any_entitled = True
        summaries.append(
            OnboardingWorkspaceSummary(
                id=r["id"],
                name=r["name"],
                slug=r["slug"],
                country_code=r["country_code"].strip(),
                base_currency=r["base_currency"].strip(),
                timezone=r["timezone"],
                locale=r["locale"],
                fy_start_month=int(r["fy_start_month"]),
                my_role=r["my_role"],
                created_at=r["created_at"],
                agents=agent_summaries,
            )
        )

    stage = _derive_stage(bool(summaries), any_entitled)
    return OnboardingStatusResponse(
        stage=stage,
        has_active_workspace=bool(summaries),
        has_entitled_agent=any_entitled,
        onboarding_complete=stage == "ready_for_agent_setup",
        cfo_execution_engine_available=False,
        workspaces=summaries,
    )


def create_or_resume_onboarding_workspace(
    session: Session, *, actor_user_id: uuid.UUID, payload: WorkspaceCreateRequest
) -> OnboardingWorkspaceCreateResponse:
    """
    Idempotent onboarding workspace creation:
    - If the caller already belongs to an active workspace with this slug, returns it (created=False).
    - Otherwise atomically creates the workspace + owner membership via create_workspace_with_owner().
    - Never auto-grants paid or trial entitlements.
    """
    def _find_authorized_workspace_by_slug() -> object | None:
        set_transaction_tenant_context(session, user_id=actor_user_id)
        candidate_ids = [
            r[0]
            for r in session.execute(
                text(
                    """
                    SELECT m.workspace_id
                      FROM public.workspace_memberships AS m
                     WHERE m.user_id = :uid
                       AND m.status = 'active'
                     ORDER BY m.created_at ASC, m.id ASC
                    """
                ),
                {"uid": actor_user_id},
            ).all()
        ]
        for cand_wid in candidate_ids:
            set_transaction_tenant_context(session, user_id=actor_user_id, workspace_id=cand_wid)
            hit = session.execute(
                text(
                    """
                    SELECT w.id, w.name, w.slug, w.country_code, w.base_currency,
                           w.timezone, w.locale, w.fy_start_month, m.role AS my_role, w.created_at
                      FROM public.workspaces AS w
                      JOIN public.workspace_memberships AS m
                        ON m.workspace_id = w.id AND m.user_id = :uid AND m.status = 'active'
                     WHERE w.id = :wid
                       AND w.status = 'active'
                       AND w.slug = :slug
                    """
                ),
                {"uid": actor_user_id, "wid": cand_wid, "slug": payload.slug},
            ).mappings().one_or_none()
            if hit is not None:
                return hit
        return None

    existing = _find_authorized_workspace_by_slug()

    created = False
    if existing is None:
        try:
            with session.begin_nested():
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
            orig = getattr(exc, "orig", None)
            if getattr(orig, "sqlstate", None) == "23505":
                # ON-R01: Recover gracefully if a concurrent request by the SAME user just created this slug.
                recovered = _find_authorized_workspace_by_slug()
                if recovered is not None:
                    existing = recovered
                else:
                    raise _map_workspace_db_error(exc) from exc
            else:
                raise _map_workspace_db_error(exc) from exc
        else:
            created = True
            set_transaction_tenant_context(session, user_id=actor_user_id, workspace_id=ws_id)
            existing = session.execute(
                text(
                    """
                    SELECT w.id, w.name, w.slug, w.country_code, w.base_currency,
                           w.timezone, w.locale, w.fy_start_month, m.role AS my_role, w.created_at
                      FROM public.workspaces AS w
                      JOIN public.workspace_memberships AS m
                        ON m.workspace_id = w.id AND m.user_id = :uid AND m.status = 'active'
                     WHERE w.id = :wid AND w.status = 'active'
                    """
                ),
                {"uid": actor_user_id, "wid": ws_id},
            ).mappings().one()

    ws_agents = list_workspace_agents(session, actor_user_id=actor_user_id, workspace_id=existing["id"])
    agent_summaries = _agent_items_to_summary(ws_agents.items)
    any_entitled = any(a.entitled for a in agent_summaries)
    ws_summary = OnboardingWorkspaceSummary(
        id=existing["id"],
        name=existing["name"],
        slug=existing["slug"],
        country_code=existing["country_code"].strip(),
        base_currency=existing["base_currency"].strip(),
        timezone=existing["timezone"],
        locale=existing["locale"],
        fy_start_month=int(existing["fy_start_month"]),
        my_role=existing["my_role"],
        created_at=existing["created_at"],
        agents=agent_summaries,
    )
    return OnboardingWorkspaceCreateResponse(
        created=created,
        stage=_derive_stage(True, any_entitled),
        workspace=ws_summary,
    )
