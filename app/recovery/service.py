"""Durable restart recovery, stale-action reconciliation, and pinned resume service."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from app.agents import OrchestrationResult, RunOrchestrator
from app.domain.entities import (
    Action,
    Approval,
    AuditEvent,
    PrincipalContext,
    Run,
    ToolExecution,
)
from app.domain.ports import AgentRegistryPort, ToolAdapterPort, WorkflowStorePort
from app.domain.states import (
    ActionState,
    ApprovalState,
    DomainViolationError,
    ErrorCode,
    RunState,
    ToolResultClass,
)
from app.policy.executor import ActionExecutor
from app.policy.pep import PolicyEnforcementPoint
from app.tools.expense_store import ExpenseStorePort

PrincipalResolverFn = Callable[[str], PrincipalContext | None]


@dataclass(frozen=True)
class RecoveryReport:
    """Observable summary produced by one RecoveryService scan pass."""

    expired_approvals: int
    reconciled_succeeded: int
    inconclusive_unknown: int
    resumed_dispatches: int
    revalidation_blocked: int


class RecoveryService:
    """Single-service persisted-state recovery scanner.

    Inspects durable PostgreSQL state across restart without bypassing capability,
    digest, expiry, resource-version, or OPA reauthorization checks.
    """

    def __init__(
        self,
        *,
        registry: AgentRegistryPort,
        store: WorkflowStorePort,
        pep: PolicyEnforcementPoint,
        executor: ActionExecutor,
        adapters: Mapping[str, ToolAdapterPort],
        build_version: str,
        expense_store: ExpenseStorePort | None = None,
        principal_resolver: PrincipalResolverFn | None = None,
        orchestrator: RunOrchestrator | None = None,
    ) -> None:
        self._registry = registry
        self._store = store
        self._pep = pep
        self._executor = executor
        self._adapters = dict(adapters)
        self._build_version = build_version
        self._expense_store = expense_store
        self._principal_resolver = principal_resolver
        self._orchestrator = orchestrator

    def scan_and_recover(self, *, now: datetime | None = None) -> RecoveryReport:
        """Scan expired approvals, stale EXECUTING/OUTCOME_UNKNOWN actions, and interrupted dispatches."""
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        expired_count = 0
        reconciled_count = 0
        inconclusive_count = 0
        resumed_count = 0
        blocked_count = 0

        # 1. Expire stale pending approvals cleanly.
        for apr, _, _ in self._store.list_stale_pending_approvals(now=utc_now):
            if self._store.expire_approval_if_pending(
                approval_id=apr.approval_id,
                build_version=self._build_version,
                now=utc_now,
            ):
                expired_count += 1

        # 2. Recover in-flight, ambiguous, approved-waiting, and pre-dispatch authorized actions.
        for action, run, approval in self._store.list_recoverable_actions():
            if action.state in (ActionState.EXECUTING, ActionState.OUTCOME_UNKNOWN):
                outcome = self._reconcile_action_or_preserve_unknown(
                    action=action,
                    run=run,
                    now=utc_now,
                )
                if outcome == "reconciled":
                    reconciled_count += 1
                else:
                    inconclusive_count += 1
            elif action.state == ActionState.PENDING_APPROVAL and approval is not None:
                outcome = self._resume_approved_pending_action(
                    action=action,
                    run=run,
                    approval=approval,
                    now=utc_now,
                )
                if outcome == "dispatched":
                    resumed_count += 1
                else:
                    blocked_count += 1
            elif action.state == ActionState.AUTHORIZED:
                outcome = self._resume_authorized_action(
                    action=action,
                    run=run,
                    approval=approval,
                    now=utc_now,
                )
                if outcome == "dispatched":
                    resumed_count += 1
                else:
                    blocked_count += 1

        return RecoveryReport(
            expired_approvals=expired_count,
            reconciled_succeeded=reconciled_count,
            inconclusive_unknown=inconclusive_count,
            resumed_dispatches=resumed_count,
            revalidation_blocked=blocked_count,
        )

    def resume_run(
        self,
        *,
        run_id: str,
        principal: PrincipalContext,
        now: datetime | None = None,
    ) -> OrchestrationResult:
        """Scan recoverable state first, then resume bounded orchestration under pinned profile."""
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        self.scan_and_recover(now=utc_now)
        refreshed = self._store.get_run(run_id)
        if refreshed is None:
            raise DomainViolationError(ErrorCode.NOT_FOUND, f"Run '{run_id}' was not found.")
        if refreshed.principal_id != principal.principal_id or refreshed.tenant_id != principal.tenant_id:
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "Principal context does not match Run owner scope.",
            )
        if refreshed.state != RunState.RUNNING or self._orchestrator is None:
            actions = tuple(self._store.list_actions_for_run(run_id))
            return OrchestrationResult(run=refreshed, actions=actions)
        return self._orchestrator.execute_run(run_id=run_id, principal=principal, now=utc_now)

    def reconcile_single_action(
        self,
        *,
        action_id: str,
        correlation_id: str,
        escalate_to_needs_operator: bool = False,
        now: datetime | None = None,
    ) -> str:
        """Run read-only reconciliation for one EXECUTING/OUTCOME_UNKNOWN/NEEDS_OPERATOR action."""
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        action = self._store.get_action(action_id)
        if action is None:
            raise DomainViolationError(ErrorCode.NOT_FOUND, f"Action '{action_id}' was not found.")
        run = self._store.get_run(action.run_id)
        if run is None:  # pragma: no cover
            raise DomainViolationError(ErrorCode.NOT_FOUND, f"Run '{action.run_id}' was not found.")
        if action.state not in (
            ActionState.EXECUTING,
            ActionState.OUTCOME_UNKNOWN,
            ActionState.NEEDS_OPERATOR,
        ):
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                f"Reconciliation is not valid from action state {action.state.value}.",
            )

        outcome = self._reconcile_action_or_preserve_unknown(
            action=action,
            run=run,
            now=utc_now,
        )
        if outcome == "inconclusive" and escalate_to_needs_operator:
            latest_action = self._store.get_action(action_id) or action
            latest_run = self._store.get_run(run.run_id) or run
            escalated = False
            if latest_action.state == ActionState.OUTCOME_UNKNOWN:
                latest_action.resolve_unknown_outcome(
                    target=ActionState.NEEDS_OPERATOR,
                    now=utc_now,
                    error_code=ErrorCode.OUTCOME_UNKNOWN,
                )
                escalated = True
            if latest_run.state == RunState.NEEDS_RECONCILIATION:
                latest_run.transition_to(
                    RunState.NEEDS_OPERATOR,
                    now=utc_now,
                    failure_code=ErrorCode.OUTCOME_UNKNOWN,
                )
                escalated = True
            if escalated:
                evt = AuditEvent(
                    event_id=f"evt_{uuid4().hex[:16]}",
                    run_id=latest_run.run_id,
                    action_id=latest_action.action_id,
                    event_type="ACTION_ESCALATED_NEEDS_OPERATOR",
                    actor_type="system",
                    actor_id="RECOVERY_SERVICE",
                    timestamp=utc_now,
                    correlation_id=correlation_id,
                    build_version=self._build_version,
                    registry_version=latest_run.agent_profile_version,
                    policy_version=latest_run.policy_version,
                    details={"reason_code": ErrorCode.OUTCOME_UNKNOWN.value},
                )
                self._store.commit_transition_atomically(
                    run=latest_run,
                    action=latest_action,
                    event=evt,
                )
            return "needs_operator"
        return outcome

    def _reconcile_action_or_preserve_unknown(
        self,
        *,
        action: Action,
        run: Run,
        now: datetime,
    ) -> str:
        executions = self._store.list_tool_executions(action.action_id)
        if not executions:
            self._mark_inconclusive_unknown(
                action=action,
                run=run,
                downstream_key=f"{action.action_id}:{action.idempotency_key}",
                reason="No pre-dispatch downstream execution key was recorded.",
                now=now,
            )
            return "inconclusive"

        latest = executions[-1]
        max_seq = max(e.attempt_sequence for e in executions)

        # Case A: Conclusive execution result was already written before process crash.
        if latest.result_class == ToolResultClass.SUCCEEDED:
            self._finalize_action_and_run_succeeded(
                action=action,
                run=run,
                execution=None,
                event_type="ACTION_RECONCILED_FROM_LOG",
                details={
                    "downstream_idempotency_key": latest.downstream_idempotency_key,
                    "outcome_ref": latest.outcome_ref,
                },
                now=now,
            )
            return "reconciled"

        if latest.result_class == ToolResultClass.DEFINITIVE_FAILURE:
            if action.state == ActionState.EXECUTING:
                action.record_execution_result(
                    result_class=ToolResultClass.DEFINITIVE_FAILURE,
                    now=now,
                    error_code=latest.error_code or ErrorCode.TOOL_FAILURE,
                )
            else:
                action.resolve_unknown_outcome(
                    target=ActionState.FAILED,
                    now=now,
                    error_code=latest.error_code or ErrorCode.TOOL_FAILURE,
                )
            self._transition_run_after_action_failure(
                run=run,
                code=action.failure_code or ErrorCode.TOOL_FAILURE,
                now=now,
            )
            evt = self._build_audit_event(
                run=run,
                action_id=action.action_id,
                event_type="ACTION_RECONCILED_FAILURE",
                now=now,
                details={
                    "downstream_idempotency_key": latest.downstream_idempotency_key,
                    "error_code": (action.failure_code or ErrorCode.TOOL_FAILURE).value,
                },
            )
            self._store.commit_transition_atomically(run=run, action=action, event=evt)
            return "reconciled"

        # Case B: Poll read-only reconciliation lookup by stable downstream idempotency key.
        adapter = self._adapters.get(action.canonical_action.tool)
        reconciled = (
            adapter.reconcile(
                action_id=action.action_id,
                downstream_idempotency_key=latest.downstream_idempotency_key,
            )
            if adapter is not None
            else None
        )
        if reconciled is not None and reconciled.result_class == ToolResultClass.SUCCEEDED:
            rec_record = ToolExecution(
                execution_id=f"exec_rec_{uuid4().hex[:12]}",
                action_id=action.action_id,
                downstream_idempotency_key=latest.downstream_idempotency_key,
                attempt_sequence=max_seq + 1,
                dispatched_at=now,
                responded_at=reconciled.responded_at or now,
                result_class=ToolResultClass.SUCCEEDED,
                outcome_ref=reconciled.outcome_ref,
                error_code=None,
            )
            self._finalize_action_and_run_succeeded(
                action=action,
                run=run,
                execution=rec_record,
                event_type="ACTION_RECONCILED",
                details={
                    "downstream_idempotency_key": latest.downstream_idempotency_key,
                    "outcome_ref": reconciled.outcome_ref,
                },
                now=now,
            )
            return "reconciled"

        # Result could not be proven cleanly -> preserve honest OUTCOME_UNKNOWN evidence.
        self._mark_inconclusive_unknown(
            action=action,
            run=run,
            downstream_key=latest.downstream_idempotency_key,
            reason="Downstream lookup could not confirm whether the write applied.",
            now=now,
        )
        return "inconclusive"

    def _finalize_action_and_run_succeeded(
        self,
        *,
        action: Action,
        run: Run,
        execution: ToolExecution | None,
        event_type: str,
        details: dict[str, object],
        now: datetime,
    ) -> None:
        if action.state == ActionState.EXECUTING:
            action.record_execution_result(
                result_class=ToolResultClass.SUCCEEDED,
                now=now,
            )
        elif action.state in (ActionState.OUTCOME_UNKNOWN, ActionState.NEEDS_OPERATOR):
            action.resolve_unknown_outcome(target=ActionState.SUCCEEDED, now=now)

        if run.state in (
            RunState.RUNNING,
            RunState.NEEDS_RECONCILIATION,
            RunState.NEEDS_OPERATOR,
        ):
            run.transition_to(RunState.SUCCEEDED, now=now)

        evt = self._build_audit_event(
            run=run,
            action_id=action.action_id,
            event_type=event_type,
            now=now,
            details=details,
        )
        self._store.commit_transition_atomically(
            run=run,
            action=action,
            execution=execution,
            event=evt,
        )

    def _mark_inconclusive_unknown(
        self,
        *,
        action: Action,
        run: Run,
        downstream_key: str,
        reason: str,
        now: datetime,
    ) -> None:
        if action.state == ActionState.EXECUTING:
            action.record_execution_result(
                result_class=ToolResultClass.AMBIGUOUS_TIMEOUT,
                now=now,
                error_code=ErrorCode.OUTCOME_UNKNOWN,
            )
        if run.state == RunState.RUNNING:
            run.transition_to(
                RunState.NEEDS_RECONCILIATION,
                now=now,
                failure_code=ErrorCode.OUTCOME_UNKNOWN,
            )
        evt = self._build_audit_event(
            run=run,
            action_id=action.action_id,
            event_type="ACTION_RECONCILIATION_INCONCLUSIVE",
            now=now,
            details={
                "downstream_idempotency_key": downstream_key,
                "action_state": action.state.value,
                "reason": reason,
            },
        )
        self._store.commit_transition_atomically(run=run, action=action, event=evt)

    def _resume_approved_pending_action(
        self,
        *,
        action: Action,
        run: Run,
        approval: Approval,
        now: datetime,
    ) -> str:
        requester = self._resolve_principal(run.principal_id)
        pinned = self._registry.get_profile(run.agent_profile_id, version=run.agent_profile_version)
        active = self._registry.get_profile(run.agent_profile_id, version=None)

        if (
            requester is None
            or pinned is None
            or not pinned.enabled
            or (active is not None and not active.enabled)
        ):
            code = (
                ErrorCode.FORBIDDEN
                if requester is None
                else (ErrorCode.AGENT_PROFILE_NOT_FOUND if pinned is None else ErrorCode.AGENT_PROFILE_DISABLED)
            )
            self._block_resumed_action(action=action, run=run, approval=approval, code=code, now=now)
            return "blocked"

        if self._expense_store is not None and action.canonical_action.resource_version is not None:
            claim_id = action.canonical_action.target.get("claim_id")
            if isinstance(claim_id, str) and claim_id:
                claim = self._expense_store.get_claim(claim_id)
                if claim is None or claim.resource_version != action.canonical_action.resource_version:
                    self._block_resumed_action(
                        action=action,
                        run=run,
                        approval=approval,
                        code=ErrorCode.APPROVAL_MISMATCH,
                        now=now,
                    )
                    return "blocked"

        approver_ctx = (
            self._resolve_principal(approval.approver_id) if approval.approver_id else None
        )
        if approver_ctx is None or "approver" not in approver_ctx.roles:
            self._block_resumed_action(
                action=action,
                run=run,
                approval=approval,
                code=ErrorCode.FORBIDDEN,
                now=now,
                reason="Approver identity could not be verified from server records.",
            )
            return "blocked"

        outcome = self._pep.revalidate_approved_action(
            run=run,
            principal=requester,
            registration=pinned,
            action=action,
            approval=approval,
            approver_roles=approver_ctx.roles,
            now=now,
        )
        if outcome.error_code is not None or outcome.authorization is None:
            return "blocked"

        exec_res = self._executor.execute(
            action=outcome.action,
            authorization=outcome.authorization,
            principal=requester,
            correlation_id=run.correlation_id,
            policy_version=run.policy_version,
            now=now,
        )
        self._sync_run_from_execution(run=run, action=exec_res.action, now=now)
        return "dispatched"

    def _resume_authorized_action(
        self,
        *,
        action: Action,
        run: Run,
        approval: Approval | None,
        now: datetime,
    ) -> str:
        requester = self._resolve_principal(run.principal_id)
        pinned = self._registry.get_profile(run.agent_profile_id, version=run.agent_profile_version)
        active = self._registry.get_profile(run.agent_profile_id, version=None)
        if (
            requester is None
            or pinned is None
            or not pinned.enabled
            or (active is not None and not active.enabled)
        ):
            code = (
                ErrorCode.FORBIDDEN
                if requester is None
                else (
                    ErrorCode.AGENT_PROFILE_NOT_FOUND
                    if pinned is None
                    else ErrorCode.AGENT_PROFILE_DISABLED
                )
            )
            action.mark_dependency_failed(code=code, now=now)
            if approval is not None and approval.status in (
                ApprovalState.PENDING,
                ApprovalState.APPROVED,
            ):
                approval.invalidate()
            self._transition_run_after_action_failure(run=run, code=code, now=now)
            evt = self._build_audit_event(
                run=run,
                action_id=action.action_id,
                event_type="RECOVERY_REVALIDATION_BLOCKED",
                now=now,
                details={"reason_code": code.value},
            )
            self._store.commit_transition_atomically(
                run=run,
                action=action,
                approval=approval,
                event=evt,
            )
            return "blocked"

        approver_roles: frozenset[str] = frozenset()
        if approval is not None:
            approver_ctx = (
                self._resolve_principal(approval.approver_id) if approval.approver_id else None
            )
            if approver_ctx is None or "approver" not in approver_ctx.roles:
                action.mark_dependency_failed(code=ErrorCode.FORBIDDEN, now=now)
                if approval.status in (ApprovalState.PENDING, ApprovalState.APPROVED):
                    approval.invalidate()
                self._transition_run_after_action_failure(run=run, code=ErrorCode.FORBIDDEN, now=now)
                evt = self._build_audit_event(
                    run=run,
                    action_id=action.action_id,
                    event_type="RECOVERY_REVALIDATION_BLOCKED",
                    now=now,
                    details={
                        "reason_code": ErrorCode.FORBIDDEN.value,
                        "reason": "Approver identity could not be verified from server records.",
                    },
                )
                self._store.commit_transition_atomically(
                    run=run,
                    action=action,
                    approval=approval,
                    event=evt,
                )
                return "blocked"
            approver_roles = approver_ctx.roles

        try:
            outcome = self._pep.reauthorize_authorized_action(
                run=run,
                principal=requester,
                registration=pinned,
                action=action,
                approval=approval,
                approver_roles=approver_roles,
                now=now,
            )
        except DomainViolationError as exc:
            action.mark_dependency_failed(code=exc.code, now=now)
            self._transition_run_after_action_failure(run=run, code=exc.code, now=now)
            evt = self._build_audit_event(
                run=run,
                action_id=action.action_id,
                event_type="RECOVERY_REVALIDATION_BLOCKED",
                now=now,
                details={"reason_code": exc.code.value},
            )
            self._store.commit_transition_atomically(
                run=run,
                action=action,
                approval=approval,
                event=evt,
            )
            return "blocked"

        if outcome.error_code is not None or outcome.authorization is None:
            return "blocked"

        exec_res = self._executor.execute(
            action=outcome.action,
            authorization=outcome.authorization,
            principal=requester,
            correlation_id=run.correlation_id,
            policy_version=run.policy_version,
            now=now,
        )
        self._sync_run_from_execution(run=run, action=exec_res.action, now=now)
        return "dispatched"

    def _block_resumed_action(
        self,
        *,
        action: Action,
        run: Run,
        approval: Approval | None,
        code: ErrorCode,
        now: datetime,
        reason: str | None = None,
    ) -> None:
        if approval is not None and approval.status in (
            ApprovalState.PENDING,
            ApprovalState.APPROVED,
        ):
            approval.invalidate()
        if action.state == ActionState.PENDING_APPROVAL:
            action.mark_rejected_or_invalidated(code=code, now=now)
        self._transition_run_after_action_failure(run=run, code=code, now=now)
        details: dict[str, object] = {"reason_code": code.value}
        if reason is not None:
            details["reason"] = reason
        evt = self._build_audit_event(
            run=run,
            action_id=action.action_id,
            event_type="RECOVERY_REVALIDATION_BLOCKED",
            now=now,
            details=details,
        )
        self._store.commit_transition_atomically(
            run=run,
            action=action,
            approval=approval,
            event=evt,
        )

    def _sync_run_from_execution(self, *, run: Run, action: Action, now: datetime) -> None:
        if action.state == ActionState.SUCCEEDED and run.state == RunState.RUNNING:
            run.transition_to(RunState.SUCCEEDED, now=now)
        elif action.state == ActionState.OUTCOME_UNKNOWN and run.state == RunState.RUNNING:
            run.transition_to(
                RunState.NEEDS_RECONCILIATION,
                now=now,
                failure_code=ErrorCode.OUTCOME_UNKNOWN,
            )
        elif action.state == ActionState.FAILED and run.state == RunState.RUNNING:
            run.transition_to(
                RunState.FAILED,
                now=now,
                failure_code=action.failure_code or ErrorCode.TOOL_FAILURE,
            )
        else:
            return
        self._store.save_run(run)

    @staticmethod
    def _transition_run_after_action_failure(*, run: Run, code: ErrorCode, now: datetime) -> None:
        if run.state in (
            RunState.RUNNING,
            RunState.WAITING_FOR_APPROVAL,
            RunState.NEEDS_RECONCILIATION,
        ):
            target = (
                RunState.DENIED
                if code in (ErrorCode.APPROVAL_MISMATCH, ErrorCode.APPROVAL_EXPIRED, ErrorCode.FORBIDDEN)
                else RunState.FAILED
            )
            run.transition_to(target, now=now, failure_code=code)

    def _resolve_principal(self, principal_id: str) -> PrincipalContext | None:
        stored = self._store.get_principal(principal_id)
        if stored is not None:
            return stored
        if self._principal_resolver is not None:
            return self._principal_resolver(principal_id)
        return None

    def _build_audit_event(
        self,
        *,
        run: Run,
        action_id: str | None,
        event_type: str,
        now: datetime,
        details: dict[str, object],
    ) -> AuditEvent:
        return AuditEvent(
            event_id=f"evt_{uuid4().hex[:16]}",
            run_id=run.run_id,
            action_id=action_id,
            event_type=event_type,
            actor_type="system",
            actor_id="RECOVERY_SCANNER",
            timestamp=now,
            correlation_id=run.correlation_id,
            build_version=self._build_version,
            registry_version=run.agent_profile_version,
            policy_version=run.policy_version,
            details=details,
        )
