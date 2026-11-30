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
    DecisionOutcome,
    DecisionSource,
    DomainViolationError,
    ErrorCode,
    ManualResolutionOutcome,
    ProfileLifecycleState,
    RunState,
    ToolResultClass,
    validate_action_transition,
    validate_approval_transition,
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
    """Positive P0 limits enforced before model requests and action proposals."""

    max_model_turns: int
    max_action_proposals: int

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
