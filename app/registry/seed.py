"""Temporary P0 bootstrap seed profiles over the shared synthetic expense runtime.

Note: These seeded definitions are explicitly temporary bootstrap configuration used
until Phase 4 introduces durable PostgreSQL-backed agent_registry storage.
"""

from __future__ import annotations

from datetime import datetime, timezone

from app.configuration.settings import SUPPORTED_ALL_MODEL_REFS
from app.domain.entities import AgentRegistration, RunBudget
from app.domain.states import DomainViolationError, ErrorCode

SEED_CREATED_AT = datetime(2026, 11, 29, 0, 0, tzinfo=timezone.utc)

DEFAULT_P0_MODEL_REF = "scripted-deterministic-v1"
SUPPORTED_SEED_MODEL_REFS: frozenset[str] = SUPPORTED_ALL_MODEL_REFS
DEFAULT_P0_POLICY_BUNDLE_REF = "demo-policy-1"

ASSISTANT_PROFILE_ID = "expense_assistant"
READER_PROFILE_ID = "expense_reader"

OPERATION_EXPENSE_READ_CLAIMS = "expense.read_claims"
OPERATION_EXPENSE_CREATE_DRAFT = "expense.create_draft"
OPERATION_EXPENSE_UPDATE_DRAFT = "expense.update_draft"
OPERATION_EXPENSE_SUBMIT_CLAIM = "expense.submit_claim"


def build_temporary_seed_profiles(
    *,
    model_ref: str = DEFAULT_P0_MODEL_REF,
) -> tuple[AgentRegistration, AgentRegistration]:
    """Return immutable P0 seeded profiles sharing one runtime and tool boundary."""
    clean_model_ref = model_ref.strip()
    if clean_model_ref not in SUPPORTED_SEED_MODEL_REFS:
        raise DomainViolationError(
            ErrorCode.VALIDATION_ERROR,
            f"Unsupported seed model_ref '{clean_model_ref}'.",
        )
    shared_budget = RunBudget(max_model_turns=8, max_action_proposals=12)
    authorized_roles = frozenset({"requester", "operator"})

    assistant = AgentRegistration(
        profile_id=ASSISTANT_PROFILE_ID,
        profile_version=1,
        owner_id="platform-seed-owner",
        enabled=True,
        capabilities=frozenset(
            {
                OPERATION_EXPENSE_READ_CLAIMS,
                OPERATION_EXPENSE_CREATE_DRAFT,
                OPERATION_EXPENSE_UPDATE_DRAFT,
                OPERATION_EXPENSE_SUBMIT_CLAIM,
            }
        ),
        model_ref=clean_model_ref,
        policy_bundle_ref=DEFAULT_P0_POLICY_BUNDLE_REF,
        budget=shared_budget,
        allowed_roles=authorized_roles,
        created_at=SEED_CREATED_AT,
    )

    reader = AgentRegistration(
        profile_id=READER_PROFILE_ID,
        profile_version=1,
        owner_id="platform-seed-owner",
        enabled=True,
        capabilities=frozenset({OPERATION_EXPENSE_READ_CLAIMS}),
        model_ref=clean_model_ref,
        policy_bundle_ref=DEFAULT_P0_POLICY_BUNDLE_REF,
        budget=shared_budget,
        allowed_roles=authorized_roles,
        created_at=SEED_CREATED_AT,
    )

    return assistant, reader
