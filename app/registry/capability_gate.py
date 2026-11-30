"""Independent registered-agent capability gate executed before OPA or tools."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4

from app.domain.entities import Action, AgentRegistration, AuthorizationDecision
from app.domain.states import (
    ActionState,
    DecisionOutcome,
    DecisionSource,
    DomainViolationError,
    ErrorCode,
)


@dataclass(frozen=True)
class CapabilityCheckResult:
    """Outcome of checking whether an action operation is registered for the pinned profile."""

    allowed: bool
    decision: AuthorizationDecision | None = None


def evaluate_agent_capability(
    *,
    registration: AgentRegistration,
    action: Action,
    now: datetime,
    decision_id: str | None = None,
) -> CapabilityCheckResult:
    """Check the pinned profile's exact capability allowlist independently of OPA.

    If the canonical operation is absent, return an explicit DENY authorization decision
    with source AGENT_REGISTRY and reason CAPABILITY_NOT_REGISTERED so callers must
    skip OPA and tool dispatch.
    """
    if action.state != ActionState.VALIDATED:
        raise DomainViolationError(
            ErrorCode.CONFLICT,
            f"Capability check requires VALIDATED action state, got {action.state.value}.",
        )

    operation_id = action.canonical_action.tool
    if registration.has_capability(operation_id):
        return CapabilityCheckResult(allowed=True, decision=None)

    denial = AuthorizationDecision(
        decision_id=decision_id or f"dec_{uuid4().hex[:16]}",
        action_id=action.action_id,
        source=DecisionSource.AGENT_REGISTRY,
        decision=DecisionOutcome.DENY,
        reason_code=ErrorCode.CAPABILITY_NOT_REGISTERED.value,
        input_digest=action.action_digest,
        evaluated_at=now,
        registry_version=registration.profile_version,
        policy_id=None,
        policy_version=None,
        obligations=(),
    )
    return CapabilityCheckResult(allowed=False, decision=denial)
