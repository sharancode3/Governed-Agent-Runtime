"""Safe read-only agent catalog routes under /v1/agents."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.dependencies import CurrentPrincipal, CurrentRuntime
from app.api.schemas import AgentCatalogResponse, AgentProfileResponse, BudgetSummaryResponse
from app.domain.entities import AgentRegistration

router = APIRouter(prefix="/v1/agents", tags=["agents"])


def _to_profile_response(reg: AgentRegistration) -> AgentProfileResponse:
    return AgentProfileResponse(
        agent_profile_id=reg.profile_id,
        profile_version=reg.profile_version,
        enabled=reg.enabled,
        capabilities=sorted(reg.capabilities),
        model_ref=reg.model_ref,
        policy_bundle_ref=reg.policy_bundle_ref,
        budget=BudgetSummaryResponse(
            max_model_turns=reg.budget.max_model_turns,
            max_action_proposals=reg.budget.max_action_proposals,
        ),
    )


@router.get("", response_model=AgentCatalogResponse)
def list_agents(
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> AgentCatalogResponse:
    """List enabled agent profiles visible to the authenticated principal."""
    profiles = runtime.registry.list_accessible_profiles(principal)
    return AgentCatalogResponse(agents=[_to_profile_response(p) for p in profiles])


@router.get("/{agent_profile_id}", response_model=AgentProfileResponse)
def get_agent_detail(
    agent_profile_id: str,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> AgentProfileResponse:
    """Inspect safe metadata for an authorized, enabled profile without leaking private config."""
    reg = runtime.registry.resolve_for_run(principal, agent_profile_id)
    return _to_profile_response(reg)
