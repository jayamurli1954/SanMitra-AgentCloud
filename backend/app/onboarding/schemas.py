"""Strict Pydantic v2 contracts for Phase 3B.5 Customer Onboarding."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict

OnboardingStage = Literal["workspace_required", "pending_entitlement", "ready_for_agent_setup"]


class OnboardingAgentSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_key: str
    display_name: str
    catalogue_status: str
    entitled: bool
    entitlement_status: str | None
    execution_permitted: bool
    execution_engine_available: bool = False
    can_execute: bool = False


class OnboardingWorkspaceSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    name: str
    slug: str
    country_code: str
    base_currency: str
    timezone: str
    locale: str
    fy_start_month: int
    my_role: str
    created_at: datetime
    agents: list[OnboardingAgentSummary]


class OnboardingStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage: OnboardingStage
    has_active_workspace: bool
    has_entitled_agent: bool
    onboarding_complete: bool
    cfo_execution_engine_available: bool = False
    ai_narrative_enabled: bool = False
    workspaces: list[OnboardingWorkspaceSummary]


class OnboardingWorkspaceCreateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    created: bool
    stage: OnboardingStage
    workspace: OnboardingWorkspaceSummary
