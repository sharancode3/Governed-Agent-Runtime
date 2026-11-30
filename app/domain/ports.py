"""Typed domain ports preserving strict dependency inversion."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from app.domain.entities import (
    Action,
    ActionResolution,
    AgentRegistration,
    Approval,
    AuditEvent,
    AuthorizationDecision,
    CanonicalAction,
    ExecutionAuthorization,
    ModelTurnResult,
    PolicyInput,
    PrincipalContext,
    ProfileLifecycleEvent,
    Run,
    ToolExecution,
)
from app.domain.states import ActionState, ApprovalState, RunState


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
