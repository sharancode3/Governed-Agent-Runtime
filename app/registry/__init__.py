"""Server-owned agent profile registry and independent capability enforcement."""

from app.registry.capability_gate import (
    CapabilityCheckResult,
    evaluate_agent_capability,
)
from app.registry.seed import (
    ASSISTANT_PROFILE_ID,
    DEFAULT_P0_POLICY_BUNDLE_REF,
    OPERATION_EXPENSE_CREATE_DRAFT,
    OPERATION_EXPENSE_READ_CLAIMS,
    OPERATION_EXPENSE_SUBMIT_CLAIM,
    OPERATION_EXPENSE_UPDATE_DRAFT,
    READER_PROFILE_ID,
    build_temporary_seed_profiles,
)
from app.registry.service import AgentProfileSummary, InMemoryAgentRegistry

__all__ = [
    "ASSISTANT_PROFILE_ID",
    "AgentProfileSummary",
    "CapabilityCheckResult",
    "DEFAULT_P0_POLICY_BUNDLE_REF",
    "InMemoryAgentRegistry",
    "OPERATION_EXPENSE_CREATE_DRAFT",
    "OPERATION_EXPENSE_READ_CLAIMS",
    "OPERATION_EXPENSE_SUBMIT_CLAIM",
    "OPERATION_EXPENSE_UPDATE_DRAFT",
    "READER_PROFILE_ID",
    "build_temporary_seed_profiles",
    "evaluate_agent_capability",
]
