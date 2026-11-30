"""Application service for durable approval inspection, decisions, and revalidation."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from app.domain.entities import (
    Action,
    Approval,
    AuditEvent,
    AuthorizationDecision,
    PrincipalContext,
    Run,
)
from app.domain.ports import AgentRegistryPort, TelemetryPort, WorkflowStorePort
from app.domain.states import ActionState, ApprovalState, DomainViolationError, ErrorCode, RunState
from app.policy.executor import ActionExecutor
from app.policy.pep import PolicyEnforcementPoint
from app.tools.expense_store import ExpenseStorePort

_DEFAULT_LIST_LIMIT = 50
PrincipalResolverFn = Callable[[str], PrincipalContext | None]


@dataclass(frozen=True)
class ApprovalView:
    """Normalized action + approval record returned by read APIs."""

    approval: Approval
    action: Action
    decision: AuthorizationDecision | None


@dataclass(frozen=True)
class ApprovalDecisionOutcome:
    """Result returned by decide_approval without overclaiming tool execution."""

    approval: Approval
    action: Action
    run: Run
    replayed: bool = False


def _require_approver(principal: PrincipalContext) -> None:
    if "approver" not in principal.roles:
        raise DomainViolationError(
            ErrorCode.FORBIDDEN,
            "Approver role is required to inspect or decide approvals.",
        )


class ApprovalWorkflowService:
    """Enforces role checks, atomic one-time transitions, and pre-dispatch revalidation."""

    def __init__(
        self,
        *,
        store: WorkflowStorePort,
        registry: AgentRegistryPort,
        pep: PolicyEnforcementPoint,
        build_version: str,
        executor: ActionExecutor | None = None,
        expense_store: ExpenseStorePort | None = None,
        principal_resolver: PrincipalResolverFn | None = None,
        telemetry: TelemetryPort | None = None,
    ) -> None:
        self._store = store
        self._registry = registry
        self._pep = pep
        self._build_version = build_version
        self._executor = executor
        self._expense_store = expense_store
        self._principal_resolver = principal_resolver
        self._telemetry = telemetry

    def list_approvals(
        self,
        *,
        principal: PrincipalContext,
        status: ApprovalState | None = ApprovalState.PENDING,
        limit: int = _DEFAULT_LIST_LIMIT,
        offset: int = 0,
    ) -> tuple[list[ApprovalView], int]:
        """List approvals visible within the authorized approver's tenant scope."""
        _require_approver(principal)
        rows, total = self._store.list_approvals_scoped(
            tenant_id=principal.tenant_id,
            status=status,
            limit=limit,
            offset=offset,
        )
        return [
            ApprovalView(approval=apr, action=act, decision=dec) for apr, act, dec in rows
        ], total

    def get_approval(
        self,
        *,
        principal: PrincipalContext,
        approval_id: str,
    ) -> ApprovalView:
        """Inspect one approval with exact normalized action, target, arguments, and digest."""
        _require_approver(principal)
        found = self._store.get_approval_with_context(approval_id)
        if found is None:
            raise DomainViolationError(
                ErrorCode.NOT_FOUND,
                f"Approval '{approval_id}' was not found.",
            )
        approval, action, run, decision = found
        if run.tenant_id != principal.tenant_id:
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "Approval belongs to another tenant scope.",
            )
        return ApprovalView(approval=approval, action=action, decision=decision)

    def decide_approval(
        self,
        *,
        principal: PrincipalContext,
        approval_id: str,
        decision: ApprovalState,
        comment: str | None,
        correlation_id: str,
        now: datetime | None = None,
    ) -> ApprovalDecisionOutcome:
        """Apply one-time APPROVE/REJECT decision, revalidate context/policy, and dispatch if allowed."""
        _require_approver(principal)
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)

        approval, action, run, replayed, expired_just_now = self._store.decide_approval_atomically(
            approval_id=approval_id,
            decision=decision,
            approver=principal,
            comment=comment,
            build_version=self._build_version,
            now=utc_now,
        )
        if expired_just_now:
            self._emit_telemetry(
                AuditEvent(
                    event_id=f"evt_{uuid4().hex[:16]}",
                    run_id=run.run_id,
                    action_id=action.action_id,
                    event_type="APPROVAL_EXPIRED",
                    actor_type="system",
                    actor_id="APPROVAL_SERVICE",
                    timestamp=utc_now,
                    correlation_id=correlation_id,
                    build_version=self._build_version,
                    registry_version=run.agent_profile_version,
                    policy_version=run.policy_version,
                    details={
                        "approval_id": approval.approval_id,
                        "reason_code": ErrorCode.APPROVAL_EXPIRED.value,
                    },
                )
            )
            raise DomainViolationError(
                ErrorCode.APPROVAL_EXPIRED,
                "Approval expired before human decision could be applied.",
            )
        self._emit_telemetry(
            AuditEvent(
                event_id=f"evt_{uuid4().hex[:16]}",
                run_id=run.run_id,
                action_id=action.action_id,
                event_type=f"APPROVAL_{approval.status.value}",
                actor_type="principal",
                actor_id=principal.principal_id,
                timestamp=utc_now,
                correlation_id=correlation_id,
                build_version=self._build_version,
                registry_version=run.agent_profile_version,
                policy_version=run.policy_version,
                details={
                    "approval_id": approval.approval_id,
                    "state": approval.status.value,
                    "replayed": replayed,
                },
            )
        )
        if replayed or decision == ApprovalState.REJECTED:
            return ApprovalDecisionOutcome(
                approval=approval,
                action=action,
                run=run,
                replayed=replayed,
            )

        # First transition PENDING -> APPROVED: revalidate all bindings before any tool dispatch.
        requester_principal = self._resolve_requester(run.principal_id, approval.requester_principal_id)
        pinned_profile = self._registry.get_profile(
            run.agent_profile_id,
            version=run.agent_profile_version,
        )
        active_profile = self._registry.get_profile(run.agent_profile_id, version=None)

        if pinned_profile is None:
            self._invalidate_and_fail(
                run=run,
                action=action,
                approval=approval,
                actor_id="AGENT_REGISTRY",
                code=ErrorCode.AGENT_PROFILE_NOT_FOUND,
                reason="Pinned agent profile version was removed.",
                correlation_id=correlation_id,
                now=utc_now,
            )
            raise DomainViolationError(
                ErrorCode.AGENT_PROFILE_NOT_FOUND,
                "Pinned agent profile version is unavailable.",
            )

        if not pinned_profile.enabled or (active_profile is not None and not active_profile.enabled):
            self._invalidate_and_fail(
                run=run,
                action=action,
                approval=approval,
                actor_id="AGENT_REGISTRY",
                code=ErrorCode.AGENT_PROFILE_DISABLED,
                reason="Agent profile is disabled or revoked before execution.",
                correlation_id=correlation_id,
                now=utc_now,
            )
            raise DomainViolationError(
                ErrorCode.AGENT_PROFILE_DISABLED,
                "Agent profile is disabled; approved execution was blocked.",
            )

        recomputed_digest = action.canonical_action.compute_digest(
            action_id=action.action_id,
            principal_id=requester_principal.principal_id,
            tenant_id=requester_principal.tenant_id,
            agent_profile_id=pinned_profile.profile_id,
            agent_profile_version=pinned_profile.profile_version,
        )
        if recomputed_digest != action.action_digest or recomputed_digest != approval.action_digest:
            self._invalidate_and_fail(
                run=run,
                action=action,
                approval=approval,
                actor_id="APPROVAL_REVALIDATOR",
                code=ErrorCode.APPROVAL_MISMATCH,
                reason="Recomputed canonical action digest does not match approval digest.",
                correlation_id=correlation_id,
                now=utc_now,
            )
            raise DomainViolationError(
                ErrorCode.APPROVAL_MISMATCH,
                "Approved action digest mismatch blocked execution.",
            )

        if self._expense_store is not None and action.canonical_action.resource_version is not None:
            claim_id = action.canonical_action.target.get("claim_id")
            if isinstance(claim_id, str) and claim_id:
                current_claim = self._expense_store.get_claim(claim_id)
                if (
                    current_claim is None
                    or current_claim.resource_version != action.canonical_action.resource_version
                ):
                    self._invalidate_and_fail(
                        run=run,
                        action=action,
                        approval=approval,
                        actor_id="APPROVAL_REVALIDATOR",
                        code=ErrorCode.APPROVAL_MISMATCH,
                        reason="Target resource version changed after approval request.",
                        correlation_id=correlation_id,
                        now=utc_now,
                    )
                    raise DomainViolationError(
                        ErrorCode.APPROVAL_MISMATCH,
                        "Target resource changed since approval was requested.",
                    )

        outcome = self._pep.revalidate_approved_action(
            run=run,
            principal=requester_principal,
            registration=pinned_profile,
            action=action,
            approval=approval,
            approver_roles=principal.roles,
            now=utc_now,
        )
        if outcome.error_code is not None or outcome.authorization is None:
            raise DomainViolationError(
                outcome.error_code or ErrorCode.CONFLICT,
                f"Pre-dispatch revalidation blocked execution ({(outcome.error_code or ErrorCode.CONFLICT).value}).",
            )

        if self._executor is None:
            return ApprovalDecisionOutcome(
                approval=approval,
                action=outcome.action,
                run=run,
                replayed=False,
            )

        exec_result = self._executor.execute(
            action=outcome.action,
            authorization=outcome.authorization,
            principal=requester_principal,
            correlation_id=correlation_id,
            policy_version=run.policy_version,
            now=utc_now,
        )
        final_action = exec_result.action
        self._sync_run_after_execution(run=run, action=final_action, now=utc_now)
        return ApprovalDecisionOutcome(
            approval=approval,
            action=final_action,
            run=run,
            replayed=False,
        )

    def _resolve_requester(self, run_principal_id: str, approval_requester_id: str) -> PrincipalContext:
        if run_principal_id != approval_requester_id:
            raise DomainViolationError(
                ErrorCode.APPROVAL_MISMATCH,
                "Approval requester no longer matches Run principal.",
            )
        stored = self._store.get_principal(run_principal_id)
        if stored is not None:
            return stored
        if self._principal_resolver is not None:
            resolved = self._principal_resolver(run_principal_id)
            if resolved is not None:
                return resolved
        raise DomainViolationError(
            ErrorCode.FORBIDDEN,
            "Requester principal could not be verified from server records.",
        )

    def _invalidate_and_fail(
        self,
        *,
        run: Run,
        action: Action,
        approval: Approval,
        actor_id: str,
        code: ErrorCode,
        reason: str,
        correlation_id: str,
        now: datetime,
    ) -> None:
        if approval.status in (ApprovalState.PENDING, ApprovalState.APPROVED):
            approval.invalidate()
        if action.state == ActionState.PENDING_APPROVAL:
            action.mark_rejected_or_invalidated(code=code, now=now)
        if run.state == RunState.WAITING_FOR_APPROVAL:
            target_run_state = (
                RunState.DENIED
                if code in (ErrorCode.APPROVAL_MISMATCH, ErrorCode.CAPABILITY_NOT_REGISTERED, ErrorCode.FORBIDDEN)
                else RunState.FAILED
            )
            run.transition_to(target_run_state, now=now, failure_code=code)
        event = AuditEvent(
            event_id=f"evt_{uuid4().hex[:16]}",
            run_id=run.run_id,
            action_id=action.action_id,
            event_type="APPROVAL_REVALIDATION_BLOCKED",
            actor_type="system",
            actor_id=actor_id,
            timestamp=now,
            correlation_id=correlation_id,
            build_version=self._build_version,
            registry_version=run.agent_profile_version,
            policy_version=run.policy_version,
            details={"reason_code": code.value, "reason": reason},
        )
        self._store.commit_transition_atomically(
            run=run,
            action=action,
            approval=approval,
            event=event,
        )
        self._emit_telemetry(event)

    def _emit_telemetry(self, event: AuditEvent) -> None:
        if self._telemetry is not None:
            self._telemetry.record_event(event)

    def _sync_run_after_execution(self, *, run: Run, action: Action, now: datetime) -> None:
        if action.state == ActionState.SUCCEEDED:
            run.transition_to(RunState.SUCCEEDED, now=now)
        elif action.state == ActionState.OUTCOME_UNKNOWN:
            run.transition_to(RunState.NEEDS_RECONCILIATION, now=now, failure_code=ErrorCode.OUTCOME_UNKNOWN)
        elif action.state == ActionState.FAILED:
            run.transition_to(
                RunState.FAILED,
                now=now,
                failure_code=action.failure_code or ErrorCode.TOOL_FAILURE,
            )
        else:
            return
        self._store.save_run(run)
