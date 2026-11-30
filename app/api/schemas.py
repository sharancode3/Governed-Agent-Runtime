"""Strict typed Pydantic API contracts matching docs/backend/API_AND_DATA_CONTRACTS.md."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class BudgetSummaryResponse(BaseModel):
    """Positive configured budget profile exposed by the safe agent catalog."""

    max_model_turns: int
    max_action_proposals: int


class AgentProfileResponse(BaseModel):
    """Safe catalog projection of an enabled server-owned profile version."""

    agent_profile_id: str
    profile_version: int
    enabled: bool
    capabilities: list[str]
    model_ref: str
    policy_bundle_ref: str
    budget: BudgetSummaryResponse


class AgentCatalogResponse(BaseModel):
    """List of enabled agent profiles visible to the authenticated principal."""

    agents: list[AgentProfileResponse]


class CreateRunRequest(BaseModel):
    """Untrusted run-creation request; identity/roles/capabilities are forbidden."""

    model_config = ConfigDict(extra="forbid", strict=True)

    task: str = Field(min_length=1, max_length=4000)
    agent_profile_id: str = Field(min_length=1, max_length=128)
    client_request_id: str | None = Field(default=None, max_length=64)

    @field_validator("task", "agent_profile_id")
    @classmethod
    def _reject_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank.")
        return cleaned

    @field_validator("client_request_id")
    @classmethod
    def _clean_client_request_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class CreateRunResponse(BaseModel):
    """Created or idempotently replayed run summary with pinned profile/policy versions."""

    run_id: str
    state: str
    agent_profile_id: str
    agent_profile_version: int
    policy_version: str
    build_version: str
    effective_model_ref: str | None = None
    created_at: datetime
    status_url: str


class RunUsageSummary(BaseModel):
    """Observed vs configured positive P0 budget counters."""

    consumed_model_turns: int
    max_model_turns: int
    consumed_action_proposals: int
    max_action_proposals: int


class RunDetailResponse(BaseModel):
    """Run status projection without raw prompts, secrets, or unrelated user records."""

    run_id: str
    state: str
    agent_profile_id: str
    agent_profile_version: int
    policy_version: str
    build_version: str
    effective_model_ref: str | None = None
    task_summary: str
    pending_approval_id: str | None
    failure_code: str | None
    limit_reason: str | None
    usage: RunUsageSummary
    correlation_id: str
    created_at: datetime
    updated_at: datetime
    finished_at: datetime | None


class RunSummaryItem(BaseModel):
    """Scoped, minimized run list summary row."""

    run_id: str
    principal_id: str
    state: str
    agent_profile_id: str
    agent_profile_version: int
    policy_version: str
    build_version: str
    effective_model_ref: str | None = None
    task_summary: str
    pending_approval_id: str | None
    failure_code: str | None
    limit_reason: str | None
    usage: RunUsageSummary
    correlation_id: str
    created_at: datetime
    updated_at: datetime
    finished_at: datetime | None


class RunListResponse(BaseModel):
    """Paginated list of runs strictly scoped to caller identity and tenant."""

    total: int
    limit: int
    offset: int
    runs: list[RunSummaryItem]


class AuditEventItem(BaseModel):
    """Redacted audit timeline entry returned by /v1/runs/{run_id}/events."""

    event_id: str
    run_id: str
    action_id: str | None
    event_type: str
    actor_type: str
    actor_id: str
    timestamp: datetime
    registry_version: int | None
    policy_version: str | None
    build_version: str
    correlation_id: str
    details: dict[str, Any]


class RunEventsResponse(BaseModel):
    """Paginated redacted audit event history for an authorized run."""

    run_id: str
    total: int
    limit: int
    offset: int
    events: list[AuditEventItem]


class CancelRunRequest(BaseModel):
    """Optional cancellation payload forbidding undeclared fields."""

    model_config = ConfigDict(extra="forbid", strict=True)

    reason: str | None = Field(default=None, max_length=256)

    @field_validator("reason")
    @classmethod
    def _clean_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class CancelRunResponse(BaseModel):
    """Outcome of a requester/operator run cancellation request."""

    run_id: str
    state: str
    cancelled_at: datetime
    pending_approval_invalidated: bool


class ApprovalSummaryItem(BaseModel):
    """Exact normalized action and approval context required for human review."""

    approval_id: str
    action_id: str
    run_id: str
    status: str
    requester_principal_id: str
    agent_profile_id: str
    agent_profile_version: int
    policy_version: str
    tool: str
    target: dict[str, Any]
    arguments: dict[str, Any]
    resource_version: str | None
    action_digest: str
    reason_code: str | None
    created_at: datetime
    expires_at: datetime
    decided_at: datetime | None
    approver_id: str | None
    decision_comment: str | None


class ApprovalListResponse(BaseModel):
    """Paginated list of approvals visible to an authorized approver."""

    total: int
    limit: int
    offset: int
    approvals: list[ApprovalSummaryItem]


class ApprovalDecisionRequest(BaseModel):
    """Human approval decision; caller cannot supply replacement action fields."""

    model_config = ConfigDict(extra="forbid", strict=True)

    decision: Literal["APPROVE", "REJECT"]
    comment: str | None = Field(default=None, max_length=500)

    @field_validator("comment")
    @classmethod
    def _clean_comment(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ApprovalDecisionResponse(BaseModel):
    """Result of applying a human approval decision and post-approval revalidation."""

    approval_id: str
    approval_state: str
    run_id: str
    action_state: str
    replayed: bool = False


class ReadinessDependencies(BaseModel):
    """Live dependency readiness status without leaking URLs or credentials."""

    postgres: Literal["ready", "unavailable"]
    opa: Literal["ready", "unavailable"]


class ReadinessResponse(BaseModel):
    """Readiness probe payload for /health/ready."""

    status: Literal["ready", "not_ready"]
    service: str
    build_version: str
    dependencies: ReadinessDependencies


class DraftProfileVersionRequest(BaseModel):
    """Operator-submitted specification for a new immutable profile version."""

    model_config = ConfigDict(extra="forbid", strict=True)

    owner_id: str = Field(..., min_length=1, max_length=100)
    capabilities: list[str] = Field(..., min_length=1, max_length=32)
    allowed_roles: list[str] = Field(..., min_length=1, max_length=10)
    model_ref: str = Field(..., min_length=1, max_length=120)
    policy_bundle_ref: str = Field(..., min_length=1, max_length=120)
    max_model_turns: int = Field(..., ge=1, le=100)
    max_action_proposals: int = Field(..., ge=1, le=200)
    reason: str = Field(default="Operator drafted immutable profile version.", min_length=1, max_length=500)


class ProfileLifecycleEventItem(BaseModel):
    """Append-only governance audit item for profile version lifecycle changes."""

    event_id: str
    profile_id: str
    profile_version: int
    event_type: str
    actor_id: str
    timestamp: datetime
    correlation_id: str
    reason: str
    eval_run_id: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class ProfileVersionDetailResponse(BaseModel):
    """Safe operator view of an immutable agent profile version."""

    agent_profile_id: str
    profile_version: int
    owner_id: str
    enabled: bool
    lifecycle_state: str
    is_active: bool
    capabilities: list[str]
    allowed_roles: list[str]
    model_ref: str
    policy_bundle_ref: str
    budget: BudgetSummaryResponse
    created_at: datetime
    activated_by: str | None = None
    activated_at: datetime | None = None
    activation_eval_run_id: str | None = None
    revoked_by: str | None = None
    revoked_at: datetime | None = None
    revocation_reason: str | None = None


class ProfileVersionsListResponse(BaseModel):
    """All immutable versions and lifecycle events for an agent profile."""

    agent_profile_id: str
    versions: list[ProfileVersionDetailResponse]
    lifecycle_events: list[ProfileLifecycleEventItem]


class ActivateProfileRequest(BaseModel):
    """Operator request triggering gated validation and activation."""

    model_config = ConfigDict(extra="forbid", strict=True)

    reason: str = Field(default="Operator requested gated profile activation.", min_length=1, max_length=500)


class ActivateProfileResponse(BaseModel):
    """Result after all frozen policy and scenario gates pass and activate the version."""

    activated: bool
    agent_profile_id: str
    profile_version: int
    lifecycle_state: str
    eval_run_id: str
    policy_passed: int
    policy_total: int
    workflow_passed: int
    workflow_total: int
    candidate_passed: int = 0
    candidate_total: int = 0
    unauthorized_side_effects: int
    event_id: str


class RevokeProfileRequest(BaseModel):
    """Privileged operator revocation request requiring an explicit reason."""

    model_config = ConfigDict(extra="forbid", strict=True)

    reason: str = Field(..., min_length=3, max_length=500)


class RevokeProfileResponse(BaseModel):
    """Summary of revoked profile versions and affected runs/actions."""

    profile_id: str
    revoked_versions: list[int]
    blocked_run_ids: list[str]
    reconciled_action_ids: list[str]
    inconclusive_action_ids: list[str]
    event_id: str


class ToolExecutionSummaryItem(BaseModel):
    """Redacted execution attempt metadata for recovery inspection."""

    execution_id: str
    attempt_sequence: int
    downstream_idempotency_key: str
    dispatched_at: datetime
    responded_at: datetime | None = None
    result_class: str | None = None
    outcome_ref: str | None = None
    error_code: str | None = None


class ActionResolutionSummaryItem(BaseModel):
    """Recorded manual operator resolution for an inconclusive action."""

    resolution_id: str
    operator_id: str
    resolution: str
    evidence_ref: str
    reason: str
    resolved_at: datetime
    correlation_id: str


class ActionDetailResponse(BaseModel):
    """Action state, downstream execution trace, and manual resolution summary."""

    action_id: str
    run_id: str
    state: str
    tool: str
    result_class: str | None = None
    failure_code: str | None = None
    attempt_count: int
    authorization_decision_id: str | None = None
    approval_id: str | None = None
    executions: list[ToolExecutionSummaryItem]
    manual_resolution: ActionResolutionSummaryItem | None = None
    created_at: datetime
    updated_at: datetime


class ReconcileActionResponse(BaseModel):
    """Result of read-only downstream reconciliation check."""

    action_id: str
    run_id: str
    action_state: str
    run_state: str
    reconciliation_outcome: str
    executions: list[ToolExecutionSummaryItem]


class ManualResolutionRequest(BaseModel):
    """Privileged operator evidence-backed resolution of NEEDS_OPERATOR action."""

    model_config = ConfigDict(extra="forbid", strict=True)

    resolution: Literal["EFFECT_CONFIRMED", "EFFECT_ABSENT"]
    evidence_ref: str = Field(..., min_length=3, max_length=200)
    reason: str = Field(..., min_length=5, max_length=500)


class ManualResolutionResponse(BaseModel):
    """Atomic confirmation of an audited operator resolution."""

    resolution_id: str
    action_id: str
    run_id: str
    action_state: str
    run_state: str
    resolution: str
    evidence_ref: str
    resolved_at: datetime


class PendingRecoveryActionItem(BaseModel):
    """Summary entry for an action awaiting reconciliation or operator attention."""

    action_id: str
    run_id: str
    agent_profile_id: str
    agent_profile_version: int
    tool: str
    action_state: str
    run_state: str
    attempt_count: int
    failure_code: str | None = None
    updated_at: datetime


class PendingRecoveryActionsResponse(BaseModel):
    """List of actions currently awaiting recovery or operator resolution."""

    actions: list[PendingRecoveryActionItem]


class RuntimeTelemetryProfileEntry(BaseModel):
    """Runtime scorecard counts derived strictly from durable workflow telemetry."""

    agent_profile_id: str
    agent_profile_version: int
    total_runs: int
    completed_runs: int
    denied_runs: int
    failed_runs: int
    cancelled_runs: int
    limit_reached_runs: int
    active_or_paused_runs: int
    total_actions: int
    approval_requested_count: int
    approval_approved_count: int
    approval_rejected_count: int
    outcome_unknown_count: int
    needs_operator_count: int
    reconciled_count: int
    manual_resolution_count: int
    measured_latency_sample_count: int
    median_latency_ms: int | None = None
    p95_latency_ms: int | None = None
    measured_token_turn_count: int
    unmeasured_token_turn_count: int
    input_tokens_total: int | None = None
    output_tokens_total: int | None = None
    provider_cost_usd: float | None = None
    small_sample_disclosure: str | None = None


class OperationalScorecardResponse(BaseModel):
    """Per-profile operational scorecard keeping runtime metrics separate from evaluation runs."""

    tenant_id: str
    runtime_telemetry_by_profile: list[RuntimeTelemetryProfileEntry]
    deterministic_evaluation_runs: list[dict[str, Any]]
    measurement_disclosures: list[str]
