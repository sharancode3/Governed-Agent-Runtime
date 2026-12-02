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


class RiskControlsResponse(BaseModel):
    """Concrete controls linked to an asset's risk tier; never grants permissions."""

    assessment_cadence: str
    online_sampling_pct: int
    deployment_gate: str
    human_review_rule: str
    containment_authority: str
    fallback_policy: str
    grants_runtime_permission: bool = False


class RiskTierAssessmentResponse(BaseModel):
    """Explainable deterministic 3-tier risk classification summary."""

    tier: str
    rule_version: str
    score: int
    rationale: list[str]
    missing_evidence_flags: list[str]
    requires_manual_review: bool
    controls: RiskControlsResponse
    evaluated_at: datetime


class GuardrailControlPostureItem(BaseModel):
    """Evidence-backed posture check for a single governance control dimension."""

    control_name: str
    status: str
    evidence_source: str | None = None
    evidence_ref: str | None = None
    assessed_at: datetime | None = None
    assessor_version: str | None = None
    scope: str | None = None
    is_synthetic: bool = True


class GuardrailPostureResponse(BaseModel):
    """Structured inventory guardrail posture summary separated from authorization."""

    posture_rule_version: str
    overall_status: str
    is_synthetic: bool = True
    verification_provenance: str
    freshness_ttl_hours: int
    is_stale: bool
    assessed_at: datetime | None = None
    assessor_version: str | None = None
    unverified_or_stale_controls: list[str] = Field(default_factory=list)
    controls: list[GuardrailControlPostureItem] = Field(default_factory=list)
    grants_runtime_permission: bool = False


class InventoryAssetSummaryItem(BaseModel):
    """Cataloged agent inventory record clearly separated from executable GAR profiles."""

    asset_id: str
    tenant_id: str
    display_name: str
    owner: str
    purpose: str
    domain: str
    business_criticality: str
    provider: str
    model_name: str
    model_version: str
    framework: str
    tools_capabilities: list[str]
    data_sources: list[str]
    data_sensitivity: str
    permissions: str
    permission_scope: str
    environment: str
    deployment_status: str
    external_exposure: str
    side_effect_impact: str
    discovery_source: str
    is_synthetic: bool
    last_seen_at: datetime
    lifecycle_state: str
    runtime_profile_id: str | None = None
    executable_in_gar: bool
    provenance: dict[str, Any]
    risk_assessment: RiskTierAssessmentResponse | None = None
    guardrail_posture: GuardrailPostureResponse | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class InventoryAssetsListResponse(BaseModel):
    """Paginated, filtered synthetic inventory catalog response."""

    assets: list[InventoryAssetSummaryItem]
    total: int
    limit: int
    offset: int
    synthetic_only: bool = True


class InventorySummaryResponse(BaseModel):
    """Aggregate breakdown across the synthetic fleet catalog."""

    tenant_id: str
    synthetic_only: bool = True
    discovery_disclaimer: str
    total_assets: int
    onboarded_executable_count: int
    requires_manual_review_count: int
    missing_evidence_count: int
    by_lifecycle_state: dict[str, int]
    by_risk_tier: dict[str, int]
    by_posture_status: dict[str, int] = Field(default_factory=dict)
    by_domain: dict[str, int]
    by_provider: dict[str, int]
    by_framework: dict[str, int]


class InventoryLifecycleEventItem(BaseModel):
    """Append-only governance event entry for an inventory asset."""

    event_id: str
    asset_id: str
    tenant_id: str
    event_type: str
    actor_id: str
    timestamp: datetime
    correlation_id: str
    reason: str
    details: dict[str, Any]


class InventoryAssetDetailResponse(BaseModel):
    """Detailed inventory asset view with risk rationale and lifecycle history."""

    asset: InventoryAssetSummaryItem
    lifecycle_events: list[InventoryLifecycleEventItem]


class InventoryImportRequest(BaseModel):
    """Operator request importing a batch of synthetic inventory records."""

    model_config = ConfigDict(extra="forbid", strict=True)

    assets: list[dict[str, Any]] = Field(..., min_length=1, max_length=600)


class ImportRowErrorItem(BaseModel):
    """Validation or duplicate diagnostic for an individual rejected row."""

    row_index: int
    asset_id: str | None = None
    code: str
    message: str


class InventoryImportResponse(BaseModel):
    """Reviewable import outcome summarizing accepted, duplicate, and rejected rows."""

    batch_id: str
    total_submitted: int
    accepted_count: int
    skipped_duplicate_count: int
    rejected_count: int
    rejected_rows: list[ImportRowErrorItem]
    synthetic_only: bool = True


class ReassessInventoryRequest(BaseModel):
    """Operator request triggering deterministic risk re-evaluation."""

    model_config = ConfigDict(extra="forbid", strict=True)

    reason: str = Field(..., min_length=3, max_length=500)


class TransitionInventoryLifecycleRequest(BaseModel):
    """Operator request transitioning an inventory asset lifecycle state."""

    model_config = ConfigDict(extra="forbid", strict=True)

    target_state: str = Field(..., min_length=3, max_length=32)
    reason: str = Field(..., min_length=3, max_length=500)
    runtime_profile_id: str | None = Field(default=None, min_length=1, max_length=128)


class TelemetryRecordItem(BaseModel):
    """Allowlisted, redacted Phase 02 telemetry record linked across runtime/inventory/eval."""

    record_id: str
    schema_version: str
    trace_id: str
    span_id: str
    correlation_id: str
    tenant_id: str
    category: str
    event_type: str
    actor_type: str
    actor_id: str
    outcome_category: str
    event_time: datetime
    ingested_at: datetime
    asset_id: str | None = None
    agent_profile_id: str | None = None
    agent_profile_version: int | None = None
    risk_tier: str | None = None
    provider: str | None = None
    model_ref: str | None = None
    policy_version: str | None = None
    build_version: str | None = None
    eval_run_id: str | None = None
    eval_version: str | None = None
    incident_id: str | None = None
    run_id: str | None = None
    action_id: str | None = None
    approval_id: str | None = None
    tool_name: str | None = None
    dependency_name: str | None = None
    reason_code: str | None = None
    error_code: str | None = None
    latency_ms: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)


class TelemetryRecordsResponse(BaseModel):
    """Paginated response for role-scoped telemetry record queries."""

    total: int
    limit: int
    offset: int
    records: list[TelemetryRecordItem]


class TelemetryHealthItem(BaseModel):
    """Bounded exporter and telemetry pipeline degradation metrics."""

    status: str
    queue_capacity: int
    buffered_count: int
    exported_count: int
    dropped_count: int
    failure_count: int
    last_error_code: str | None = None
    last_failure_at: datetime | None = None


class TelemetrySummaryResponse(BaseModel):
    """Time-windowed operational summary with explicit denominators and null missing metrics."""

    source: str
    window_start: datetime
    window_end: datetime
    evaluated_at: datetime
    total_events: int
    distinct_runs: int
    outcome_counts: dict[str, int]
    category_counts: dict[str, int]
    risk_tier_counts: dict[str, int]
    latency_sample_count: int
    median_latency_ms: int | None = None
    p95_latency_ms: int | None = None
    token_sample_count: int
    input_tokens_total: int | None = None
    output_tokens_total: int | None = None
    small_sample_disclosure: str | None = None
    missing_data_disclosures: list[str]
    exporter_health: TelemetryHealthItem


class SubmitRunFeedbackRequest(BaseModel):
    """Authorized request recording structured feedback for a run."""

    model_config = ConfigDict(extra="forbid", strict=True)

    rating: str = Field(..., min_length=3, max_length=32)
    category: str = Field(default="outcome_quality", min_length=1, max_length=64)
    comment: str | None = Field(default=None, max_length=500)


class RunFeedbackItem(BaseModel):
    """Persisted, redacted qualitative run feedback entry."""

    feedback_id: str
    run_id: str
    tenant_id: str
    principal_id: str
    rating: str
    category: str
    comment: str | None = None
    created_at: datetime


class RunFeedbackListResponse(BaseModel):
    """List of feedback entries associated with a run."""

    run_id: str
    total: int
    feedback: list[RunFeedbackItem]


class RunOfflineEvaluationRequest(BaseModel):
    """Operator/approver request running reproducible offline regression + red-team checks."""

    model_config = ConfigDict(extra="forbid", strict=True)

    include_red_team: bool = True
    include_s25: bool = True
    stochastic_k: int = Field(default=3, ge=1, le=10)
    stochastic_samples: int = Field(default=2, ge=1, le=10)
    include_baseline_comparison: bool = True
    agent_profile_id: str | None = Field(default=None, min_length=1, max_length=128)
    risk_tier: str | None = Field(default=None, min_length=3, max_length=32)


class OfflineEvaluationRunItem(BaseModel):
    """Persisted offline evaluation summary record separated from online samples."""

    eval_run_id: str
    scenario_set_version: str
    agent_profile_id: str
    agent_profile_version: int
    policy_version: str
    build_version: str
    model_ref: str
    sample_count: int
    summary: dict[str, Any]
    created_at: str


class OfflineEvaluationRunsResponse(BaseModel):
    """List of offline evaluation runs."""

    total: int
    runs: list[OfflineEvaluationRunItem]


class SampleOnlineEvalRequest(BaseModel):
    """Request evaluating an opted-in run via deterministic risk-tier sampling + advisory grader."""

    model_config = ConfigDict(extra="forbid", strict=True)

    run_id: str = Field(..., min_length=3, max_length=128)
    opt_in_eligible: bool = True
    force_sample: bool = False


class OnlineEvalSampleItem(BaseModel):
    """Redacted post-run sampled evaluation record separated from offline gates."""

    sample_id: str
    eval_version: str
    dataset_id: str
    tenant_id: str
    run_id: str
    agent_profile_id: str
    agent_profile_version: int
    risk_tier: str
    sampling_rate_pct: int
    sampling_reason: str
    redacted_task_digest: str
    redacted_outcome_summary: str
    deterministic_oracle_passed: bool | None = None
    deterministic_signals: dict[str, Any] = Field(default_factory=dict)
    advisory_grader_ref: str | None = None
    advisory_groundedness_pct: int | None = None
    advisory_relevance_pct: int | None = None
    advisory_hallucination_flag: bool | None = None
    advisory_rationale: str | None = None
    advisory_disagreement: bool
    grader_kind: str | None = None
    rule_consistency_passed: bool | None = None
    claim_state_mismatch: bool | None = None
    measurement_status: str | None = None
    human_review_rubric_version: str | None = None
    grader_status: str
    human_review_required: bool
    human_review_status: str
    human_reviewer_id: str | None = None
    human_review_notes: str | None = None
    reviewed_at: datetime | None = None
    retention_expires_at: datetime | None = None
    created_at: datetime


class OnlineSamplingTriggerResponse(BaseModel):
    """Outcome of invoking risk-tier online sampling for a run."""

    sampled: bool
    run_id: str
    risk_tier: str
    sampling_rate_pct: int
    deterministic_bucket: int
    reason: str
    sample: OnlineEvalSampleItem | None = None


class OnlineEvalSampleListResponse(BaseModel):
    """Paginated list of online sampled evaluations and review queue items."""

    total: int
    limit: int
    offset: int
    samples: list[OnlineEvalSampleItem]


class ReviewOnlineSampleRequest(BaseModel):
    """Operator/approver human review resolution for an escalated or flagged sample."""

    model_config = ConfigDict(extra="forbid", strict=True)

    decision: str = Field(..., min_length=3, max_length=32)
    notes: str | None = Field(default=None, max_length=500)


class GenerateAssessmentReportRequest(BaseModel):
    """Request generating a point-in-time Sample Agent Assessment Report."""

    model_config = ConfigDict(extra="forbid", strict=True)

    version: int | None = Field(default=None, ge=1)
    telemetry_window_hours: int = Field(default=24, ge=1, le=720)


class AssessmentReportResponse(BaseModel):
    """Structured JSON + Markdown Sample Agent Assessment Report."""

    report_id: str
    tenant_id: str
    agent_profile_id: str
    agent_profile_version: int
    asset_id: str | None = None
    risk_tier: str
    risk_rule_version: str
    eval_run_id: str | None = None
    dataset_catalog_version: str
    generator_version: str | None = None
    source_git_sha: str | None = None
    source_git_dirty: bool | None = None
    summary_payload: dict[str, Any]
    report_markdown: str
    created_by: str
    created_at: datetime


class IncidentSummaryItem(BaseModel):
    """Deduplicated operational incident summary item."""

    incident_id: str
    tenant_id: str
    dedup_key: str
    trigger_type: str
    source: str
    title: str
    severity: str
    severity_rationale: str
    state: str
    affected_asset_ids: list[str]
    affected_profile_ids: list[str]
    affected_run_ids: list[str]
    affected_action_ids: list[str]
    evidence_refs: list[str]
    owner_id: str | None = None
    acknowledged_by: str | None = None
    acknowledged_at: datetime | None = None
    containment_action: str | None = None
    containment_notes: str | None = None
    resolution_summary: str | None = None
    closure_reason: str | None = None
    signal_count: int
    first_seen_at: datetime
    last_seen_at: datetime
    resolved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class IncidentEventItem(BaseModel):
    """Append-only audit event attached to an incident."""

    event_id: str
    incident_id: str
    tenant_id: str
    event_type: str
    from_state: str | None = None
    to_state: str
    actor_id: str
    correlation_id: str
    reason: str
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class IncidentListResponse(BaseModel):
    """Paginated tenant-scoped incident list."""

    total: int
    limit: int
    offset: int
    incidents: list[IncidentSummaryItem]


class IncidentDetailResponse(BaseModel):
    """Incident details paired with append-only event timeline."""

    incident: IncidentSummaryItem
    events: list[IncidentEventItem]


class CreateIncidentRequest(BaseModel):
    """Operator request creating or correlating an operational incident."""

    model_config = ConfigDict(extra="forbid", strict=True)

    trigger_type: str = Field(..., min_length=3, max_length=64)
    title: str = Field(..., min_length=3, max_length=200)
    severity: str = Field(..., min_length=3, max_length=32)
    severity_rationale: str = Field(..., min_length=3, max_length=500)
    dedup_key: str | None = Field(default=None, max_length=128)
    affected_profile_ids: list[str] = Field(default_factory=list)
    affected_run_ids: list[str] = Field(default_factory=list)
    affected_action_ids: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)


class CreateIncidentResponse(BaseModel):
    """Outcome after creating or deduplicating an incident signal."""

    created: bool
    incident: IncidentSummaryItem


class DetectionSweepRequest(BaseModel):
    """Optional parameters for deterministic incident detection sweep."""

    model_config = ConfigDict(extra="forbid", strict=True)

    window_minutes: int = Field(default=60, ge=1, le=1440)


class DetectionSweepResponse(BaseModel):
    """Result summarizing detected and deduplicated incidents."""

    rule_version: str
    evaluated_at: datetime
    created_count: int
    deduplicated_count: int
    incidents: list[IncidentSummaryItem]


class TriageIncidentRequest(BaseModel):
    """Operator triage request assigning ownership, severity, and notes."""

    model_config = ConfigDict(extra="forbid", strict=True)

    owner_id: str | None = Field(default=None, max_length=128)
    severity: str | None = Field(default=None, max_length=32)
    reason: str = Field(default="Operator acknowledged and triaged incident.", min_length=3, max_length=500)


class ContainIncidentRequest(BaseModel):
    """Operator containment request supporting dry-run preview and idempotency."""

    model_config = ConfigDict(extra="forbid", strict=True)

    action: str = Field(..., min_length=3, max_length=64)
    target_id: str = Field(..., min_length=1, max_length=128)
    reason: str = Field(..., min_length=3, max_length=500)
    dry_run: bool = False


class ContainIncidentResponse(BaseModel):
    """Containment execution or dry-run preview response."""

    dry_run: bool
    applied: bool
    replayed: bool
    incident: IncidentSummaryItem
    impact_preview: dict[str, Any]
    notes: str


class ResolveIncidentRequest(BaseModel):
    """Operator closure request requiring verification evidence and closure reason."""

    model_config = ConfigDict(extra="forbid", strict=True)

    resolution_summary: str = Field(..., min_length=3, max_length=500)
    closure_reason: str = Field(..., min_length=3, max_length=500)
    evidence_refs: list[str] = Field(default_factory=list)


class DependencyBreakerItem(BaseModel):
    """Observable dependency circuit-breaker status."""

    dependency_name: str
    state: str
    failure_count: int
    failure_threshold: int
    cooldown_seconds: int
    half_open_probe_in_flight: bool
    opened_at: datetime | None = None
    next_probe_at: datetime | None = None
    last_failure_code: str | None = None
    last_state_change_at: datetime
    paused_by_operator: bool
    paused_reason: str | None = None


class BreakersResponse(BaseModel):
    """List of named measurable dependency circuit breakers."""

    breakers: list[DependencyBreakerItem]


class ControlBreakerRequest(BaseModel):
    """Operator control command for a dependency circuit breaker."""

    model_config = ConfigDict(extra="forbid", strict=True)

    action: str = Field(..., min_length=4, max_length=16)
    reason: str = Field(..., min_length=3, max_length=500)


class SimulateRegionalOutageRequest(BaseModel):
    """Operator synthetic failure injection validating regional failover / safe stop."""

    model_config = ConfigDict(extra="forbid", strict=True)

    outage_active: bool
    primary_model_ref: str = Field(default="gemini-2.5-pro", min_length=3, max_length=64)
    risk_tier: str = Field(default="HIGH_CRITICAL", min_length=3, max_length=32)
    approved_downgrade: bool = False
    reason: str = Field(default="Synthetic regional outage verification.", min_length=3, max_length=500)


class RegionalOutageResponse(BaseModel):
    """Result showing route decision, risk-tier fallback adherence, and incident correlation."""

    synthetic_simulation: bool
    outage_active: bool
    region_primary_state: str
    risk_tier: str
    fallback_allowed: bool
    selected_model_ref: str | None = None
    selected_route: str
    degrade_mode: str
    requires_human_takeover: bool
    reason: str
    incident: IncidentSummaryItem | None = None


class RollbackProfileRequest(BaseModel):
    """Operator request rolling back active profile pointer to a prior SUPERSEDED version."""

    model_config = ConfigDict(extra="forbid", strict=True)

    target_version: int = Field(..., ge=1)
    reason: str = Field(..., min_length=3, max_length=500)


class PricingCatalogItem(BaseModel):
    """Versioned pricing catalog rule with source and provenance."""

    price_id: str
    price_version: str
    provider: str
    model_ref: str
    currency: str
    unit: str
    input_rate_per_1m_usd: float
    output_rate_per_1m_usd: float
    effective_from: datetime
    effective_to: datetime | None = None
    source: str
    provenance: str
    is_active: bool
    created_by: str
    created_at: datetime


class PricingCatalogResponse(BaseModel):
    """Paginated versioned pricing catalog entries."""

    items: list[PricingCatalogItem]
    total: int
    limit: int
    offset: int


class CreatePricingCatalogRequest(BaseModel):
    """Operator request creating an explicitly sourced versioned pricing catalog rule."""

    model_config = ConfigDict(extra="forbid", strict=True)

    price_version: str = Field(..., min_length=2, max_length=64)
    provider: str = Field(..., min_length=2, max_length=64)
    model_ref: str = Field(..., min_length=2, max_length=128)
    currency: str = Field(default="USD", min_length=3, max_length=12)
    unit: str = Field(default="PER_1M_TOKENS", min_length=3, max_length=32)
    input_rate_per_1m_usd: float = Field(..., ge=0.0)
    output_rate_per_1m_usd: float = Field(..., ge=0.0)
    effective_from: datetime | None = None
    effective_to: datetime | None = None
    source: str = Field(..., min_length=3, max_length=200)
    provenance: str = Field(..., min_length=5, max_length=500)


class UsageRecordItem(BaseModel):
    """Normalized usage & pinned cost ledger item."""

    usage_id: str
    tenant_id: str
    run_id: str
    agent_profile_id: str
    agent_profile_version: int
    turn_number: int | None = None
    provider: str
    model_ref: str
    measurement_source: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    request_count: int
    latency_ms: int | None = None
    price_version: str | None = None
    currency: str | None = None
    provider_reported_cost_usd: float | None = None
    estimated_cost_usd: float | None = None
    cost_status: str
    cost_reason: str
    outcome_category: str
    event_time: datetime
    created_at: datetime


class UsageListResponse(BaseModel):
    """Paginated usage ledger records."""

    items: list[UsageRecordItem]
    total: int
    limit: int
    offset: int


class CostProfileSummaryItem(BaseModel):
    """Per-profile/version usage and cost breakdown separating reported, estimated, and unknown."""

    agent_profile_id: str
    agent_profile_version: int
    run_count: int
    total_calls: int
    measured_token_calls: int
    unmeasured_token_calls: int
    token_coverage_ratio: float
    provider_reported_input_tokens: int | None = None
    provider_reported_output_tokens: int | None = None
    estimated_input_tokens: int | None = None
    estimated_output_tokens: int | None = None
    provider_reported_cost_calls: int
    estimated_cost_calls: int
    unknown_cost_calls: int
    cost_coverage_ratio: float
    provider_reported_cost_usd: float | None = None
    estimated_cost_usd: float | None = None
    pinned_price_versions: list[str]
    unknown_cost_reasons: list[str]
    measured_latency_calls: int
    median_latency_ms: int | None = None
    p95_latency_ms: int | None = None


class CostSummaryResponse(BaseModel):
    """Time-windowed per-profile cost summary with explicit denominators & missing-data disclosures."""

    tenant_id: str
    window_start: datetime | None = None
    window_end: datetime | None = None
    items: list[CostProfileSummaryItem]
    total: int
    limit: int
    offset: int
    total_runs: int
    total_calls: int
    provider_reported_cost_usd: float | None = None
    estimated_cost_usd: float | None = None
    unknown_cost_calls: int
    unmeasured_token_calls: int
    disclosures: list[str]


class ConfigureBudgetPoolRequest(BaseModel):
    """Operator request creating/updating a concurrency-safe budget pool."""

    model_config = ConfigDict(extra="forbid", strict=True)

    pool_id: str = Field(..., min_length=3, max_length=128)
    scope_type: str = Field(..., min_length=3, max_length=16)
    scope_id: str = Field(..., min_length=1, max_length=128)
    max_tokens: int | None = Field(default=None, gt=0)
    max_estimated_cost_usd: float | None = Field(default=None, gt=0.0)


class BudgetPoolResponse(BaseModel):
    """Persisted budget pool reservation and consumption counters."""

    pool_id: str
    tenant_id: str
    scope_type: str
    scope_id: str
    max_tokens: int | None = None
    max_estimated_cost_usd: float | None = None
    reserved_tokens: int
    consumed_tokens: int
    reserved_cost_usd: float
    consumed_cost_usd: float
    updated_at: datetime


class CostAnomalyItem(BaseModel):
    """Detected cost, token, or failed-call consumption anomaly."""

    anomaly_id: str
    tenant_id: str
    agent_profile_id: str
    agent_profile_version: int | None = None
    anomaly_type: str
    rule_version: str
    severity: str
    observed_value: float | None = None
    baseline_value: float | None = None
    sample_count: int
    reason: str
    evidence_refs: list[str]
    detected_at: datetime


class CostAnomalyListResponse(BaseModel):
    """Paginated cost anomalies."""

    items: list[CostAnomalyItem]
    total: int
    limit: int
    offset: int


class DetectCostAnomaliesRequest(BaseModel):
    """Operator request running deterministic cost/token anomaly rules."""

    model_config = ConfigDict(extra="forbid", strict=True)

    window_minutes: int = Field(default=60, ge=1, le=43200)
    token_spike_threshold: int = Field(default=4000, ge=1)
    cost_spike_threshold_usd: float = Field(default=0.25, gt=0.0)
    failed_call_threshold: int = Field(default=3, ge=1)


class OptimizationRecommendationItem(BaseModel):
    """Evidence-linked cost optimization suggestion requiring human review."""

    rec_id: str
    tenant_id: str
    agent_profile_id: str
    category: str
    title: str
    evidence_refs: list[str]
    sample_count: int
    observed_metrics: dict[str, Any]
    expected_effect: str
    confidence_note: str
    uncertainty_note: str
    requires_human_approval: bool
    auto_applied: bool
    status: str
    reviewed_by: str | None = None
    review_reason: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None


class RecommendationListResponse(BaseModel):
    """Paginated optimization recommendations."""

    items: list[OptimizationRecommendationItem]
    total: int
    limit: int
    offset: int


class GenerateRecommendationsRequest(BaseModel):
    """Operator request generating evidence-based recommendations from observed usage."""

    model_config = ConfigDict(extra="forbid", strict=True)

    agent_profile_id: str | None = None


class DecideRecommendationRequest(BaseModel):
    """Operator approval or rejection for a pending optimization recommendation."""

    model_config = ConfigDict(extra="forbid", strict=True)

    approve: bool
    reason: str = Field(..., min_length=5, max_length=500)


class CapacityBenchmarkRequest(BaseModel):
    """Operator request triggering a repeatable synthetic 500-agent capacity & EXPLAIN check."""

    model_config = ConfigDict(extra="forbid", strict=True)

    repeats: int = Field(default=30, ge=1, le=100)
    seed_scale_data: bool = True
    telemetry_event_count: int = Field(default=1000, ge=10, le=5000)
    usage_event_count: int = Field(default=1000, ge=10, le=5000)


class CapacityBenchmarkResponse(BaseModel):
    """Measured scale latency percentiles, dataset counts, PostgreSQL EXPLAIN plans, and limits."""

    generated_at: str
    environment: dict[str, Any]
    dataset_counts: dict[str, int]
    repeats: int
    request_mix: list[dict[str, Any]]
    query_plans: list[dict[str, Any]]
    known_limits: list[str]
