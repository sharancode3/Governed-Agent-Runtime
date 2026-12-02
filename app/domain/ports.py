"""Typed domain ports preserving strict dependency inversion."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from app.domain.entities import (
    Action,
    ActionResolution,
    AgentAssessmentReportRecord,
    AgentRegistration,
    Approval,
    AuditEvent,
    AuthorizationDecision,
    BudgetPool,
    BudgetReservation,
    CanonicalAction,
    CostAnomaly,
    DependencyBreakerStatus,
    ExecutionAuthorization,
    Incident,
    IncidentEvent,
    InventoryAsset,
    InventoryLifecycleEvent,
    ModelTurnResult,
    OnlineEvalSample,
    OptimizationRecommendation,
    PolicyInput,
    PricingCatalogEntry,
    PrincipalContext,
    ProfileLifecycleEvent,
    Run,
    RunFeedback,
    TelemetryRecord,
    ToolExecution,
    UsageRecord,
)
from app.domain.states import (
    ActionState,
    ApprovalState,
    BusinessCriticality,
    HumanReviewDecision,
    IncidentSeverity,
    IncidentState,
    InventoryLifecycleState,
    OnlineSampleStatus,
    RiskTier,
    RunState,
    TelemetryOutcomeCategory,
)


class AgentRegistryPort(Protocol):
    """Server-owned catalog and capability lookup port."""

    def list_accessible_profiles(self, principal: PrincipalContext) -> list[AgentRegistration]:
        """List enabled profiles visible to the authenticated principal."""

    def get_profile(
        self,
        profile_id: str,
        version: int | None = None,
    ) -> AgentRegistration | None:
        """Fetch an immutable profile version (or latest active if version is omitted)."""

    def resolve_for_run(self, principal: PrincipalContext, profile_id: str) -> AgentRegistration:
        """Validate caller access/enabled status and return the pinned immutable profile version."""


class PolicyDecisionPort(Protocol):
    """Deterministic policy decision point (PDP) interface."""

    def evaluate(
        self,
        *,
        action_id: str,
        input_digest: str,
        policy_input: PolicyInput,
    ) -> AuthorizationDecision:
        """Evaluate canonical policy input and return a structured decision or fail closed."""


class ToolAdapterPort(Protocol):
    """Scoped downstream adapter boundary invoked only by the authorized Executor."""

    def execute(
        self,
        *,
        authorization: ExecutionAuthorization,
        action: CanonicalAction,
        principal: PrincipalContext,
        downstream_idempotency_key: str,
        attempt_sequence: int,
    ) -> ToolExecution:
        """Execute an authorized action and classify succeeded/definitive-failure/unknown outcomes."""

    def reconcile(
        self,
        *,
        action_id: str,
        downstream_idempotency_key: str,
    ) -> ToolExecution | None:
        """Query downstream state by stable idempotency key without performing a blind write retry."""


class ModelAdapterPort(Protocol):
    """Provider-neutral reasoning adapter returning untrusted typed candidates."""

    def propose_next(
        self,
        *,
        run: Run,
        history_summary: tuple[str, ...],
        allowed_tools: tuple[str, ...],
    ) -> ModelTurnResult:
        """Request untrusted action proposals; never invoke tool adapters directly."""


class PersistencePort(Protocol):
    """Durable state and append-only audit port (implemented in Phase 4)."""

    def save_run(self, run: Run) -> None: ...
    def get_run(self, run_id: str) -> Run | None: ...
    def save_action(self, action: Action) -> None: ...
    def get_action(self, action_id: str) -> Action | None: ...
    def save_decision(self, decision: AuthorizationDecision) -> None: ...
    def save_approval(self, approval: Approval) -> None: ...
    def get_approval(self, approval_id: str) -> Approval | None: ...
    def save_tool_execution(self, execution: ToolExecution) -> None: ...
    def append_audit_event(self, event: AuditEvent) -> None: ...


class TelemetryPort(Protocol):
    """Redacted observability event sink."""

    def record_event(self, event: AuditEvent) -> None: ...


class WorkflowStorePort(PersistencePort, Protocol):
    """Extended persistence contract for API queries, concurrency-safe approvals, and cancellation."""

    def upsert_principal(self, principal: PrincipalContext) -> None: ...

    def get_principal(self, principal_id: str) -> PrincipalContext | None: ...

    def create_run_idempotent(self, *, run: Run, request_hash: str) -> tuple[Run, bool]: ...

    def list_actions_for_run(self, run_id: str) -> list[Action]: ...

    def list_audit_events_paginated(
        self,
        run_id: str,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AuditEvent], int]: ...

    def list_runs_scoped(
        self,
        *,
        tenant_id: str,
        principal_id: str | None = None,
        state: RunState | None = None,
        agent_profile_id: str | None = None,
        created_after: datetime | None = None,
        created_before: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Run], int]: ...

    def list_approvals_scoped(
        self,
        *,
        tenant_id: str,
        status: ApprovalState | None = ApprovalState.PENDING,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[tuple[Approval, Action, AuthorizationDecision | None]], int]: ...

    def get_approval_with_context(
        self, approval_id: str
    ) -> tuple[Approval, Action, Run, AuthorizationDecision | None] | None: ...

    def decide_approval_atomically(
        self,
        *,
        approval_id: str,
        decision: ApprovalState,
        approver: PrincipalContext,
        comment: str | None,
        build_version: str,
        now: datetime,
    ) -> tuple[Approval, Action, Run, bool, bool]: ...

    def cancel_run_atomically(
        self,
        *,
        run_id: str,
        actor: PrincipalContext,
        reason: str,
        build_version: str,
        now: datetime,
    ) -> tuple[Run, bool]: ...

    def commit_transition_atomically(
        self,
        *,
        run: Run,
        action: Action | None = None,
        decision: AuthorizationDecision | None = None,
        approval: Approval | None = None,
        execution: ToolExecution | None = None,
        event: AuditEvent | None = None,
    ) -> None: ...

    def reserve_model_turn_atomically(
        self,
        *,
        run_id: str,
        build_version: str,
        now: datetime,
    ) -> tuple[Run, bool]: ...

    def reserve_action_proposal_atomically(
        self,
        *,
        run_id: str,
        build_version: str,
        now: datetime,
    ) -> tuple[Run, bool]: ...

    def list_tool_executions(self, action_id: str) -> list[ToolExecution]: ...

    def list_stale_pending_approvals(
        self, *, now: datetime
    ) -> list[tuple[Approval, Action, Run]]: ...

    def list_recoverable_actions(
        self,
    ) -> list[tuple[Action, Run, Approval | None]]: ...

    def expire_approval_if_pending(
        self,
        *,
        approval_id: str,
        build_version: str,
        now: datetime,
    ) -> bool: ...


class ProfileLifecycleStorePort(Protocol):
    """P1 storage operations for profile version drafting, gated activation, and revocation."""

    def list_profile_versions(self, profile_id: str) -> list[AgentRegistration]: ...

    def list_all_profile_versions(self) -> list[AgentRegistration]: ...

    def create_draft_profile_version(
        self,
        *,
        profile_id: str,
        owner_id: str,
        capabilities: frozenset[str],
        allowed_roles: frozenset[str],
        model_ref: str,
        policy_bundle_ref: str,
        max_model_turns: int,
        max_action_proposals: int,
        created_at: datetime,
        event: ProfileLifecycleEvent,
    ) -> AgentRegistration: ...

    def activate_profile_version(
        self,
        *,
        profile_id: str,
        version: int,
        actor_id: str,
        eval_run_id: str,
        activated_at: datetime,
        event: ProfileLifecycleEvent,
    ) -> AgentRegistration: ...

    def append_profile_lifecycle_event(self, event: ProfileLifecycleEvent) -> None: ...

    def list_profile_lifecycle_events(self, profile_id: str) -> list[ProfileLifecycleEvent]: ...

    def revoke_profile_versions(
        self,
        *,
        profile_id: str,
        actor_id: str,
        reason: str,
        revoked_at: datetime,
        correlation_id: str,
        eval_run_id: str | None = None,
    ) -> tuple[list[AgentRegistration], ProfileLifecycleEvent]: ...

    def rollback_profile_version(
        self,
        *,
        profile_id: str,
        target_version: int,
        actor_id: str,
        eval_run_id: str,
        rolled_back_at: datetime,
        event: ProfileLifecycleEvent,
    ) -> AgentRegistration: ...


class ActionResolutionStorePort(Protocol):
    """P1 operator inspection, reconciliation, and manual resolution persistence operations."""

    def list_non_terminal_runs_for_profile(self, profile_id: str) -> list[Run]: ...

    def list_actions_by_states(
        self,
        *,
        tenant_id: str,
        states: tuple[ActionState, ...],
        limit: int = 50,
    ) -> list[tuple[Action, Run]]: ...

    def get_action_resolution(self, action_id: str) -> ActionResolution | None: ...

    def record_manual_resolution_atomically(
        self,
        *,
        resolution: ActionResolution,
        action: Action,
        run: Run,
        event: AuditEvent,
    ) -> None: ...

    def build_operational_scorecard_rows(
        self,
        *,
        tenant_id: str,
        agent_profile_id: str | None = None,
    ) -> list[dict[str, object]]: ...


class InventoryStorePort(Protocol):
    """Phase 01 persistence contract for synthetic fleet inventory and risk classification."""

    def seed_inventory_assets(
        self,
        assets: list[InventoryAsset],
        *,
        actor_id: str,
        correlation_id: str,
    ) -> int: ...

    def get_inventory_asset(self, asset_id: str) -> InventoryAsset | None: ...

    def list_inventory_assets(
        self,
        *,
        tenant_id: str,
        lifecycle_state: InventoryLifecycleState | None = None,
        risk_tier: RiskTier | None = None,
        domain: str | None = None,
        provider: str | None = None,
        framework: str | None = None,
        environment: str | None = None,
        business_criticality: BusinessCriticality | None = None,
        requires_manual_review: bool | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[InventoryAsset], int]: ...

    def summarize_inventory(self, *, tenant_id: str) -> dict[str, object]: ...

    def upsert_inventory_asset(
        self,
        asset: InventoryAsset,
        *,
        event: InventoryLifecycleEvent,
    ) -> None: ...

    def list_inventory_events(self, asset_id: str) -> list[InventoryLifecycleEvent]: ...


class TelemetryStorePort(Protocol):
    """Phase 02 persistence contract for redacted OTel-aligned records and user feedback."""

    def save_telemetry_record(self, record: TelemetryRecord) -> None: ...

    def list_telemetry_records(
        self,
        *,
        tenant_id: str,
        run_id: str | None = None,
        action_id: str | None = None,
        correlation_id: str | None = None,
        category: str | None = None,
        outcome_category: TelemetryOutcomeCategory | None = None,
        agent_profile_id: str | None = None,
        created_after: datetime | None = None,
        created_before: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[TelemetryRecord], int]: ...

    def summarize_telemetry(
        self,
        *,
        tenant_id: str,
        agent_profile_id: str | None = None,
        created_after: datetime | None = None,
        created_before: datetime | None = None,
    ) -> dict[str, object]: ...

    def save_run_feedback(self, feedback: RunFeedback) -> None: ...

    def list_run_feedback(self, *, run_id: str, tenant_id: str) -> list[RunFeedback]: ...


class EvaluationAssuranceStorePort(Protocol):
    """Phase 03 persistence contract for separated online eval samples and assessment reports."""

    def save_online_sample(self, sample: OnlineEvalSample) -> None: ...

    def get_online_sample(self, sample_id: str) -> OnlineEvalSample | None: ...

    def list_online_samples(
        self,
        *,
        tenant_id: str,
        agent_profile_id: str | None = None,
        risk_tier: str | None = None,
        human_review_status: HumanReviewDecision | None = None,
        human_review_required: bool | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[OnlineEvalSample], int]: ...

    def update_online_sample_review(
        self,
        *,
        sample_id: str,
        decision: HumanReviewDecision,
        reviewer_id: str,
        notes: str | None,
        reviewed_at: datetime,
        next_status: OnlineSampleStatus,
    ) -> OnlineEvalSample: ...

    def save_assessment_report(self, report: AgentAssessmentReportRecord) -> None: ...

    def list_assessment_reports(
        self,
        *,
        tenant_id: str,
        agent_profile_id: str | None = None,
        limit: int = 20,
    ) -> list[AgentAssessmentReportRecord]: ...

    def get_assessment_report(self, report_id: str) -> AgentAssessmentReportRecord | None: ...


class IncidentAndResilienceStorePort(Protocol):
    """Phase 04 persistence contract for incidents, breakers, suspensions, and containment idempotency."""

    def upsert_or_dedup_incident(
        self,
        *,
        incident: Incident,
        event: IncidentEvent,
    ) -> tuple[Incident, bool]: ...

    def get_incident(self, incident_id: str) -> Incident | None: ...

    def list_incidents(
        self,
        *,
        tenant_id: str,
        state: IncidentState | None = None,
        severity: IncidentSeverity | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Incident], int]: ...

    def list_incident_events(self, incident_id: str) -> list[IncidentEvent]: ...

    def update_incident_state(
        self,
        *,
        incident: Incident,
        event: IncidentEvent,
    ) -> Incident: ...

    def get_breaker(self, dependency_name: str) -> DependencyBreakerStatus | None: ...

    def save_breaker(self, status: DependencyBreakerStatus) -> None: ...

    def list_breakers(self) -> list[DependencyBreakerStatus]: ...

    def set_profile_suspended(
        self,
        *,
        profile_id: str,
        suspended: bool,
        actor_id: str,
        reason: str,
        incident_id: str | None,
        now: datetime,
    ) -> None: ...

    def is_profile_suspended(self, profile_id: str) -> bool: ...

    def get_containment_idempotency(
        self,
        *,
        incident_id: str,
        idempotency_key: str,
    ) -> tuple[str, dict[str, object]] | None: ...

    def save_containment_idempotency(
        self,
        *,
        incident_id: str,
        idempotency_key: str,
        request_hash: str,
        response_payload: dict[str, object],
        created_at: datetime,
    ) -> None: ...


class DependencyBreakerPort(Protocol):
    """Port for bounded dependency circuit breakers keeping recovery decoupled from agents/policy."""

    def before_call(
        self,
        dependency_name: str,
        *,
        now: datetime | None = None,
    ) -> tuple[bool, bool, DependencyBreakerStatus]: ...

    def record_success(
        self,
        dependency_name: str,
        *,
        now: datetime | None = None,
    ) -> DependencyBreakerStatus: ...

    def record_failure(
        self,
        dependency_name: str,
        *,
        error_code: str,
        now: datetime | None = None,
    ) -> DependencyBreakerStatus: ...


class CostAndCapacityStorePort(Protocol):
    """Phase 05 persistence contract for usage ledger, pricing catalog, pool budgets, anomalies & recs."""

    def save_pricing_entry(self, entry: PricingCatalogEntry) -> PricingCatalogEntry: ...

    def list_pricing_entries(
        self,
        *,
        provider: str | None = None,
        model_ref: str | None = None,
        active_only: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[PricingCatalogEntry], int]: ...

    def resolve_matching_price(
        self,
        *,
        provider: str,
        model_ref: str,
        at_time: datetime,
        price_version: str | None = None,
    ) -> PricingCatalogEntry | None: ...

    def save_usage_record(self, record: UsageRecord) -> UsageRecord: ...

    def list_usage_records(
        self,
        *,
        tenant_id: str,
        agent_profile_id: str | None = None,
        run_id: str | None = None,
        measurement_source: str | None = None,
        cost_status: str | None = None,
        created_after: datetime | None = None,
        created_before: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[UsageRecord], int]: ...

    def upsert_budget_pool(
        self,
        *,
        pool_id: str,
        tenant_id: str,
        scope_type: str,
        scope_id: str,
        max_tokens: int | None,
        max_estimated_cost_usd: float | None,
        now: datetime,
    ) -> BudgetPool: ...

    def get_budget_pool(self, pool_id: str) -> BudgetPool | None: ...

    def reserve_pool_budget_atomically(
        self,
        *,
        pool_id: str,
        run_id: str,
        tokens_requested: int,
        cost_requested_usd: float,
        reservation_id: str,
        now: datetime,
    ) -> tuple[BudgetPool, BudgetReservation | None, bool, str]: ...

    def settle_pool_budget_atomically(
        self,
        *,
        reservation_id: str,
        actual_tokens: int,
        actual_cost_usd: float,
        refund: bool,
        now: datetime,
    ) -> tuple[BudgetPool, BudgetReservation]: ...

    def save_cost_anomaly(self, anomaly: CostAnomaly) -> CostAnomaly: ...

    def list_cost_anomalies(
        self,
        *,
        tenant_id: str,
        agent_profile_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[CostAnomaly], int]: ...

    def save_recommendation(
        self, rec: OptimizationRecommendation
    ) -> OptimizationRecommendation: ...

    def get_recommendation(self, rec_id: str) -> OptimizationRecommendation | None: ...

    def update_recommendation_decision(
        self,
        *,
        rec_id: str,
        status: str,
        reviewed_by: str,
        review_reason: str,
        reviewed_at: datetime,
    ) -> OptimizationRecommendation: ...

    def list_recommendations(
        self,
        *,
        tenant_id: str,
        agent_profile_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[OptimizationRecommendation], int]: ...
