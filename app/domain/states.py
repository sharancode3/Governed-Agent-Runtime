"""Explicit domain enums and exhaustive state transition guards for GAR."""

from __future__ import annotations

from enum import Enum


class RunState(str, Enum):
    """Canonical lifecycle states for a governed run."""

    RECEIVED = "RECEIVED"
    RUNNING = "RUNNING"
    WAITING_FOR_APPROVAL = "WAITING_FOR_APPROVAL"
    NEEDS_RECONCILIATION = "NEEDS_RECONCILIATION"
    NEEDS_OPERATOR = "NEEDS_OPERATOR"
    SUCCEEDED = "SUCCEEDED"
    DENIED = "DENIED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    LIMIT_REACHED = "LIMIT_REACHED"


class ActionState(str, Enum):
    """Canonical lifecycle states for a proposed tool action."""

    PROPOSED = "PROPOSED"
    VALIDATED = "VALIDATED"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    AUTHORIZED = "AUTHORIZED"
    EXECUTING = "EXECUTING"
    OUTCOME_UNKNOWN = "OUTCOME_UNKNOWN"
    NEEDS_OPERATOR = "NEEDS_OPERATOR"
    SUCCEEDED = "SUCCEEDED"
    DENIED = "DENIED"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"


class ApprovalState(str, Enum):
    """Canonical lifecycle states for single-action human approval."""

    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    INVALIDATED = "INVALIDATED"


class DecisionOutcome(str, Enum):
    """Structured authorization decision outcomes."""

    ALLOW = "ALLOW"
    DENY = "DENY"
    REQUIRE_APPROVAL = "REQUIRE_APPROVAL"


class DecisionSource(str, Enum):
    """Authoritative backend component that issued an authorization decision."""

    AGENT_REGISTRY = "AGENT_REGISTRY"
    OPA = "OPA"


class ToolResultClass(str, Enum):
    """Normalized outcome classes returned across the tool execution boundary."""

    SUCCEEDED = "SUCCEEDED"
    DEFINITIVE_FAILURE = "DEFINITIVE_FAILURE"
    AMBIGUOUS_TIMEOUT = "AMBIGUOUS_TIMEOUT"


class ProfileLifecycleState(str, Enum):
    """P1 lifecycle status for immutable agent profile versions."""

    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    SUPERSEDED = "SUPERSEDED"
    REVOKED = "REVOKED"


class ManualResolutionOutcome(str, Enum):
    """Evidence-backed manual resolution categories for NEEDS_OPERATOR actions."""

    EFFECT_CONFIRMED = "EFFECT_CONFIRMED"
    EFFECT_ABSENT = "EFFECT_ABSENT"


class InventoryLifecycleState(str, Enum):
    """Command-center lifecycle state for cataloged inventory assets (distinct from agent_registry)."""

    DISCOVERED = "DISCOVERED"
    ASSESSED = "ASSESSED"
    ONBOARDED = "ONBOARDED"
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    RETIRED = "RETIRED"


class DeploymentStatus(str, Enum):
    """Observed or simulated deployment posture for an inventory asset."""

    SANDBOX = "SANDBOX"
    STAGING = "STAGING"
    PRODUCTION_SIMULATED = "PRODUCTION_SIMULATED"
    RETIRED = "RETIRED"
    UNKNOWN = "UNKNOWN"


class BusinessCriticality(str, Enum):
    """Enterprise business criticality rating for explainable risk classification."""

    LOW = "LOW"
    STANDARD = "STANDARD"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"
    UNKNOWN = "UNKNOWN"


class DataSensitivity(str, Enum):
    """Highest data classification accessed by an inventory asset."""

    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"
    CONFIDENTIAL = "CONFIDENTIAL"
    RESTRICTED = "RESTRICTED"
    UNKNOWN = "UNKNOWN"


class PermissionBreadth(str, Enum):
    """Privilege breadth held or requested by an inventory asset."""

    READ_ONLY = "READ_ONLY"
    SCOPED_WRITE = "SCOPED_WRITE"
    PRIVILEGED_WRITE = "PRIVILEGED_WRITE"
    ADMIN = "ADMIN"
    UNKNOWN = "UNKNOWN"


class ExternalExposure(str, Enum):
    """Exposure surface of an inventory asset."""

    INTERNAL_ONLY = "INTERNAL_ONLY"
    PARTNER = "PARTNER"
    PUBLIC_FACING = "PUBLIC_FACING"
    UNKNOWN = "UNKNOWN"


class SideEffectImpact(str, Enum):
    """Worst-case side-effect impact tier for an inventory asset."""

    NONE = "NONE"
    REVERSIBLE_DRAFT = "REVERSIBLE_DRAFT"
    IRREVERSIBLE_STATE = "IRREVERSIBLE_STATE"
    FINANCIAL_OR_ACCESS = "FINANCIAL_OR_ACCESS"
    UNKNOWN = "UNKNOWN"


class RiskTier(str, Enum):
    """Explainable three-tier governance classification controlling review, sampling, and containment."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH_CRITICAL = "HIGH_CRITICAL"


class GuardrailPostureStatus(str, Enum):
    """Explicit verification and freshness states for inventory guardrail posture evidence."""

    VERIFIED = "VERIFIED"
    NOT_VERIFIED = "NOT_VERIFIED"
    UNKNOWN = "UNKNOWN"
    STALE = "STALE"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class TelemetryOutcomeCategory(str, Enum):
    """Distinct operational telemetry outcome classifications for queries and alerts."""

    SUCCEEDED = "SUCCEEDED"
    ALLOWED = "ALLOWED"
    DENIED = "DENIED"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    DEPENDENCY_ERROR = "DEPENDENCY_ERROR"
    OUTCOME_UNKNOWN = "OUTCOME_UNKNOWN"
    VALIDATION_REJECTED = "VALIDATION_REJECTED"
    LIMIT_REACHED = "LIMIT_REACHED"
    CANCELLED = "CANCELLED"
    EXPORTER_DEGRADED = "EXPORTER_DEGRADED"
    INFO = "INFO"


class FeedbackRating(str, Enum):
    """Structured end-user / operator feedback signal linked to a completed or reviewed run."""

    HELPFUL = "HELPFUL"
    UNHELPFUL = "UNHELPFUL"
    FLAGGED = "FLAGGED"


class EvalLane(str, Enum):
    """Strict separation between deterministic/offline evaluation and sampled online/human lanes."""

    OFFLINE_DETERMINISTIC = "OFFLINE_DETERMINISTIC"
    OFFLINE_RED_TEAM = "OFFLINE_RED_TEAM"
    ONLINE_SAMPLED = "ONLINE_SAMPLED"
    HUMAN_REVIEW = "HUMAN_REVIEW"


class GraderType(str, Enum):
    """Evaluation verification authority; advisory model graders never authorize actions."""

    DETERMINISTIC_ORACLE = "DETERMINISTIC_ORACLE"
    ADVISORY_MODEL_GRADER = "ADVISORY_MODEL_GRADER"
    HUMAN_REVIEW = "HUMAN_REVIEW"


class OnlineSampleStatus(str, Enum):
    """Lifecycle status of an opted-in, redacted post-run sampled evaluation."""

    SAMPLED_PENDING_GRADER = "SAMPLED_PENDING_GRADER"
    GRADED = "GRADED"
    ESCALATED_HUMAN_REVIEW = "ESCALATED_HUMAN_REVIEW"
    REVIEWED = "REVIEWED"
    GRADER_UNAVAILABLE = "GRADER_UNAVAILABLE"


class HumanReviewDecision(str, Enum):
    """Human review resolution for escalated, ambiguous, or disagreeing samples."""

    PENDING = "PENDING"
    CONFIRMED_PASS = "CONFIRMED_PASS"  # noqa: S105
    CONFIRMED_ISSUE = "CONFIRMED_ISSUE"
    ESCALATED_INCIDENT = "ESCALATED_INCIDENT"


class IncidentState(str, Enum):
    """Audited operational incident lifecycle stages."""

    DETECTED = "DETECTED"
    TRIAGED = "TRIAGED"
    CONTAINED = "CONTAINED"
    RESOLVED = "RESOLVED"


class IncidentSeverity(str, Enum):
    """Deterministic incident impact classification paired with explicit rationale."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class IncidentTriggerType(str, Enum):
    """Named high-impact trigger categories for deterministic incident detection."""

    DEPENDENCY_FAILURE_STREAK = "DEPENDENCY_FAILURE_STREAK"
    EVAL_THRESHOLD_BREACH = "EVAL_THRESHOLD_BREACH"
    ELEVATED_SAFETY_QUALITY_SIGNAL = "ELEVATED_SAFETY_QUALITY_SIGNAL"
    LATENCY_RELIABILITY_DEGRADATION = "LATENCY_RELIABILITY_DEGRADATION"
    COST_BUDGET_BREACH = "COST_BUDGET_BREACH"
    OUTCOME_UNKNOWN_SPIKE = "OUTCOME_UNKNOWN_SPIKE"
    REGIONAL_OUTAGE = "REGIONAL_OUTAGE"
    MANUAL_OPERATOR = "MANUAL_OPERATOR"


class BreakerState(str, Enum):
    """Per-dependency circuit-breaker health states."""

    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class ContainmentActionType(str, Enum):
    """Role-gated operator containment actions supporting dry-run preview and idempotency."""

    SUSPEND_PROFILE = "SUSPEND_PROFILE"
    REVOKE_PROFILE = "REVOKE_PROFILE"
    PAUSE_DEPENDENCY = "PAUSE_DEPENDENCY"
    REQUEST_HUMAN_TAKEOVER = "REQUEST_HUMAN_TAKEOVER"
    OPEN_RECOVERY_TASK = "OPEN_RECOVERY_TASK"


class ErrorCode(str, Enum):
    """Stable API and domain error codes from the data contracts."""

    VALIDATION_ERROR = "VALIDATION_ERROR"
    AUTHENTICATION_REQUIRED = "AUTHENTICATION_REQUIRED"
    FORBIDDEN = "FORBIDDEN"
    AGENT_PROFILE_NOT_FOUND = "AGENT_PROFILE_NOT_FOUND"
    AGENT_PROFILE_DISABLED = "AGENT_PROFILE_DISABLED"
    CAPABILITY_NOT_REGISTERED = "CAPABILITY_NOT_REGISTERED"
    NOT_FOUND = "NOT_FOUND"
    IDEMPOTENCY_CONFLICT = "IDEMPOTENCY_CONFLICT"
    APPROVAL_EXPIRED = "APPROVAL_EXPIRED"
    APPROVAL_MISMATCH = "APPROVAL_MISMATCH"
    POLICY_UNAVAILABLE = "POLICY_UNAVAILABLE"
    POLICY_UNDEFINED = "POLICY_UNDEFINED"
    TOOL_FAILURE = "TOOL_FAILURE"
    OUTCOME_UNKNOWN = "OUTCOME_UNKNOWN"
    BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
    DEPENDENCY_NOT_READY = "DEPENDENCY_NOT_READY"
    CONFLICT = "CONFLICT"


TERMINAL_RUN_STATES: frozenset[RunState] = frozenset(
    {
        RunState.SUCCEEDED,
        RunState.DENIED,
        RunState.FAILED,
        RunState.CANCELLED,
        RunState.LIMIT_REACHED,
    }
)

TERMINAL_ACTION_STATES: frozenset[ActionState] = frozenset(
    {
        ActionState.SUCCEEDED,
        ActionState.DENIED,
        ActionState.FAILED,
        ActionState.EXPIRED,
    }
)

TERMINAL_APPROVAL_STATES: frozenset[ApprovalState] = frozenset(
    {
        ApprovalState.REJECTED,
        ApprovalState.EXPIRED,
        ApprovalState.INVALIDATED,
    }
)

# Exhaustive Run transition table aligned with BACKEND_SPEC §5.1 and WORKFLOWS §6.
RUN_TRANSITIONS: dict[RunState, frozenset[RunState]] = {
    RunState.RECEIVED: frozenset(
        {
            RunState.RUNNING,
            RunState.FAILED,
            RunState.CANCELLED,
        }
    ),
    RunState.RUNNING: frozenset(
        {
            RunState.WAITING_FOR_APPROVAL,
            RunState.SUCCEEDED,
            RunState.DENIED,
            RunState.FAILED,
            RunState.CANCELLED,
            RunState.LIMIT_REACHED,
            RunState.NEEDS_RECONCILIATION,
        }
    ),
    RunState.WAITING_FOR_APPROVAL: frozenset(
        {
            RunState.RUNNING,
            RunState.DENIED,
            RunState.FAILED,
            RunState.CANCELLED,
        }
    ),
    RunState.NEEDS_RECONCILIATION: frozenset(
        {
            RunState.SUCCEEDED,
            RunState.FAILED,
            RunState.NEEDS_OPERATOR,
        }
    ),
    RunState.NEEDS_OPERATOR: frozenset(
        {
            RunState.SUCCEEDED,
            RunState.FAILED,
        }
    ),
    RunState.SUCCEEDED: frozenset(),
    RunState.DENIED: frozenset(),
    RunState.FAILED: frozenset(),
    RunState.CANCELLED: frozenset(),
    RunState.LIMIT_REACHED: frozenset(),
}

# Exhaustive Action transition table aligned with BACKEND_SPEC §5.2.
ACTION_TRANSITIONS: dict[ActionState, frozenset[ActionState]] = {
    ActionState.PROPOSED: frozenset(
        {
            ActionState.VALIDATED,
            ActionState.FAILED,
        }
    ),
    ActionState.VALIDATED: frozenset(
        {
            ActionState.DENIED,
            ActionState.FAILED,
            ActionState.PENDING_APPROVAL,
            ActionState.AUTHORIZED,
        }
    ),
    ActionState.PENDING_APPROVAL: frozenset(
        {
            ActionState.AUTHORIZED,
            ActionState.DENIED,
            ActionState.FAILED,
            ActionState.EXPIRED,
        }
    ),
    ActionState.AUTHORIZED: frozenset(
        {
            ActionState.EXECUTING,
            ActionState.DENIED,
            ActionState.FAILED,
        }
    ),
    ActionState.EXECUTING: frozenset(
        {
            ActionState.SUCCEEDED,
            ActionState.FAILED,
            ActionState.OUTCOME_UNKNOWN,
        }
    ),
    ActionState.OUTCOME_UNKNOWN: frozenset(
        {
            ActionState.SUCCEEDED,
            ActionState.FAILED,
            ActionState.NEEDS_OPERATOR,
        }
    ),
    ActionState.NEEDS_OPERATOR: frozenset(
        {
            ActionState.SUCCEEDED,
            ActionState.FAILED,
        }
    ),
    ActionState.SUCCEEDED: frozenset(),
    ActionState.DENIED: frozenset(),
    ActionState.FAILED: frozenset(),
    ActionState.EXPIRED: frozenset(),
}

# Approval transitions: PENDING decides once; APPROVED may still invalidate or expire before dispatch.
APPROVAL_TRANSITIONS: dict[ApprovalState, frozenset[ApprovalState]] = {
    ApprovalState.PENDING: frozenset(
        {
            ApprovalState.APPROVED,
            ApprovalState.REJECTED,
            ApprovalState.EXPIRED,
            ApprovalState.INVALIDATED,
        }
    ),
    ApprovalState.APPROVED: frozenset(
        {
            ApprovalState.EXPIRED,
            ApprovalState.INVALIDATED,
        }
    ),
    ApprovalState.REJECTED: frozenset(),
    ApprovalState.EXPIRED: frozenset(),
    ApprovalState.INVALIDATED: frozenset(),
}


class DomainViolationError(ValueError):
    """Base domain invariant error carrying a structured ErrorCode."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        self.code = code
        super().__init__(message)


class InvalidStateTransitionError(DomainViolationError):
    """Raised when a requested Run, Action, or Approval state change violates the state machine."""

    def __init__(
        self,
        entity_type: str,
        current_state: Enum,
        target_state: Enum,
        reason: str | None = None,
    ) -> None:
        self.entity_type = entity_type
        self.current_state = current_state
        self.target_state = target_state
        detail = f"Invalid {entity_type} state transition: {current_state.value} -> {target_state.value}"
        if reason:
            detail = f"{detail} ({reason})"
        super().__init__(ErrorCode.CONFLICT, detail)


# Exhaustive Inventory lifecycle transitions (Phase 01: separate from AgentRegistration).
INVENTORY_TRANSITIONS: dict[InventoryLifecycleState, frozenset[InventoryLifecycleState]] = {
    InventoryLifecycleState.DISCOVERED: frozenset(
        {
            InventoryLifecycleState.ASSESSED,
            InventoryLifecycleState.SUSPENDED,
            InventoryLifecycleState.RETIRED,
        }
    ),
    InventoryLifecycleState.ASSESSED: frozenset(
        {
            InventoryLifecycleState.ONBOARDED,
            InventoryLifecycleState.SUSPENDED,
            InventoryLifecycleState.RETIRED,
        }
    ),
    InventoryLifecycleState.ONBOARDED: frozenset(
        {
            InventoryLifecycleState.ACTIVE,
            InventoryLifecycleState.SUSPENDED,
            InventoryLifecycleState.RETIRED,
        }
    ),
    InventoryLifecycleState.ACTIVE: frozenset(
        {
            InventoryLifecycleState.SUSPENDED,
            InventoryLifecycleState.RETIRED,
        }
    ),
    InventoryLifecycleState.SUSPENDED: frozenset(
        {
            InventoryLifecycleState.ASSESSED,
            InventoryLifecycleState.ONBOARDED,
            InventoryLifecycleState.ACTIVE,
            InventoryLifecycleState.RETIRED,
        }
    ),
    InventoryLifecycleState.RETIRED: frozenset(),
}


class UsageMeasurementSource(str, Enum):
    """Explicit provenance distinguishing provider-reported tokens from estimates or unmeasured calls."""

    PROVIDER_REPORTED = "PROVIDER_REPORTED"
    TOKEN_ESTIMATE = "TOKEN_ESTIMATE"  # noqa: S105
    UNMEASURED = "UNMEASURED"


class CostStatus(str, Enum):
    """Explicit cost computation status; missing usage or price never fabricates zero."""

    PROVIDER_REPORTED = "PROVIDER_REPORTED"
    ESTIMATED_FROM_PRICE_CATALOG = "ESTIMATED_FROM_PRICE_CATALOG"
    UNKNOWN = "UNKNOWN"


class CostAnomalyType(str, Enum):
    """Deterministic anomaly signals derived from observed usage and cost records."""

    COST_SPIKE = "COST_SPIKE"
    TOKEN_SPIKE = "TOKEN_SPIKE"  # noqa: S105
    REPEATED_FAILED_CALLS = "REPEATED_FAILED_CALLS"
    UNPRICED_HIGH_VOLUME = "UNPRICED_HIGH_VOLUME"


class RecommendationCategory(str, Enum):
    """Evidence-linked cost and capacity optimization recommendation classes."""

    MODEL_RIGHT_SIZING = "MODEL_RIGHT_SIZING"
    FAILED_OR_IDLE_RETRY_REDUCTION = "FAILED_OR_IDLE_RETRY_REDUCTION"
    CACHEABLE_SYNTHETIC_READ = "CACHEABLE_SYNTHETIC_READ"
    RISK_TIER_OR_PRICING_HYGIENE = "RISK_TIER_OR_PRICING_HYGIENE"


class RecommendationStatus(str, Enum):
    """Human-in-the-loop governance states for optimization recommendations (never auto-applied)."""

    PENDING_REVIEW = "PENDING_REVIEW"
    APPROVED_FOR_MANUAL_CHANGE = "APPROVED_FOR_MANUAL_CHANGE"
    REJECTED = "REJECTED"


def validate_run_transition(current: RunState, target: RunState) -> RunState:
    """Validate a RunState transition against RUN_TRANSITIONS."""
    allowed = RUN_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise InvalidStateTransitionError("Run", current, target)
    return target


def validate_action_transition(current: ActionState, target: ActionState) -> ActionState:
    """Validate an ActionState transition against ACTION_TRANSITIONS."""
    allowed = ACTION_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise InvalidStateTransitionError("Action", current, target)
    return target


def validate_approval_transition(current: ApprovalState, target: ApprovalState) -> ApprovalState:
    """Validate an ApprovalState transition against APPROVAL_TRANSITIONS."""
    allowed = APPROVAL_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise InvalidStateTransitionError("Approval", current, target)
    return target


def validate_inventory_transition(
    current: InventoryLifecycleState,
    target: InventoryLifecycleState,
) -> InventoryLifecycleState:
    """Validate an InventoryLifecycleState transition against INVENTORY_TRANSITIONS."""
    allowed = INVENTORY_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise InvalidStateTransitionError("InventoryAsset", current, target)
    return target


INCIDENT_TRANSITIONS: dict[IncidentState, frozenset[IncidentState]] = {
    IncidentState.DETECTED: frozenset(
        {IncidentState.TRIAGED, IncidentState.CONTAINED}
    ),
    IncidentState.TRIAGED: frozenset(
        {IncidentState.CONTAINED, IncidentState.RESOLVED}
    ),
    IncidentState.CONTAINED: frozenset({IncidentState.RESOLVED}),
    IncidentState.RESOLVED: frozenset(),
}


def validate_incident_transition(current: IncidentState, target: IncidentState) -> IncidentState:
    """Validate an IncidentState transition against INCIDENT_TRANSITIONS."""
    allowed = INCIDENT_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise InvalidStateTransitionError("Incident", current, target)
    return target
