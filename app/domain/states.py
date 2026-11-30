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
