"""Strict Pydantic v2 contracts for Agent Catalogue & Workspace Entitlements (Phase 3B.4)."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict

AgentCatalogueStatus = Literal["active", "coming_soon", "deprecated"]
EntitlementStatus = Literal["trial", "active", "expired", "suspended", "revoked"]


class AgentCatalogueItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    agent_key: str
    display_name: str
    description: str
    status: AgentCatalogueStatus
    is_default_enabled: bool
    # Explicitly discloses that catalogue registration does NOT imply live execution engine.
    execution_engine_available: bool = False


class AgentCatalogueListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[AgentCatalogueItem]


class WorkspaceAgentItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_id: uuid.UUID
    agent_key: str
    display_name: str
    description: str
    catalogue_status: AgentCatalogueStatus
    entitled: bool
    entitlement_status: EntitlementStatus | None
    valid_from: datetime | None
    valid_until: datetime | None
    # ED-R01: Distinguish role-based execution permission from operational engine readiness.
    execution_permitted: bool
    execution_engine_available: bool = False
    can_execute: bool
    can_view_reports: bool


class WorkspaceAgentListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: uuid.UUID
    my_role: str
    items: list[WorkspaceAgentItem]


class AgentAccessContext(BaseModel):
    """Server-verified authorization context returned by require_entitled_agent()."""

    model_config = ConfigDict(extra="forbid")

    user_id: uuid.UUID
    workspace_id: uuid.UUID
    workspace_role: str
    agent_id: uuid.UUID
    agent_key: str
    entitlement_id: uuid.UUID
    entitlement_status: EntitlementStatus
