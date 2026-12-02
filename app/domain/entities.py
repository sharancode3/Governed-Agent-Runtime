"""Pure domain entities and invariant enforcement for Governed Agent Runtime (GAR)."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from types import MappingProxyType
from typing import Any

from app.domain.states import (
    TERMINAL_RUN_STATES,
    ActionState,
    ApprovalState,
    BreakerState,
    BusinessCriticality,
    DataSensitivity,
    DecisionOutcome,
    DecisionSource,
    DeploymentStatus,
    DomainViolationError,
    ErrorCode,
    ExternalExposure,
    FeedbackRating,
    GuardrailPostureStatus,
    HumanReviewDecision,
    IncidentSeverity,
    IncidentState,
    IncidentTriggerType,
    InventoryLifecycleState,
    ManualResolutionOutcome,
    OnlineSampleStatus,
    PermissionBreadth,
    ProfileLifecycleState,
    RiskTier,
    RunState,
    SideEffectImpact,
    TelemetryOutcomeCategory,
    ToolResultClass,
    validate_action_transition,
    validate_approval_transition,
    validate_inventory_transition,
    validate_run_transition,
)


def _require_non_empty(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise DomainViolationError(
            ErrorCode.VALIDATION_ERROR,
            f"{field_name} must be a non-empty string.",
        )
    return value.strip()


def _require_positive_int(value: int, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise DomainViolationError(
            ErrorCode.VALIDATION_ERROR,
            f"{field_name} must be a positive integer.",
        )
    return value


def _require_non_negative_int(value: int, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise DomainViolationError(
            ErrorCode.VALIDATION_ERROR,
            f"{field_name} must be a non-negative integer.",
        )
    return value


def _require_utc_datetime(value: datetime, field_name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise DomainViolationError(
            ErrorCode.VALIDATION_ERROR,
            f"{field_name} must be a timezone-aware datetime.",
        )
    return value.astimezone(timezone.utc)


def _freeze_value(value: Any, path: str) -> Any:
    if isinstance(value, float):
        raise DomainViolationError(
            ErrorCode.VALIDATION_ERROR,
            f"Floating-point values are forbidden in canonical payload at '{path}'; use integer minor units.",
        )
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, Mapping):
        frozen_dict: dict[str, Any] = {}
        for k, v in sorted(value.items(), key=lambda item: str(item[0])):
            if not isinstance(k, str) or not k.strip():
                raise DomainViolationError(
                    ErrorCode.VALIDATION_ERROR,
                    f"Mapping key at '{path}' must be a non-empty string.",
                )
            frozen_dict[k] = _freeze_value(v, f"{path}.{k}")
        return MappingProxyType(frozen_dict)
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_value(item, f"{path}[]") for item in value)
    raise DomainViolationError(
        ErrorCode.VALIDATION_ERROR,
        f"Unsupported canonical value type '{type(value).__name__}' at '{path}'.",
    )


def _to_json_native(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(k): _to_json_native(v) for k, v in sorted(value.items())}
    if isinstance(value, tuple):
        return [_to_json_native(v) for v in value]
    return value


def canonical_sha256(payload: Mapping[str, Any]) -> str:
    """Compute a deterministic lowercase SHA-256 hex digest over canonical JSON data."""
    encoded = json.dumps(
        _to_json_native(payload),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True)
class PrincipalContext:
    """Server-derived identity context. Never populated from untrusted model output."""

    principal_id: str
    roles: frozenset[str]
    tenant_id: str
    auth_method: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "principal_id", _require_non_empty(self.principal_id, "principal_id"))
        object.__setattr__(self, "tenant_id", _require_non_empty(self.tenant_id, "tenant_id"))
        object.__setattr__(self, "auth_method", _require_non_empty(self.auth_method, "auth_method"))
        if not self.roles:
            raise DomainViolationError(ErrorCode.VALIDATION_ERROR, "roles must not be empty.")
        normalized_roles = frozenset(_require_non_empty(role, "role") for role in self.roles)
        object.__setattr__(self, "roles", normalized_roles)


@dataclass(frozen=True)
class RunBudget:
    """Positive P0 limits (turns/proposals) plus optional Phase 05 measurable token/time/cost caps."""

    max_model_turns: int
    max_action_proposals: int
    max_total_tokens: int | None = None
    max_elapsed_seconds: int | None = None
    max_estimated_cost_usd: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "max_model_turns",
            _require_positive_int(self.max_model_turns, "max_model_turns"),
        )
        object.__setattr__(
            self,
            "max_action_proposals",
            _require_positive_int(self.max_action_proposals, "max_action_proposals"),
        )
        if self.max_total_tokens is not None:
            object.__setattr__(
                self,
                "max_total_tokens",
                _require_positive_int(self.max_total_tokens, "max_total_tokens"),
            )
        if self.max_elapsed_seconds is not None:
            object.__setattr__(
                self,
                "max_elapsed_seconds",
                _require_positive_int(self.max_elapsed_seconds, "max_elapsed_seconds"),
            )
        if self.max_estimated_cost_usd is not None:
            if (
                isinstance(self.max_estimated_cost_usd, bool)
                or not isinstance(self.max_estimated_cost_usd, (int, float))
                or float(self.max_estimated_cost_usd) <= 0.0
            ):
                raise DomainViolationError(
                    ErrorCode.VALIDATION_ERROR,
                    "max_estimated_cost_usd must be a positive number.",
                )
            object.__setattr__(self, "max_estimated_cost_usd", float(self.max_estimated_cost_usd))


@dataclass(frozen=True)
class AgentRegistration:
    """Immutable server-owned versioned agent profile definition."""

    profile_id: str
    profile_version: int
    owner_id: str
    enabled: bool
    capabilities: frozenset[str]
    model_ref: str
    policy_bundle_ref: str
    budget: RunBudget
    allowed_roles: frozenset[str]
    created_at: datetime
    lifecycle_state: ProfileLifecycleState = ProfileLifecycleState.ACTIVE
    is_active: bool = True
    activated_by: str | None = None
    activated_at: datetime | None = None
    activation_eval_run_id: str | None = None
    revoked_by: str | None = None
    revoked_at: datetime | None = None
    revocation_reason: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "profile_id", _require_non_empty(self.profile_id, "profile_id"))
        object.__setattr__(
            self,
            "profile_version",
            _require_positive_int(self.profile_version, "profile_version"),
        )
        object.__setattr__(self, "owner_id", _require_non_empty(self.owner_id, "owner_id"))
        if not isinstance(self.enabled, bool):
            raise DomainViolationError(ErrorCode.VALIDATION_ERROR, "enabled must be a boolean.")
        object.__setattr__(self, "model_ref", _require_non_empty(self.model_ref, "model_ref"))
        object.__setattr__(
            self,
            "policy_bundle_ref",
            _require_non_empty(self.policy_bundle_ref, "policy_bundle_ref"),
        )
        object.__setattr__(self, "created_at", _require_utc_datetime(self.created_at, "created_at"))
        cleaned_caps: set[str] = set()
        for cap in self.capabilities:
            cleaned = _require_non_empty(cap, "capability")
            if "*" in cleaned:
                raise DomainViolationError(
                    ErrorCode.VALIDATION_ERROR,
                    f"Wildcard capabilities are forbidden: '{cleaned}'.",
                )
            cleaned_caps.add(cleaned)
        object.__setattr__(self, "capabilities", frozenset(cleaned_caps))
        cleaned_roles = frozenset(_require_non_empty(role, "allowed_role") for role in self.allowed_roles)
        if not cleaned_roles:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "allowed_roles must contain at least one authorized role.",
            )
        object.__setattr__(self, "allowed_roles", cleaned_roles)

    def has_capability(self, operation_id: str) -> bool:
        """Return True iff the exact operation identifier is explicitly registered."""
        return operation_id in self.capabilities


@dataclass(frozen=True)
class CanonicalAction:
    """Normalized representation of a proposed tool invocation without floats."""

    tool: str
    target: Mapping[str, Any]
    arguments: Mapping[str, Any]
    resource_version: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "tool", _require_non_empty(self.tool, "tool"))
        object.__setattr__(self, "target", _freeze_value(self.target, "target"))
        object.__setattr__(self, "arguments", _freeze_value(self.arguments, "arguments"))
        if self.resource_version is not None:
            object.__setattr__(
                self,
                "resource_version",
                _require_non_empty(self.resource_version, "resource_version"),
            )

    def compute_digest(
        self,
        *,
        action_id: str,
        principal_id: str,
        tenant_id: str,
        agent_profile_id: str,
        agent_profile_version: int,
    ) -> str:
        """Compute canonical action digest covering action identity, scope, tool, target, args, and version."""
        return canonical_sha256(
            {
                "action_id": _require_non_empty(action_id, "action_id"),
                "principal_id": _require_non_empty(principal_id, "principal_id"),
                "tenant_id": _require_non_empty(tenant_id, "tenant_id"),
                "agent_profile_id": _require_non_empty(agent_profile_id, "agent_profile_id"),
                "agent_profile_version": _require_positive_int(
                    agent_profile_version, "agent_profile_version"
                ),
                "tool": self.tool,
                "target": self.target,
                "arguments": self.arguments,
                "resource_version": self.resource_version,
            }
        )


@dataclass(frozen=True)
class AuthorizationDecision:
    """Durable record of either an AGENT_REGISTRY capability gate or an OPA decision."""

    decision_id: str
    action_id: str
    source: DecisionSource
    decision: DecisionOutcome
    reason_code: str
    input_digest: str
    evaluated_at: datetime
    registry_version: int | None = None
    policy_id: str | None = None
    policy_version: str | None = None
    obligations: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "decision_id", _require_non_empty(self.decision_id, "decision_id"))
        object.__setattr__(self, "action_id", _require_non_empty(self.action_id, "action_id"))
        object.__setattr__(self, "reason_code", _require_non_empty(self.reason_code, "reason_code"))
        object.__setattr__(self, "input_digest", _require_non_empty(self.input_digest, "input_digest"))
        object.__setattr__(self, "evaluated_at", _require_utc_datetime(self.evaluated_at, "evaluated_at"))
        cleaned_obligations = tuple(_require_non_empty(item, "obligation") for item in self.obligations)
        object.__setattr__(self, "obligations", cleaned_obligations)

        if self.source == DecisionSource.AGENT_REGISTRY:
            if self.registry_version is None:
                raise DomainViolationError(
                    ErrorCode.VALIDATION_ERROR,
                    "AGENT_REGISTRY decision requires registry_version.",
                )
            _require_positive_int(self.registry_version, "registry_version")
            if self.policy_id is not None or self.policy_version is not None:
                raise DomainViolationError(
                    ErrorCode.VALIDATION_ERROR,
                    "AGENT_REGISTRY decision must not carry OPA policy metadata.",
                )
            if self.decision != DecisionOutcome.DENY or self.reason_code != ErrorCode.CAPABILITY_NOT_REGISTERED.value:
                raise DomainViolationError(
                    ErrorCode.VALIDATION_ERROR,
                    "AGENT_REGISTRY capability miss must be DENY with CAPABILITY_NOT_REGISTERED.",
                )
        elif self.source == DecisionSource.OPA:
            _require_non_empty(self.policy_id or "", "policy_id")
            _require_non_empty(self.policy_version or "", "policy_version")


@dataclass(frozen=True)
class ExecutionAuthorization:
    """PEP-minted authorization token required by the Executor before invoking a tool adapter."""

    authorization_id: str
    action_id: str
    run_id: str
    action_digest: str
    decision_id: str
    authorized_at: datetime
    approval_id: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "authorization_id", _require_non_empty(self.authorization_id, "authorization_id")
        )
        object.__setattr__(self, "action_id", _require_non_empty(self.action_id, "action_id"))
        object.__setattr__(self, "run_id", _require_non_empty(self.run_id, "run_id"))
        object.__setattr__(
            self, "action_digest", _require_non_empty(self.action_digest, "action_digest")
        )
        object.__setattr__(self, "decision_id", _require_non_empty(self.decision_id, "decision_id"))
        object.__setattr__(
            self, "authorized_at", _require_utc_datetime(self.authorized_at, "authorized_at")
        )


@dataclass(frozen=True)
class PolicyInput:
    """Canonical trusted input passed to the PDP (no raw prose or chain-of-thought)."""

    principal_id: str
    roles: frozenset[str]
    tenant_id: str
    agent_profile_id: str
    agent_profile_version: int
    policy_bundle_ref: str
    action_id: str
    canonical_action: CanonicalAction
    action_digest: str
    approval_id: str | None = None
    approver_id: str | None = None
    approver_roles: frozenset[str] = field(default_factory=frozenset)
    approval_state: ApprovalState | None = None
    approval_expires_at: datetime | None = None


@dataclass(frozen=True)
class ModelProposalCandidate:
    """Untrusted structured action proposal parsed from a model adapter."""

    tool: str
    target: Mapping[str, Any]
    arguments: Mapping[str, Any]
    resource_version: str | None = None


@dataclass(frozen=True)
class ModelTurnResult:
    """Result returned by a ModelAdapterPort call."""

    proposals: tuple[ModelProposalCandidate, ...]
    assistant_message: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    latency_ms: int | None = None
    measurement_source: str | None = None
    provider_cost_usd: float | None = None


@dataclass(frozen=True)
class ToolExecution:
    """Durable execution attempt record across a downstream adapter."""

    execution_id: str
    action_id: str
    downstream_idempotency_key: str
    attempt_sequence: int
    dispatched_at: datetime
    responded_at: datetime | None = None
    result_class: ToolResultClass | None = None
    outcome_ref: str | None = None
    error_code: ErrorCode | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "execution_id", _require_non_empty(self.execution_id, "execution_id"))
        object.__setattr__(self, "action_id", _require_non_empty(self.action_id, "action_id"))
        object.__setattr__(
            self,
            "downstream_idempotency_key",
            _require_non_empty(self.downstream_idempotency_key, "downstream_idempotency_key"),
        )
        object.__setattr__(
            self,
            "attempt_sequence",
            _require_positive_int(self.attempt_sequence, "attempt_sequence"),
        )
        object.__setattr__(
            self, "dispatched_at", _require_utc_datetime(self.dispatched_at, "dispatched_at")
        )
        if self.responded_at is not None:
            object.__setattr__(
                self, "responded_at", _require_utc_datetime(self.responded_at, "responded_at")
            )


@dataclass(frozen=True)
class AuditEvent:
    """Redacted audit timeline entry."""

    event_id: str
    run_id: str
    event_type: str
    actor_type: str
    actor_id: str
    timestamp: datetime
    correlation_id: str
    build_version: str
    action_id: str | None = None
    registry_version: int | None = None
    policy_version: str | None = None
    details: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        object.__setattr__(self, "event_id", _require_non_empty(self.event_id, "event_id"))
        object.__setattr__(self, "run_id", _require_non_empty(self.run_id, "run_id"))
        object.__setattr__(self, "event_type", _require_non_empty(self.event_type, "event_type"))
        object.__setattr__(self, "actor_type", _require_non_empty(self.actor_type, "actor_type"))
        object.__setattr__(self, "actor_id", _require_non_empty(self.actor_id, "actor_id"))
        object.__setattr__(self, "timestamp", _require_utc_datetime(self.timestamp, "timestamp"))
        object.__setattr__(
            self, "correlation_id", _require_non_empty(self.correlation_id, "correlation_id")
        )
        object.__setattr__(
            self, "build_version", _require_non_empty(self.build_version, "build_version")
        )


@dataclass
class Run:
    """Stateful governed execution lifecycle pinned to an immutable agent profile version."""

    run_id: str
    principal_id: str
    tenant_id: str
    agent_profile_id: str
    agent_profile_version: int
    policy_version: str
    build_version: str
    task_summary: str
    budget: RunBudget
    created_at: datetime
    updated_at: datetime
    correlation_id: str
    idempotency_key: str | None = None
    state: RunState = RunState.RECEIVED
    consumed_model_turns: int = 0
    consumed_action_proposals: int = 0
    finished_at: datetime | None = None
    pending_approval_id: str | None = None
    failure_code: ErrorCode | None = None
    limit_reason: str | None = None
    prior_run_id: str | None = None
    version: int = 1
    effective_model_ref: str | None = None

    def __post_init__(self) -> None:
        self.run_id = _require_non_empty(self.run_id, "run_id")
        self.principal_id = _require_non_empty(self.principal_id, "principal_id")
        self.tenant_id = _require_non_empty(self.tenant_id, "tenant_id")
        self.agent_profile_id = _require_non_empty(self.agent_profile_id, "agent_profile_id")
        self.agent_profile_version = _require_positive_int(
            self.agent_profile_version, "agent_profile_version"
        )
        self.policy_version = _require_non_empty(self.policy_version, "policy_version")
        self.build_version = _require_non_empty(self.build_version, "build_version")
        self.task_summary = _require_non_empty(self.task_summary, "task_summary")
        self.created_at = _require_utc_datetime(self.created_at, "created_at")
        self.updated_at = _require_utc_datetime(self.updated_at, "updated_at")
        self.correlation_id = _require_non_empty(self.correlation_id, "correlation_id")
        self.consumed_model_turns = _require_non_negative_int(
            self.consumed_model_turns, "consumed_model_turns"
        )
        self.consumed_action_proposals = _require_non_negative_int(
            self.consumed_action_proposals, "consumed_action_proposals"
        )
        self.version = _require_positive_int(self.version, "version")
        if self.consumed_model_turns > self.budget.max_model_turns:
            raise DomainViolationError(
                ErrorCode.BUDGET_EXCEEDED,
                "consumed_model_turns cannot exceed configured max_model_turns.",
            )
        if self.consumed_action_proposals > self.budget.max_action_proposals:
            raise DomainViolationError(
                ErrorCode.BUDGET_EXCEEDED,
                "consumed_action_proposals cannot exceed configured max_action_proposals.",
            )

    def transition_to(
        self,
        target: RunState,
        *,
        now: datetime,
        pending_approval_id: str | None = None,
        failure_code: ErrorCode | None = None,
        limit_reason: str | None = None,
    ) -> None:
        """Transition Run state atomically after validating RUN_TRANSITIONS."""
        utc_now = _require_utc_datetime(now, "now")
        validate_run_transition(self.state, target)
        if target == RunState.WAITING_FOR_APPROVAL and not (pending_approval_id and pending_approval_id.strip()):
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Transitioning Run to WAITING_FOR_APPROVAL requires pending_approval_id.",
            )
        if target == RunState.LIMIT_REACHED and not (limit_reason and limit_reason.strip()):
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Transitioning Run to LIMIT_REACHED requires limit_reason.",
            )

        self.state = target
        self.updated_at = utc_now
        self.version += 1
        self.pending_approval_id = pending_approval_id.strip() if target == RunState.WAITING_FOR_APPROVAL and pending_approval_id else None
        if failure_code is not None:
            self.failure_code = failure_code
        if limit_reason is not None:
            self.limit_reason = limit_reason.strip()
        if target in TERMINAL_RUN_STATES:
            self.finished_at = utc_now

    def reserve_model_turn(self, *, now: datetime) -> int:
        """Reserve one model-turn budget slot before calling a provider adapter."""
        if self.state != RunState.RUNNING:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                f"Cannot reserve model turn while Run is in state {self.state.value}.",
            )
        if self.consumed_model_turns >= self.budget.max_model_turns:
            raise DomainViolationError(
                ErrorCode.BUDGET_EXCEEDED,
                "Model-turn budget exhausted.",
            )
        self.consumed_model_turns += 1
        self.updated_at = _require_utc_datetime(now, "now")
        self.version += 1
        return self.consumed_model_turns

    def reserve_action_proposal(self, *, now: datetime) -> int:
        """Reserve one action-proposal slot before validation or policy checks."""
        if self.state != RunState.RUNNING:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                f"Cannot reserve action proposal while Run is in state {self.state.value}.",
            )
        if self.consumed_action_proposals >= self.budget.max_action_proposals:
            raise DomainViolationError(
                ErrorCode.BUDGET_EXCEEDED,
                "Action-proposal budget exhausted.",
            )
        self.consumed_action_proposals += 1
        self.updated_at = _require_utc_datetime(now, "now")
        self.version += 1
        return self.consumed_action_proposals


@dataclass
class Action:
    """Stateful record of one proposed action and its authorization/execution lifecycle."""

    action_id: str
    run_id: str
    canonical_action: CanonicalAction
    action_digest: str
    idempotency_key: str
    created_at: datetime
    updated_at: datetime
    state: ActionState = ActionState.PROPOSED
    authorization_decision_id: str | None = None
    approval_id: str | None = None
    attempt_count: int = 0
    result_class: ToolResultClass | None = None
    failure_code: ErrorCode | None = None

    def __post_init__(self) -> None:
        self.action_id = _require_non_empty(self.action_id, "action_id")
        self.run_id = _require_non_empty(self.run_id, "run_id")
        self.action_digest = _require_non_empty(self.action_digest, "action_digest")
        self.idempotency_key = _require_non_empty(self.idempotency_key, "idempotency_key")
        self.created_at = _require_utc_datetime(self.created_at, "created_at")
        self.updated_at = _require_utc_datetime(self.updated_at, "updated_at")
        self.attempt_count = _require_non_negative_int(self.attempt_count, "attempt_count")

    def mark_validated(self, *, now: datetime) -> None:
        """Transition PROPOSED -> VALIDATED after schema and canonicalization pass."""
        validate_action_transition(self.state, ActionState.VALIDATED)
        self.state = ActionState.VALIDATED
        self.updated_at = _require_utc_datetime(now, "now")

    def mark_validation_failed(self, *, code: ErrorCode, now: datetime) -> None:
        """Transition PROPOSED -> FAILED when schema or canonicalization fails."""
        if self.state != ActionState.PROPOSED:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                f"mark_validation_failed only applies in PROPOSED, not {self.state.value}.",
            )
        validate_action_transition(self.state, ActionState.FAILED)
        self.state = ActionState.FAILED
        self.failure_code = code
        self.updated_at = _require_utc_datetime(now, "now")

    def apply_authorization_decision(
        self,
        decision: AuthorizationDecision,
        *,
        now: datetime,
        approval_id: str | None = None,
    ) -> None:
        """Apply a verified AGENT_REGISTRY or OPA AuthorizationDecision to this Action."""
        if decision.action_id != self.action_id:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                "AuthorizationDecision action_id does not match Action.action_id.",
            )
        if decision.input_digest != self.action_digest:
            raise DomainViolationError(
                ErrorCode.APPROVAL_MISMATCH,
                "AuthorizationDecision input_digest does not match Action.action_digest.",
            )

        utc_now = _require_utc_datetime(now, "now")
        if decision.decision == DecisionOutcome.DENY:
            target = ActionState.DENIED
        elif decision.decision == DecisionOutcome.REQUIRE_APPROVAL:
            if decision.source != DecisionSource.OPA:
                raise DomainViolationError(
                    ErrorCode.VALIDATION_ERROR,
                    "REQUIRE_APPROVAL may only originate from OPA.",
                )
            if self.state == ActionState.PENDING_APPROVAL:
                # Revalidation still returned REQUIRE_APPROVAL -> does not authorize execution.
                raise DomainViolationError(
                    ErrorCode.CONFLICT,
                    "Repeated REQUIRE_APPROVAL on revalidation does not authorize dispatch.",
                )
            target = ActionState.PENDING_APPROVAL
        else:
            if decision.source != DecisionSource.OPA:
                raise DomainViolationError(
                    ErrorCode.VALIDATION_ERROR,
                    "ALLOW may only originate from OPA.",
                )
            if self.state == ActionState.PENDING_APPROVAL and not (approval_id and approval_id.strip()):
                raise DomainViolationError(
                    ErrorCode.VALIDATION_ERROR,
                    "Moving PENDING_APPROVAL -> AUTHORIZED requires a verified approval_id.",
                )
            target = ActionState.AUTHORIZED

        validate_action_transition(self.state, target) if not (
            self.state == ActionState.AUTHORIZED and target == ActionState.AUTHORIZED
        ) else None
        self.state = target
        self.authorization_decision_id = decision.decision_id
        if approval_id is not None:
            self.approval_id = approval_id.strip()
        self.updated_at = utc_now

    def mark_dependency_failed(self, *, code: ErrorCode, now: datetime) -> None:
        """Fail closed when OPA/dependency fails or returns an undefined/unfulfilled decision."""
        if self.state not in (
            ActionState.VALIDATED,
            ActionState.PENDING_APPROVAL,
            ActionState.AUTHORIZED,
        ):
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                f"Policy dependency failure cannot transition from {self.state.value}.",
            )
        validate_action_transition(self.state, ActionState.FAILED)
        self.state = ActionState.FAILED
        self.failure_code = code
        self.updated_at = _require_utc_datetime(now, "now")

    def mark_rejected_or_invalidated(self, *, code: ErrorCode, now: datetime) -> None:
        """Stop PENDING_APPROVAL via human rejection or approval invalidation."""
        if self.state != ActionState.PENDING_APPROVAL:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                f"Can only reject/invalidate PENDING_APPROVAL action, not {self.state.value}.",
            )
        target = ActionState.DENIED if code == ErrorCode.FORBIDDEN else ActionState.FAILED
        validate_action_transition(self.state, target)
        self.state = target
        self.failure_code = code
        self.updated_at = _require_utc_datetime(now, "now")

    def mark_expired(self, *, now: datetime) -> None:
        """Expire a PENDING_APPROVAL action cleanly."""
        validate_action_transition(self.state, ActionState.EXPIRED)
        self.state = ActionState.EXPIRED
        self.failure_code = ErrorCode.APPROVAL_EXPIRED
        self.updated_at = _require_utc_datetime(now, "now")

    def mark_blocked_by_revocation(self, *, now: datetime) -> None:
        """Block an undispatched action cleanly when its pinned profile is revoked."""
        if self.state == ActionState.PROPOSED:
            target = ActionState.FAILED
        elif self.state in (
            ActionState.VALIDATED,
            ActionState.PENDING_APPROVAL,
            ActionState.AUTHORIZED,
        ):
            target = ActionState.DENIED
        else:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                f"Cannot block action in state {self.state.value} on profile revocation.",
            )
        validate_action_transition(self.state, target)
        self.state = target
        self.failure_code = ErrorCode.AGENT_PROFILE_DISABLED
        self.updated_at = _require_utc_datetime(now, "now")

    def begin_execution(self, auth: ExecutionAuthorization, *, now: datetime) -> None:
        """Transition AUTHORIZED -> EXECUTING only with a matching PEP ExecutionAuthorization."""
        if auth.action_id != self.action_id or auth.run_id != self.run_id:
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "ExecutionAuthorization does not match this Action or Run.",
            )
        if auth.action_digest != self.action_digest:
            raise DomainViolationError(
                ErrorCode.APPROVAL_MISMATCH,
                "ExecutionAuthorization action_digest mismatch.",
            )
        if self.authorization_decision_id is None or auth.decision_id != self.authorization_decision_id:
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "ExecutionAuthorization decision_id does not match current Action authorization.",
            )
        validate_action_transition(self.state, ActionState.EXECUTING)
        self.state = ActionState.EXECUTING
        self.attempt_count += 1
        self.updated_at = _require_utc_datetime(now, "now")

    def record_execution_result(
        self,
        *,
        result_class: ToolResultClass,
        now: datetime,
        error_code: ErrorCode | None = None,
    ) -> None:
        """Record conclusive execution result or preserve OUTCOME_UNKNOWN ambiguity."""
        utc_now = _require_utc_datetime(now, "now")
        if result_class == ToolResultClass.SUCCEEDED:
            target = ActionState.SUCCEEDED
        elif result_class == ToolResultClass.DEFINITIVE_FAILURE:
            target = ActionState.FAILED
        else:
            target = ActionState.OUTCOME_UNKNOWN

        validate_action_transition(self.state, target)
        self.state = target
        self.result_class = result_class
        if target == ActionState.FAILED:
            self.failure_code = error_code or ErrorCode.TOOL_FAILURE
        elif target == ActionState.OUTCOME_UNKNOWN:
            self.failure_code = ErrorCode.OUTCOME_UNKNOWN
        self.updated_at = utc_now

    def resolve_unknown_outcome(
        self,
        *,
        target: ActionState,
        now: datetime,
        error_code: ErrorCode | None = None,
    ) -> None:
        """Resolve OUTCOME_UNKNOWN or NEEDS_OPERATOR strictly through allowed transitions."""
        if self.state not in (ActionState.OUTCOME_UNKNOWN, ActionState.NEEDS_OPERATOR):
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                f"resolve_unknown_outcome is invalid from state {self.state.value}.",
            )
        validate_action_transition(self.state, target)
        self.state = target
        if target == ActionState.SUCCEEDED:
            self.result_class = ToolResultClass.SUCCEEDED
            self.failure_code = None
        elif target == ActionState.FAILED:
            self.result_class = ToolResultClass.DEFINITIVE_FAILURE
            self.failure_code = error_code or ErrorCode.TOOL_FAILURE
        self.updated_at = _require_utc_datetime(now, "now")


@dataclass
class Approval:
    """Single-action human approval bound to canonical digest, requester scope, and expiry."""

    approval_id: str
    action_id: str
    run_id: str
    action_digest: str
    requester_principal_id: str
    agent_profile_id: str
    agent_profile_version: int
    policy_version: str
    created_at: datetime
    expires_at: datetime
    status: ApprovalState = ApprovalState.PENDING
    approver_id: str | None = None
    decided_at: datetime | None = None
    decision_comment: str | None = None

    def __post_init__(self) -> None:
        self.approval_id = _require_non_empty(self.approval_id, "approval_id")
        self.action_id = _require_non_empty(self.action_id, "action_id")
        self.run_id = _require_non_empty(self.run_id, "run_id")
        self.action_digest = _require_non_empty(self.action_digest, "action_digest")
        self.requester_principal_id = _require_non_empty(
            self.requester_principal_id, "requester_principal_id"
        )
        self.agent_profile_id = _require_non_empty(self.agent_profile_id, "agent_profile_id")
        self.agent_profile_version = _require_positive_int(
            self.agent_profile_version, "agent_profile_version"
        )
        self.policy_version = _require_non_empty(self.policy_version, "policy_version")
        self.created_at = _require_utc_datetime(self.created_at, "created_at")
        self.expires_at = _require_utc_datetime(self.expires_at, "expires_at")
        if self.expires_at <= self.created_at:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Approval expires_at must be strictly later than created_at.",
            )

    def decide(
        self,
        *,
        decision: ApprovalState,
        approver_id: str,
        decided_at: datetime,
        comment: str | None = None,
    ) -> None:
        """Apply human APPROVE/REJECT decision idempotently for identical repeats, conflict otherwise."""
        if decision not in (ApprovalState.APPROVED, ApprovalState.REJECTED):
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                f"Human approval decision must be APPROVED or REJECTED, got {decision.value}.",
            )
        actor = _require_non_empty(approver_id, "approver_id")
        utc_decided = _require_utc_datetime(decided_at, "decided_at")

        if self.status == decision and self.approver_id == actor:
            # Idempotent identical retry
            return
        if self.status != ApprovalState.PENDING:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                f"Approval is already in terminal/decided state {self.status.value}.",
            )
        if utc_decided >= self.expires_at:
            validate_approval_transition(self.status, ApprovalState.EXPIRED)
            self.status = ApprovalState.EXPIRED
            raise DomainViolationError(
                ErrorCode.APPROVAL_EXPIRED,
                "Approval expired before human decision could be applied.",
            )

        validate_approval_transition(self.status, decision)
        self.status = decision
        self.approver_id = actor
        self.decided_at = utc_decided
        self.decision_comment = comment.strip() if isinstance(comment, str) and comment.strip() else None

    def invalidate(self) -> None:
        """Invalidate a PENDING or APPROVED approval due to context/policy change or cancellation."""
        validate_approval_transition(self.status, ApprovalState.INVALIDATED)
        self.status = ApprovalState.INVALIDATED

    def expire(self) -> None:
        """Transition a PENDING or APPROVED approval to EXPIRED."""
        validate_approval_transition(self.status, ApprovalState.EXPIRED)
        self.status = ApprovalState.EXPIRED

    def verify_for_execution(
        self,
        *,
        action_digest: str,
        requester_principal_id: str,
        agent_profile_id: str,
        agent_profile_version: int,
        policy_version: str,
        now: datetime,
    ) -> None:
        """Verify approval binding and expiry before pre-dispatch OPA revalidation."""
        utc_now = _require_utc_datetime(now, "now")
        if self.status != ApprovalState.APPROVED:
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                f"Approval status is {self.status.value}, not APPROVED.",
            )
        if utc_now >= self.expires_at:
            self.expire()
            raise DomainViolationError(
                ErrorCode.APPROVAL_EXPIRED,
                "Approval expired before execution dispatch.",
            )
        if (
            self.action_digest != action_digest
            or self.requester_principal_id != requester_principal_id
            or self.agent_profile_id != agent_profile_id
            or self.agent_profile_version != agent_profile_version
            or self.policy_version != policy_version
        ):
            self.invalidate()
            raise DomainViolationError(
                ErrorCode.APPROVAL_MISMATCH,
                "Approval context/digest no longer matches current action or policy version.",
            )


@dataclass(frozen=True)
class ProfileLifecycleEvent:
    """Append-only governance event for P1 immutable profile versioning and revocation."""

    event_id: str
    profile_id: str
    profile_version: int
    event_type: str
    actor_id: str
    timestamp: datetime
    correlation_id: str
    reason: str
    eval_run_id: str | None = None
    details: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        object.__setattr__(self, "event_id", _require_non_empty(self.event_id, "event_id"))
        object.__setattr__(self, "profile_id", _require_non_empty(self.profile_id, "profile_id"))
        object.__setattr__(
            self,
            "profile_version",
            _require_positive_int(self.profile_version, "profile_version"),
        )
        object.__setattr__(self, "event_type", _require_non_empty(self.event_type, "event_type"))
        object.__setattr__(self, "actor_id", _require_non_empty(self.actor_id, "actor_id"))
        object.__setattr__(self, "timestamp", _require_utc_datetime(self.timestamp, "timestamp"))
        object.__setattr__(
            self, "correlation_id", _require_non_empty(self.correlation_id, "correlation_id")
        )
        object.__setattr__(self, "reason", _require_non_empty(self.reason, "reason"))


@dataclass(frozen=True)
class ActionResolution:
    """Evidence-backed manual operator resolution for an inconclusive action."""

    resolution_id: str
    action_id: str
    run_id: str
    operator_id: str
    resolution: ManualResolutionOutcome
    evidence_ref: str
    reason: str
    resolved_at: datetime
    correlation_id: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "resolution_id", _require_non_empty(self.resolution_id, "resolution_id")
        )
        object.__setattr__(self, "action_id", _require_non_empty(self.action_id, "action_id"))
        object.__setattr__(self, "run_id", _require_non_empty(self.run_id, "run_id"))
        object.__setattr__(self, "operator_id", _require_non_empty(self.operator_id, "operator_id"))
        object.__setattr__(self, "evidence_ref", _require_non_empty(self.evidence_ref, "evidence_ref"))
        object.__setattr__(self, "reason", _require_non_empty(self.reason, "reason"))
        object.__setattr__(
            self, "resolved_at", _require_utc_datetime(self.resolved_at, "resolved_at")
        )
        object.__setattr__(
            self, "correlation_id", _require_non_empty(self.correlation_id, "correlation_id")
        )


def normalize_known_or_unknown(value: str | None) -> str:
    """Normalize blank or 'unknown' metadata values explicitly to 'UNKNOWN' without guessing."""
    if value is None:
        return "UNKNOWN"
    cleaned = value.strip()
    if not cleaned or cleaned.lower() == "unknown":
        return "UNKNOWN"
    return cleaned


@dataclass(frozen=True)
class RiskControls:
    """Concrete governance controls derived from a RiskTier; never grants runtime permissions."""

    assessment_cadence: str
    online_sampling_pct: int
    deployment_gate: str
    human_review_rule: str
    containment_authority: str
    fallback_policy: str
    grants_runtime_permission: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "assessment_cadence",
            _require_non_empty(self.assessment_cadence, "assessment_cadence"),
        )
        if (
            isinstance(self.online_sampling_pct, bool)
            or not isinstance(self.online_sampling_pct, int)
            or self.online_sampling_pct < 0
            or self.online_sampling_pct > 100
        ):
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "online_sampling_pct must be between 0 and 100.",
            )
        object.__setattr__(
            self, "deployment_gate", _require_non_empty(self.deployment_gate, "deployment_gate")
        )
        object.__setattr__(
            self,
            "human_review_rule",
            _require_non_empty(self.human_review_rule, "human_review_rule"),
        )
        object.__setattr__(
            self,
            "containment_authority",
            _require_non_empty(self.containment_authority, "containment_authority"),
        )
        object.__setattr__(
            self, "fallback_policy", _require_non_empty(self.fallback_policy, "fallback_policy")
        )
        if self.grants_runtime_permission is not False:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Risk tier controls must never grant runtime permissions.",
            )


@dataclass(frozen=True)
class RiskTierAssessment:
    """Deterministic, auditable three-tier risk evaluation bound to a rubric version."""

    tier: RiskTier
    rule_version: str
    score: int
    rationale: tuple[str, ...]
    missing_evidence_flags: tuple[str, ...]
    requires_manual_review: bool
    controls: RiskControls
    evaluated_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "rule_version", _require_non_empty(self.rule_version, "rule_version")
        )
        object.__setattr__(self, "score", _require_non_negative_int(self.score, "score"))
        if not self.rationale:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "RiskTierAssessment.rationale must explain at least one classification factor.",
            )
        object.__setattr__(
            self,
            "rationale",
            tuple(_require_non_empty(r, "rationale_item") for r in self.rationale),
        )
        object.__setattr__(
            self,
            "missing_evidence_flags",
            tuple(_require_non_empty(f, "missing_evidence_flag") for f in self.missing_evidence_flags),
        )
        if not isinstance(self.requires_manual_review, bool):
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "requires_manual_review must be a boolean.",
            )
        if self.missing_evidence_flags and self.tier == RiskTier.LOW:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Missing critical evidence cannot be classified as LOW risk.",
            )
        object.__setattr__(
            self, "evaluated_at", _require_utc_datetime(self.evaluated_at, "evaluated_at")
        )


@dataclass(frozen=True)
class GuardrailControlPosture:
    """Evidence-linked verification status for one named governance/guardrail dimension."""

    control_name: str
    status: GuardrailPostureStatus
    evidence_source: str | None = None
    evidence_ref: str | None = None
    assessed_at: datetime | None = None
    assessor_version: str | None = None
    scope: str | None = None
    is_synthetic: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "control_name", _require_non_empty(self.control_name, "control_name")
        )
        if not isinstance(self.status, GuardrailPostureStatus):
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                f"status must be GuardrailPostureStatus, got '{self.status}'.",
            )
        if self.assessed_at is not None:
            object.__setattr__(
                self, "assessed_at", _require_utc_datetime(self.assessed_at, "assessed_at")
            )


@dataclass(frozen=True)
class GuardrailPostureEvidence:
    """Structured fleet guardrail posture summary strictly separated from runtime authorization."""

    posture_rule_version: str
    overall_status: GuardrailPostureStatus
    is_synthetic: bool
    verification_provenance: str
    freshness_ttl_hours: int
    is_stale: bool
    controls: tuple[GuardrailControlPosture, ...]
    unverified_or_stale_controls: tuple[str, ...] = ()
    assessed_at: datetime | None = None
    assessor_version: str | None = None
    grants_runtime_permission: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "posture_rule_version",
            _require_non_empty(self.posture_rule_version, "posture_rule_version"),
        )
        object.__setattr__(
            self,
            "verification_provenance",
            _require_non_empty(self.verification_provenance, "verification_provenance"),
        )
        if self.freshness_ttl_hours < 1:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "freshness_ttl_hours must be positive.",
            )
        if self.assessed_at is not None:
            object.__setattr__(
                self, "assessed_at", _require_utc_datetime(self.assessed_at, "assessed_at")
            )
        if self.grants_runtime_permission is not False:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Guardrail posture evidence must never grant runtime permissions.",
            )


@dataclass
class InventoryAsset:
    """Canonical heterogeneous fleet inventory record separate from executable AgentRegistration."""

    asset_id: str
    tenant_id: str
    display_name: str
    owner: str
    purpose: str
    domain: str
    business_criticality: BusinessCriticality
    provider: str
    model_name: str
    model_version: str
    framework: str
    tools_capabilities: tuple[str, ...]
    data_sources: tuple[str, ...]
    data_sensitivity: DataSensitivity
    permissions: PermissionBreadth
    permission_scope: str
    environment: str
    deployment_status: DeploymentStatus
    external_exposure: ExternalExposure
    side_effect_impact: SideEffectImpact
    discovery_source: str
    is_synthetic: bool
    last_seen_at: datetime
    lifecycle_state: InventoryLifecycleState
    runtime_profile_id: str | None = None
    provenance: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    risk_assessment: RiskTierAssessment | None = None
    guardrail_posture: GuardrailPostureEvidence | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def __post_init__(self) -> None:
        self.asset_id = _require_non_empty(self.asset_id, "asset_id")
        self.tenant_id = _require_non_empty(self.tenant_id, "tenant_id")
        self.display_name = _require_non_empty(self.display_name, "display_name")
        self.owner = normalize_known_or_unknown(self.owner)
        self.purpose = _require_non_empty(self.purpose, "purpose")
        self.domain = _require_non_empty(self.domain, "domain")
        self.provider = normalize_known_or_unknown(self.provider)
        self.model_name = normalize_known_or_unknown(self.model_name)
        self.model_version = normalize_known_or_unknown(self.model_version)
        self.framework = normalize_known_or_unknown(self.framework)
        self.permission_scope = normalize_known_or_unknown(self.permission_scope)
        self.environment = normalize_known_or_unknown(self.environment)
        self.discovery_source = _require_non_empty(self.discovery_source, "discovery_source")
        if self.is_synthetic is not True:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Inventory assets in this prototype must be explicitly flagged is_synthetic=True.",
            )
        self.last_seen_at = _require_utc_datetime(self.last_seen_at, "last_seen_at")
        self.tools_capabilities = tuple(
            _require_non_empty(item, "tool_capability") for item in self.tools_capabilities
        )
        self.data_sources = tuple(
            _require_non_empty(item, "data_source") for item in self.data_sources
        )
        if self.runtime_profile_id is not None:
            self.runtime_profile_id = _require_non_empty(
                self.runtime_profile_id, "runtime_profile_id"
            )
        self.provenance = _freeze_value(self.provenance, "provenance")
        if self.created_at is not None:
            self.created_at = _require_utc_datetime(self.created_at, "created_at")
        if self.updated_at is not None:
            self.updated_at = _require_utc_datetime(self.updated_at, "updated_at")

    def is_executable_runtime_profile(self) -> bool:
        """True only when explicitly onboarded/active with a bound GAR runtime profile."""
        return (
            self.runtime_profile_id is not None
            and self.lifecycle_state
            in {InventoryLifecycleState.ONBOARDED, InventoryLifecycleState.ACTIVE}
        )

    def transition_to(
        self,
        target: InventoryLifecycleState,
        *,
        runtime_profile_id: str | None = None,
        now: datetime,
    ) -> None:
        """Validate lifecycle transition and enforce onboarding profile-binding constraints."""
        utc_now = _require_utc_datetime(now, "now")
        validate_inventory_transition(self.lifecycle_state, target)
        resolved_profile = (
            _require_non_empty(runtime_profile_id, "runtime_profile_id")
            if runtime_profile_id is not None
            else self.runtime_profile_id
        )
        if target in {InventoryLifecycleState.ONBOARDED, InventoryLifecycleState.ACTIVE}:
            if not resolved_profile:
                raise DomainViolationError(
                    ErrorCode.VALIDATION_ERROR,
                    f"Transitioning inventory asset to {target.value} requires an onboarded runtime_profile_id.",
                )
        if target == InventoryLifecycleState.RETIRED:
            self.deployment_status = DeploymentStatus.RETIRED
        self.runtime_profile_id = resolved_profile
        self.lifecycle_state = target
        self.updated_at = utc_now


@dataclass(frozen=True)
class InventoryLifecycleEvent:
    """Append-only governance audit record for inventory import, risk scoring, and lifecycle changes."""

    event_id: str
    asset_id: str
    tenant_id: str
    event_type: str
    actor_id: str
    timestamp: datetime
    correlation_id: str
    reason: str
    details: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        object.__setattr__(self, "event_id", _require_non_empty(self.event_id, "event_id"))
        object.__setattr__(self, "asset_id", _require_non_empty(self.asset_id, "asset_id"))
        object.__setattr__(self, "tenant_id", _require_non_empty(self.tenant_id, "tenant_id"))
        object.__setattr__(self, "event_type", _require_non_empty(self.event_type, "event_type"))
        object.__setattr__(self, "actor_id", _require_non_empty(self.actor_id, "actor_id"))
        object.__setattr__(self, "timestamp", _require_utc_datetime(self.timestamp, "timestamp"))
        object.__setattr__(
            self, "correlation_id", _require_non_empty(self.correlation_id, "correlation_id")
        )
        object.__setattr__(self, "reason", _require_non_empty(self.reason, "reason"))
        object.__setattr__(self, "details", _freeze_value(self.details, "details"))


@dataclass(frozen=True)
class TelemetryRecord:
    """Versioned, allowlisted operational telemetry record linking runtime, risk, eval, and cost."""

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
    outcome_category: TelemetryOutcomeCategory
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
    attributes: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        object.__setattr__(self, "record_id", _require_non_empty(self.record_id, "record_id"))
        object.__setattr__(
            self, "schema_version", _require_non_empty(self.schema_version, "schema_version")
        )
        object.__setattr__(self, "trace_id", _require_non_empty(self.trace_id, "trace_id"))
        object.__setattr__(self, "span_id", _require_non_empty(self.span_id, "span_id"))
        object.__setattr__(
            self, "correlation_id", _require_non_empty(self.correlation_id, "correlation_id")
        )
        object.__setattr__(self, "tenant_id", _require_non_empty(self.tenant_id, "tenant_id"))
        object.__setattr__(self, "category", _require_non_empty(self.category, "category"))
        object.__setattr__(self, "event_type", _require_non_empty(self.event_type, "event_type"))
        object.__setattr__(self, "actor_type", _require_non_empty(self.actor_type, "actor_type"))
        object.__setattr__(self, "actor_id", _require_non_empty(self.actor_id, "actor_id"))
        object.__setattr__(self, "event_time", _require_utc_datetime(self.event_time, "event_time"))
        object.__setattr__(
            self, "ingested_at", _require_utc_datetime(self.ingested_at, "ingested_at")
        )
        if self.latency_ms is not None:
            object.__setattr__(
                self, "latency_ms", _require_non_negative_int(self.latency_ms, "latency_ms")
            )
        if self.input_tokens is not None:
            object.__setattr__(
                self, "input_tokens", _require_non_negative_int(self.input_tokens, "input_tokens")
            )
        if self.output_tokens is not None:
            object.__setattr__(
                self,
                "output_tokens",
                _require_non_negative_int(self.output_tokens, "output_tokens"),
            )
        object.__setattr__(self, "attributes", _freeze_value(self.attributes, "attributes"))


@dataclass(frozen=True)
class RunFeedback:
    """Bounded user/operator quality feedback tied to a governed run."""

    feedback_id: str
    run_id: str
    tenant_id: str
    principal_id: str
    rating: FeedbackRating
    category: str
    comment: str | None
    created_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "feedback_id", _require_non_empty(self.feedback_id, "feedback_id")
        )
        object.__setattr__(self, "run_id", _require_non_empty(self.run_id, "run_id"))
        object.__setattr__(self, "tenant_id", _require_non_empty(self.tenant_id, "tenant_id"))
        object.__setattr__(
            self, "principal_id", _require_non_empty(self.principal_id, "principal_id")
        )
        object.__setattr__(self, "category", _require_non_empty(self.category, "category"))
        object.__setattr__(self, "created_at", _require_utc_datetime(self.created_at, "created_at"))


@dataclass(frozen=True)
class OnlineEvalSample:
    """Redacted, bounded post-run evaluation sample separated from offline deterministic suites."""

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
    deterministic_oracle_passed: bool | None
    deterministic_signals: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    advisory_grader_ref: str | None = None
    advisory_groundedness_pct: int | None = None
    advisory_relevance_pct: int | None = None
    advisory_hallucination_flag: bool | None = None
    advisory_rationale: str | None = None
    advisory_disagreement: bool = False
    grader_kind: str | None = None
    rule_consistency_passed: bool | None = None
    claim_state_mismatch: bool | None = None
    measurement_status: str | None = None
    human_review_rubric_version: str | None = None
    grader_status: OnlineSampleStatus = OnlineSampleStatus.SAMPLED_PENDING_GRADER
    human_review_required: bool = False
    human_review_status: HumanReviewDecision = HumanReviewDecision.PENDING
    human_reviewer_id: str | None = None
    human_review_notes: str | None = None
    reviewed_at: datetime | None = None
    retention_expires_at: datetime | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    sample_provenance: str = "RUNTIME"

    def __post_init__(self) -> None:
        object.__setattr__(self, "sample_id", _require_non_empty(self.sample_id, "sample_id"))
        object.__setattr__(
            self, "eval_version", _require_non_empty(self.eval_version, "eval_version")
        )
        object.__setattr__(self, "dataset_id", _require_non_empty(self.dataset_id, "dataset_id"))
        object.__setattr__(self, "tenant_id", _require_non_empty(self.tenant_id, "tenant_id"))
        object.__setattr__(self, "run_id", _require_non_empty(self.run_id, "run_id"))
        object.__setattr__(
            self, "agent_profile_id", _require_non_empty(self.agent_profile_id, "agent_profile_id")
        )
        if self.agent_profile_version < 1:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "agent_profile_version must be positive.",
            )
        object.__setattr__(self, "risk_tier", _require_non_empty(self.risk_tier, "risk_tier"))
        if not 0 <= self.sampling_rate_pct <= 100:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "sampling_rate_pct must be between 0 and 100.",
            )
        object.__setattr__(
            self, "sampling_reason", _require_non_empty(self.sampling_reason, "sampling_reason")
        )
        object.__setattr__(
            self,
            "redacted_task_digest",
            _require_non_empty(self.redacted_task_digest, "redacted_task_digest"),
        )
        object.__setattr__(
            self,
            "redacted_outcome_summary",
            _require_non_empty(self.redacted_outcome_summary, "redacted_outcome_summary"),
        )
        object.__setattr__(
            self,
            "deterministic_signals",
            _freeze_value(self.deterministic_signals, "deterministic_signals"),
        )
        for pct_field in ("advisory_groundedness_pct", "advisory_relevance_pct"):
            val = getattr(self, pct_field)
            if val is not None and not (0 <= val <= 100):
                raise DomainViolationError(
                    ErrorCode.VALIDATION_ERROR,
                    f"{pct_field} must be between 0 and 100.",
                )
        object.__setattr__(self, "created_at", _require_utc_datetime(self.created_at, "created_at"))
        if self.reviewed_at is not None:
            object.__setattr__(
                self, "reviewed_at", _require_utc_datetime(self.reviewed_at, "reviewed_at")
            )
        if self.retention_expires_at is not None:
            object.__setattr__(
                self,
                "retention_expires_at",
                _require_utc_datetime(self.retention_expires_at, "retention_expires_at"),
            )


@dataclass(frozen=True)
class AgentAssessmentReportRecord:
    """Persisted point-in-time Sample Agent Assessment Report artifact."""

    report_id: str
    tenant_id: str
    agent_profile_id: str
    agent_profile_version: int
    asset_id: str | None
    risk_tier: str
    risk_rule_version: str
    eval_run_id: str | None
    dataset_catalog_version: str
    summary_payload: Mapping[str, Any]
    report_markdown: str
    created_by: str
    created_at: datetime
    generator_version: str | None = None
    source_git_sha: str | None = None
    source_git_dirty: bool | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "report_id", _require_non_empty(self.report_id, "report_id"))
        object.__setattr__(self, "tenant_id", _require_non_empty(self.tenant_id, "tenant_id"))
        object.__setattr__(
            self, "agent_profile_id", _require_non_empty(self.agent_profile_id, "agent_profile_id")
        )
        if self.agent_profile_version < 1:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "agent_profile_version must be positive.",
            )
        object.__setattr__(self, "risk_tier", _require_non_empty(self.risk_tier, "risk_tier"))
        object.__setattr__(
            self,
            "risk_rule_version",
            _require_non_empty(self.risk_rule_version, "risk_rule_version"),
        )
        object.__setattr__(
            self,
            "dataset_catalog_version",
            _require_non_empty(self.dataset_catalog_version, "dataset_catalog_version"),
        )
        object.__setattr__(
            self,
            "summary_payload",
            _freeze_value(self.summary_payload, "summary_payload"),
        )
        object.__setattr__(
            self, "report_markdown", _require_non_empty(self.report_markdown, "report_markdown")
        )
        object.__setattr__(self, "created_by", _require_non_empty(self.created_by, "created_by"))
        object.__setattr__(self, "created_at", _require_utc_datetime(self.created_at, "created_at"))


@dataclass(frozen=True)
class Incident:
    """Audited, deduplicated operational incident tracking Phase 04 resilience & containment."""

    incident_id: str
    tenant_id: str
    dedup_key: str
    trigger_type: IncidentTriggerType
    source: str
    title: str
    severity: IncidentSeverity
    severity_rationale: str
    state: IncidentState
    affected_asset_ids: tuple[str, ...] = ()
    affected_profile_ids: tuple[str, ...] = ()
    affected_run_ids: tuple[str, ...] = ()
    affected_action_ids: tuple[str, ...] = ()
    evidence_refs: tuple[str, ...] = ()
    owner_id: str | None = None
    acknowledged_by: str | None = None
    acknowledged_at: datetime | None = None
    containment_action: str | None = None
    containment_notes: str | None = None
    resolution_summary: str | None = None
    closure_reason: str | None = None
    signal_count: int = 1
    first_seen_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    last_seen_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    resolved_at: datetime | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        object.__setattr__(self, "incident_id", _require_non_empty(self.incident_id, "incident_id"))
        object.__setattr__(self, "tenant_id", _require_non_empty(self.tenant_id, "tenant_id"))
        object.__setattr__(self, "dedup_key", _require_non_empty(self.dedup_key, "dedup_key"))
        object.__setattr__(self, "source", _require_non_empty(self.source, "source"))
        object.__setattr__(self, "title", _require_non_empty(self.title, "title"))
        object.__setattr__(
            self,
            "severity_rationale",
            _require_non_empty(self.severity_rationale, "severity_rationale"),
        )
        if self.signal_count < 1:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "signal_count must be at least 1.",
            )
        for ts_field in ("first_seen_at", "last_seen_at", "created_at", "updated_at"):
            object.__setattr__(
                self, ts_field, _require_utc_datetime(getattr(self, ts_field), ts_field)
            )
        if self.acknowledged_at is not None:
            object.__setattr__(
                self,
                "acknowledged_at",
                _require_utc_datetime(self.acknowledged_at, "acknowledged_at"),
            )
        if self.resolved_at is not None:
            object.__setattr__(
                self, "resolved_at", _require_utc_datetime(self.resolved_at, "resolved_at")
            )


@dataclass(frozen=True)
class IncidentEvent:
    """Append-only audit record for incident creation, correlation, triage, containment, and closure."""

    event_id: str
    incident_id: str
    tenant_id: str
    event_type: str
    from_state: str | None
    to_state: str
    actor_id: str
    correlation_id: str
    reason: str
    details: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        object.__setattr__(self, "event_id", _require_non_empty(self.event_id, "event_id"))
        object.__setattr__(self, "incident_id", _require_non_empty(self.incident_id, "incident_id"))
        object.__setattr__(self, "tenant_id", _require_non_empty(self.tenant_id, "tenant_id"))
        object.__setattr__(self, "event_type", _require_non_empty(self.event_type, "event_type"))
        object.__setattr__(self, "to_state", _require_non_empty(self.to_state, "to_state"))
        object.__setattr__(self, "actor_id", _require_non_empty(self.actor_id, "actor_id"))
        object.__setattr__(
            self, "correlation_id", _require_non_empty(self.correlation_id, "correlation_id")
        )
        object.__setattr__(self, "reason", _require_non_empty(self.reason, "reason"))
        object.__setattr__(self, "details", _freeze_value(self.details, "details"))
        object.__setattr__(self, "created_at", _require_utc_datetime(self.created_at, "created_at"))


@dataclass(frozen=True)
class DependencyBreakerStatus:
    """Persisted or live circuit-breaker status for one named measurable dependency."""

    dependency_name: str
    state: BreakerState
    failure_count: int
    failure_threshold: int
    cooldown_seconds: int
    half_open_probe_in_flight: bool = False
    opened_at: datetime | None = None
    next_probe_at: datetime | None = None
    last_failure_code: str | None = None
    last_state_change_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    paused_by_operator: bool = False
    paused_reason: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "dependency_name", _require_non_empty(self.dependency_name, "dependency_name")
        )
        if self.failure_count < 0 or self.failure_threshold < 1 or self.cooldown_seconds < 1:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Invalid breaker failure_count/threshold/cooldown configuration.",
            )
        object.__setattr__(
            self,
            "last_state_change_at",
            _require_utc_datetime(self.last_state_change_at, "last_state_change_at"),
        )


@dataclass(frozen=True)
class PricingCatalogEntry:
    """Versioned model pricing definition with explicit provenance and effective window."""

    price_id: str
    price_version: str
    provider: str
    model_ref: str
    currency: str
    unit: str
    input_rate_per_1m_usd: float
    output_rate_per_1m_usd: float
    effective_from: datetime
    effective_to: datetime | None
    source: str
    provenance: str
    is_active: bool = True
    created_by: str = "system_seed"
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        object.__setattr__(self, "price_id", _require_non_empty(self.price_id, "price_id"))
        object.__setattr__(
            self, "price_version", _require_non_empty(self.price_version, "price_version")
        )
        object.__setattr__(self, "provider", _require_non_empty(self.provider, "provider"))
        object.__setattr__(self, "model_ref", _require_non_empty(self.model_ref, "model_ref"))
        object.__setattr__(self, "currency", _require_non_empty(self.currency, "currency"))
        object.__setattr__(self, "unit", _require_non_empty(self.unit, "unit"))
        object.__setattr__(self, "source", _require_non_empty(self.source, "source"))
        object.__setattr__(self, "provenance", _require_non_empty(self.provenance, "provenance"))
        object.__setattr__(
            self, "effective_from", _require_utc_datetime(self.effective_from, "effective_from")
        )
        if self.effective_to is not None:
            object.__setattr__(
                self, "effective_to", _require_utc_datetime(self.effective_to, "effective_to")
            )
        if self.input_rate_per_1m_usd < 0.0 or self.output_rate_per_1m_usd < 0.0:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Pricing rates cannot be negative.",
            )
        object.__setattr__(
            self, "created_at", _require_utc_datetime(self.created_at, "created_at")
        )


@dataclass(frozen=True)
class UsageRecord:
    """Normalized usage & pinned-cost ledger row per run/model call/profile/version."""

    usage_id: str
    tenant_id: str
    run_id: str
    agent_profile_id: str
    agent_profile_version: int
    turn_number: int | None
    provider: str
    model_ref: str
    measurement_source: str
    input_tokens: int | None
    output_tokens: int | None
    total_tokens: int | None
    request_count: int
    latency_ms: int | None
    price_version: str | None
    currency: str | None
    provider_reported_cost_usd: float | None
    estimated_cost_usd: float | None
    cost_status: str
    cost_reason: str
    outcome_category: str
    event_time: datetime
    created_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "usage_id", _require_non_empty(self.usage_id, "usage_id"))
        object.__setattr__(self, "tenant_id", _require_non_empty(self.tenant_id, "tenant_id"))
        object.__setattr__(self, "run_id", _require_non_empty(self.run_id, "run_id"))
        object.__setattr__(
            self, "agent_profile_id", _require_non_empty(self.agent_profile_id, "agent_profile_id")
        )
        object.__setattr__(
            self,
            "agent_profile_version",
            _require_positive_int(self.agent_profile_version, "agent_profile_version"),
        )
        object.__setattr__(self, "provider", _require_non_empty(self.provider, "provider"))
        object.__setattr__(self, "model_ref", _require_non_empty(self.model_ref, "model_ref"))
        object.__setattr__(
            self,
            "measurement_source",
            _require_non_empty(self.measurement_source, "measurement_source"),
        )
        object.__setattr__(
            self, "request_count", _require_positive_int(self.request_count, "request_count")
        )
        object.__setattr__(self, "cost_status", _require_non_empty(self.cost_status, "cost_status"))
        object.__setattr__(self, "cost_reason", _require_non_empty(self.cost_reason, "cost_reason"))
        object.__setattr__(
            self, "event_time", _require_utc_datetime(self.event_time, "event_time")
        )
        object.__setattr__(
            self, "created_at", _require_utc_datetime(self.created_at, "created_at")
        )


@dataclass(frozen=True)
class BudgetPool:
    """Concurrency-safe token/cost pool across parallel workers for one scope."""

    pool_id: str
    tenant_id: str
    scope_type: str
    scope_id: str
    max_tokens: int | None
    max_estimated_cost_usd: float | None
    reserved_tokens: int
    consumed_tokens: int
    reserved_cost_usd: float
    consumed_cost_usd: float
    updated_at: datetime


@dataclass(frozen=True)
class BudgetReservation:
    """Tracked pre-call reservation against a BudgetPool supporting settlement or refund."""

    reservation_id: str
    pool_id: str
    run_id: str
    tokens_reserved: int
    cost_reserved_usd: float
    status: str
    settled_tokens: int | None = None
    settled_cost_usd: float | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    settled_at: datetime | None = None


@dataclass(frozen=True)
class CostAnomaly:
    """Detected abnormal token/cost/failure consumption event with deterministic rule provenance."""

    anomaly_id: str
    tenant_id: str
    agent_profile_id: str
    agent_profile_version: int | None
    anomaly_type: str
    rule_version: str
    severity: str
    observed_value: float | None
    baseline_value: float | None
    sample_count: int
    reason: str
    evidence_refs: tuple[str, ...]
    detected_at: datetime


@dataclass(frozen=True)
class OptimizationRecommendation:
    """Evidence-linked cost/efficiency recommendation requiring explicit human approval."""

    rec_id: str
    tenant_id: str
    agent_profile_id: str
    category: str
    title: str
    evidence_refs: tuple[str, ...]
    sample_count: int
    observed_metrics: Mapping[str, Any]
    expected_effect: str
    confidence_note: str
    uncertainty_note: str
    requires_human_approval: bool = True
    auto_applied: bool = False
    status: str = "PENDING_REVIEW"
    reviewed_by: str | None = None
    review_reason: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    reviewed_at: datetime | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "observed_metrics", MappingProxyType(dict(self.observed_metrics))
        )
        if not self.requires_human_approval or self.auto_applied:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Optimization recommendations must require human approval and cannot auto-apply.",
            )


@dataclass(frozen=True)
class SemanticAnnotation:
    """Blinded independent human semantic rubric annotation for an online sample."""

    annotation_id: str
    sample_id: str
    tenant_id: str
    rubric_version: str
    reviewer_id: str
    groundedness_score: int
    relevance_score: int
    hallucination_flag: bool
    redacted_notes: str | None
    created_at: datetime


@dataclass(frozen=True)
class SemanticAdjudication:
    """Multi-reviewer (>=2) adjudicated semantic verdict for an online sample."""

    adjudication_id: str
    sample_id: str
    tenant_id: str
    rubric_version: str
    adjudicator_id: str
    reviewer_count: int
    final_groundedness_pct: int
    final_relevance_pct: int
    final_hallucination_flag: bool
    hallucination_cohens_kappa: float | None
    groundedness_exact_agreement: float | None
    redacted_notes: str | None
    adjudicated_at: datetime
    is_active: bool = True
    supersedes_adjudication_id: str | None = None
