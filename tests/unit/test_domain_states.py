"""Exhaustive state machine transition tests for Run, Action, and Approval."""

from __future__ import annotations

import pytest

from app.domain.states import (
    ACTION_TRANSITIONS,
    APPROVAL_TRANSITIONS,
    RUN_TRANSITIONS,
    TERMINAL_ACTION_STATES,
    TERMINAL_RUN_STATES,
    ActionState,
    ApprovalState,
    InvalidStateTransitionError,
    RunState,
    validate_action_transition,
    validate_approval_transition,
    validate_run_transition,
)


def test_run_transition_matrix_exhaustive() -> None:
    """Every RunState pair strictly follows RUN_TRANSITIONS."""
    for src in RunState:
        allowed = RUN_TRANSITIONS[src]
        for dst in RunState:
            if dst in allowed:
                assert validate_run_transition(src, dst) == dst
            else:
                with pytest.raises(InvalidStateTransitionError):
                    validate_run_transition(src, dst)


def test_action_transition_matrix_exhaustive() -> None:
    """Every ActionState pair strictly follows ACTION_TRANSITIONS."""
    for src in ActionState:
        allowed = ACTION_TRANSITIONS[src]
        for dst in ActionState:
            if dst in allowed:
                assert validate_action_transition(src, dst) == dst
            else:
                with pytest.raises(InvalidStateTransitionError):
                    validate_action_transition(src, dst)


def test_approval_transition_matrix_exhaustive() -> None:
    """Every ApprovalState pair strictly follows APPROVAL_TRANSITIONS."""
    for src in ApprovalState:
        allowed = APPROVAL_TRANSITIONS[src]
        for dst in ApprovalState:
            if dst in allowed:
                assert validate_approval_transition(src, dst) == dst
            else:
                with pytest.raises(InvalidStateTransitionError):
                    validate_approval_transition(src, dst)


@pytest.mark.parametrize(
    "blocked_state",
    [
        ActionState.PROPOSED,
        ActionState.DENIED,
        ActionState.FAILED,
        ActionState.EXPIRED,
        ActionState.OUTCOME_UNKNOWN,
        ActionState.NEEDS_OPERATOR,
        ActionState.SUCCEEDED,
    ],
)
def test_cannot_execute_or_authorize_non_eligible_action(blocked_state: ActionState) -> None:
    """Denied, cancelled/failed, expired, or unknown actions cannot jump to AUTHORIZED or EXECUTING."""
    with pytest.raises(InvalidStateTransitionError):
        validate_action_transition(blocked_state, ActionState.EXECUTING)
    if blocked_state != ActionState.VALIDATED:
        with pytest.raises(InvalidStateTransitionError):
            validate_action_transition(blocked_state, ActionState.AUTHORIZED)


def test_outcome_unknown_never_collapses_on_bypass_edges() -> None:
    """OUTCOME_UNKNOWN may only resolve to SUCCEEDED, FAILED, or NEEDS_OPERATOR."""
    assert ACTION_TRANSITIONS[ActionState.OUTCOME_UNKNOWN] == frozenset(
        {
            ActionState.SUCCEEDED,
            ActionState.FAILED,
            ActionState.NEEDS_OPERATOR,
        }
    )
    assert ActionState.EXECUTING not in ACTION_TRANSITIONS[ActionState.OUTCOME_UNKNOWN]


def test_terminal_states_have_no_outgoing_transitions() -> None:
    """Terminal Run and Action states are immutable once entered."""
    for run_state in TERMINAL_RUN_STATES:
        assert RUN_TRANSITIONS[run_state] == frozenset()
    for action_state in TERMINAL_ACTION_STATES:
        assert ACTION_TRANSITIONS[action_state] == frozenset()


def test_in_flight_reconciliation_runs_cannot_be_cancelled_directly() -> None:
    """Runs awaiting reconciliation or operator resolution cannot mask effects as CANCELLED."""
    with pytest.raises(InvalidStateTransitionError):
        validate_run_transition(RunState.NEEDS_RECONCILIATION, RunState.CANCELLED)
    with pytest.raises(InvalidStateTransitionError):
        validate_run_transition(RunState.NEEDS_OPERATOR, RunState.CANCELLED)
