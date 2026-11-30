"""Policy Enforcement Point (PEP) mediating all proposals and approvals."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.domain.entities import (
    Action,
    AgentRegistration,
    Approval,
    AuditEvent,
    AuthorizationDecision,
    CanonicalAction,
    ExecutionAuthorization,
    ModelProposalCandidate,
    PolicyInput,
    PrincipalContext,
    Run,
)
from app.domain.ports import PersistencePort, PolicyDecisionPort, TelemetryPort
from app.domain.states import (
    ActionState,
    ApprovalState,
    DecisionOutcome,
    DomainViolationError,
    ErrorCode,
    RunState,
)
from app.policy.executor import AuthorizationSealAuthority
from app.policy.normalizer import validate_and_canonicalize_proposal
from app.registry.capability_gate import evaluate_agent_capability

# Explicitly supported obligation identifiers. Any unknown/unmet obligation fails closed.
SUPPORTED_ALLOW_OBLIGATIONS: frozenset[str] = frozenset({"audit_redact"})
SUPPORTED_APPROVAL_OBLIGATIONS: frozenset[str] = frozenset({"human_approval", "audit_redact"})

DEFAULT_APPROVAL_TTL = timedelta(minutes=15)


@dataclass(frozen=True)
class GatewayOutcome:
    """Structured result emitted by PolicyEnforcementPoint after all checks/transitions."""

    action: Action
    decision: AuthorizationDecision | None
    approval: Approval | None
    authorization: ExecutionAuthorization | None
    error_code: ErrorCode | None = None


class PolicyEnforcementPoint:
    """Single enforceable backend gateway before any Executor or tool invocation."""

    def __init__(
        self,
        *,
        policy_client: PolicyDecisionPort,
        authority: AuthorizationSealAuthority,
        build_version: str,
        persistence: PersistencePort | None = None,
        telemetry: TelemetryPort | None = None,
        approval_ttl: timedelta = DEFAULT_APPROVAL_TTL,
    ) -> None:
        self._policy_client = policy_client
        self._authority = authority
        self._build_version = build_version
        self._persistence = persistence
        self._telemetry = telemetry
        self._approval_ttl = approval_ttl

    def evaluate_proposal(
        self,
        *,
        run: Run,
        principal: PrincipalContext,
        registration: AgentRegistration,
        candidate: ModelProposalCandidate,
        idempotency_key: str,
        now: datetime | None = None,
        action_id: str | None = None,
    ) -> GatewayOutcome:
        """Execute validation -> capability gate -> OPA PDP -> obligations -> outcome."""
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        resolved_action_id = action_id or f"act_{uuid4().hex[:16]}"

        if run.state != RunState.RUNNING:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                f"Cannot evaluate action while Run is in state {run.state.value}.",
            )
        if run.principal_id != principal.principal_id or run.tenant_id != principal.tenant_id:
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "Principal context does not match Run owner scope.",
            )
        if (
            registration.profile_id != run.agent_profile_id
            or registration.profile_version != run.agent_profile_version
        ):
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                "Agent registration does not match pinned Run profile version.",
            )

        # Step 1: Strict schema validation & canonicalization before capability/OPA checks.
        try:
            canonical_action = validate_and_canonicalize_proposal(
                candidate=candidate,
                principal=principal,
            )
        except DomainViolationError as exc:
            failed_action = Action(
                action_id=resolved_action_id,
                run_id=run.run_id,
                canonical_action=CanonicalAction(
                    tool=candidate.tool.strip() if isinstance(candidate.tool, str) and candidate.tool.strip() else "_invalid_tool",
                    target={},
                    arguments={},
                ),
                action_digest=f"invalid:{resolved_action_id}",
                idempotency_key=idempotency_key,
                created_at=utc_now,
                updated_at=utc_now,
                state=ActionState.PROPOSED,
            )
            failed_action.mark_validation_failed(code=exc.code, now=utc_now)
            if self._persistence is not None:
                self._persistence.save_action(failed_action)
            self._audit(
                run_id=run.run_id,
                action_id=failed_action.action_id,
                event_type="ACTION_VALIDATION_FAILED",
                actor_type="system",
                actor_id="PEP_NORMALIZER",
                timestamp=utc_now,
                correlation_id=run.correlation_id,
                registry_version=registration.profile_version,
                policy_version=None,
                details={"reason_code": exc.code.value, "tool": failed_action.canonical_action.tool},
            )
            return GatewayOutcome(
                action=failed_action,
                decision=None,
                approval=None,
                authorization=None,
                error_code=exc.code,
            )

        digest = canonical_action.compute_digest(
            action_id=resolved_action_id,
            principal_id=principal.principal_id,
            tenant_id=principal.tenant_id,
            agent_profile_id=registration.profile_id,
            agent_profile_version=registration.profile_version,
        )
        action = Action(
            action_id=resolved_action_id,
            run_id=run.run_id,
            canonical_action=canonical_action,
            action_digest=digest,
            idempotency_key=idempotency_key,
            created_at=utc_now,
            updated_at=utc_now,
            state=ActionState.PROPOSED,
        )
        action.mark_validated(now=utc_now)
        if self._persistence is not None:
            self._persistence.save_action(action)

        # Step 2: Independent registered-agent capability gate (skips OPA if missing).
        cap_check = evaluate_agent_capability(registration=registration, action=action, now=utc_now)
        if not cap_check.allowed:
            if cap_check.decision is None:
                raise DomainViolationError(
                    ErrorCode.CONFLICT,
                    "Capability denial lacked AGENT_REGISTRY decision.",
                )
            action.apply_authorization_decision(cap_check.decision, now=utc_now)
            run.transition_to(
                RunState.DENIED,
                now=utc_now,
                failure_code=ErrorCode.CAPABILITY_NOT_REGISTERED,
            )
            self._persist_and_audit(
                run=run,
                action=action,
                decision=cap_check.decision,
                event_type="ACTION_CAPABILITY_DENIED",
                actor_id="AGENT_REGISTRY",
                now=utc_now,
                registry_version=registration.profile_version,
            )
            return GatewayOutcome(
                action=action,
                decision=cap_check.decision,
                approval=None,
                authorization=None,
                error_code=ErrorCode.CAPABILITY_NOT_REGISTERED,
            )

        # Step 3: Evaluate OPA policy with server-derived canonical PolicyInput.
        policy_input = PolicyInput(
            principal_id=principal.principal_id,
            roles=principal.roles,
            tenant_id=principal.tenant_id,
            agent_profile_id=registration.profile_id,
            agent_profile_version=registration.profile_version,
            policy_bundle_ref=registration.policy_bundle_ref,
            action_id=action.action_id,
            canonical_action=canonical_action,
            action_digest=action.action_digest,
        )
        return self._evaluate_opa_and_apply(
            run=run,
            principal=principal,
            registration=registration,
            action=action,
            policy_input=policy_input,
            now=utc_now,
            approval=None,
        )

    def revalidate_approved_action(
        self,
        *,
        run: Run,
        principal: PrincipalContext,
        registration: AgentRegistration,
        action: Action,
        approval: Approval,
        approver_roles: frozenset[str] = frozenset(),
        now: datetime | None = None,
    ) -> GatewayOutcome:
        """Revalidate approval binding/expiry, capability, and current OPA policy before dispatch."""
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)

        if action.state != ActionState.PENDING_APPROVAL:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                f"Revalidation requires Action in PENDING_APPROVAL, got {action.state.value}.",
            )
        if run.state != RunState.WAITING_FOR_APPROVAL:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                f"Revalidation requires Run in WAITING_FOR_APPROVAL, got {run.state.value}.",
            )
        if approval.action_id != action.action_id or approval.run_id != run.run_id:
            raise DomainViolationError(
                ErrorCode.APPROVAL_MISMATCH,
                "Approval does not belong to this Action or Run.",
            )

        try:
            approval.verify_for_execution(
                action_digest=action.action_digest,
                requester_principal_id=principal.principal_id,
                agent_profile_id=registration.profile_id,
                agent_profile_version=registration.profile_version,
                policy_version=run.policy_version,
                now=utc_now,
            )
        except DomainViolationError as exc:
            if exc.code == ErrorCode.APPROVAL_EXPIRED:
                action.mark_expired(now=utc_now)
            else:
                action.mark_rejected_or_invalidated(code=exc.code, now=utc_now)
            run.transition_to(RunState.DENIED, now=utc_now, failure_code=exc.code)
            if self._persistence is not None:
                self._persistence.save_approval(approval)
                self._persistence.save_action(action)
                self._persistence.save_run(run)
            self._audit(
                run_id=run.run_id,
                action_id=action.action_id,
                event_type="APPROVAL_REVALIDATION_BLOCKED",
                actor_type="system",
                actor_id="PEP",
                timestamp=utc_now,
                correlation_id=run.correlation_id,
                registry_version=registration.profile_version,
                policy_version=run.policy_version,
                details={"reason_code": exc.code.value},
            )
            return GatewayOutcome(
                action=action,
                decision=None,
                approval=approval,
                authorization=None,
                error_code=exc.code,
            )

        if not registration.has_capability(action.canonical_action.tool):
            # Defensive fail-closed re-check if capability is ever absent on revalidation.
            action.mark_rejected_or_invalidated(
                code=ErrorCode.CAPABILITY_NOT_REGISTERED,
                now=utc_now,
            )
            approval.invalidate()
            run.transition_to(
                RunState.DENIED,
                now=utc_now,
                failure_code=ErrorCode.CAPABILITY_NOT_REGISTERED,
            )
            if self._persistence is not None:
                self._persistence.save_approval(approval)
                self._persistence.save_action(action)
                self._persistence.save_run(run)
            return GatewayOutcome(
                action=action,
                decision=None,
                approval=approval,
                authorization=None,
                error_code=ErrorCode.CAPABILITY_NOT_REGISTERED,
            )

        policy_input = PolicyInput(
            principal_id=principal.principal_id,
            roles=principal.roles,
            tenant_id=principal.tenant_id,
            agent_profile_id=registration.profile_id,
            agent_profile_version=registration.profile_version,
            policy_bundle_ref=registration.policy_bundle_ref,
            action_id=action.action_id,
            canonical_action=action.canonical_action,
            action_digest=action.action_digest,
            approval_id=approval.approval_id,
            approver_id=approval.approver_id,
            approver_roles=approver_roles,
            approval_state=approval.status,
            approval_expires_at=approval.expires_at,
        )
        return self._evaluate_opa_and_apply(
            run=run,
            principal=principal,
            registration=registration,
            action=action,
            policy_input=policy_input,
            now=utc_now,
            approval=approval,
        )

    def reauthorize_authorized_action(
        self,
        *,
        run: Run,
        principal: PrincipalContext,
        registration: AgentRegistration,
        action: Action,
        approval: Approval | None = None,
        approver_roles: frozenset[str] = frozenset(),
        now: datetime | None = None,
    ) -> GatewayOutcome:
        """Revalidate capability, optional approval binding, and OPA before post-restart dispatch."""
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        if action.state != ActionState.AUTHORIZED:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                f"Reauthorization requires Action in AUTHORIZED, got {action.state.value}.",
            )
        if not registration.has_capability(action.canonical_action.tool):
            action.apply_authorization_decision(
                evaluate_agent_capability(registration=registration, action=action, now=utc_now).decision,  # type: ignore[arg-type]
                now=utc_now,
            )
            run.transition_to(
                RunState.DENIED,
                now=utc_now,
                failure_code=ErrorCode.CAPABILITY_NOT_REGISTERED,
            )
            if self._persistence is not None:
                self._persistence.save_action(action)
                self._persistence.save_run(run)
            return GatewayOutcome(
                action=action,
                decision=None,
                approval=approval,
                authorization=None,
                error_code=ErrorCode.CAPABILITY_NOT_REGISTERED,
            )

        if approval is not None:
            approval.verify_for_execution(
                action_digest=action.action_digest,
                requester_principal_id=principal.principal_id,
                agent_profile_id=registration.profile_id,
                agent_profile_version=registration.profile_version,
                policy_version=run.policy_version,
                now=utc_now,
            )

        policy_input = PolicyInput(
            principal_id=principal.principal_id,
            roles=principal.roles,
            tenant_id=principal.tenant_id,
            agent_profile_id=registration.profile_id,
            agent_profile_version=registration.profile_version,
            policy_bundle_ref=registration.policy_bundle_ref,
            action_id=action.action_id,
            canonical_action=action.canonical_action,
            action_digest=action.action_digest,
            approval_id=approval.approval_id if approval is not None else None,
            approver_id=approval.approver_id if approval is not None else None,
            approver_roles=approver_roles if approval is not None else frozenset(),
            approval_state=approval.status if approval is not None else None,
            approval_expires_at=approval.expires_at if approval is not None else None,
        )
        return self._evaluate_opa_and_apply(
            run=run,
            principal=principal,
            registration=registration,
            action=action,
            policy_input=policy_input,
            now=utc_now,
            approval=approval,
        )

    def _evaluate_opa_and_apply(
        self,
        *,
        run: Run,
        principal: PrincipalContext,
        registration: AgentRegistration,
        action: Action,
        policy_input: PolicyInput,
        now: datetime,
        approval: Approval | None,
    ) -> GatewayOutcome:
        try:
            decision = self._policy_client.evaluate(
                action_id=action.action_id,
                input_digest=action.action_digest,
                policy_input=policy_input,
            )
        except DomainViolationError as exc:
            # OPA transport error, timeout, undefined result, or malformed payload -> FAILED (not DENIED).
            action.mark_dependency_failed(code=exc.code, now=now)
            run.transition_to(RunState.FAILED, now=now, failure_code=exc.code)
            if self._persistence is not None:
                self._persistence.save_action(action)
                self._persistence.save_run(run)
            self._audit(
                run_id=run.run_id,
                action_id=action.action_id,
                event_type="POLICY_DEPENDENCY_FAILURE",
                actor_type="system",
                actor_id="OPA_PEP",
                timestamp=now,
                correlation_id=run.correlation_id,
                registry_version=registration.profile_version,
                policy_version=run.policy_version,
                details={"error_code": exc.code.value},
            )
            return GatewayOutcome(
                action=action,
                decision=None,
                approval=approval,
                authorization=None,
                error_code=exc.code,
            )

        if decision.decision == DecisionOutcome.DENY:
            if approval is not None and approval.status == ApprovalState.APPROVED:
                approval.invalidate()
                if self._persistence is not None:
                    self._persistence.save_approval(approval)
            action.apply_authorization_decision(decision, now=now)
            run.transition_to(RunState.DENIED, now=now, failure_code=ErrorCode.FORBIDDEN)
            self._persist_and_audit(
                run=run,
                action=action,
                decision=decision,
                event_type="ACTION_POLICY_DENIED",
                actor_id="OPA",
                now=now,
                registry_version=registration.profile_version,
            )
            return GatewayOutcome(
                action=action,
                decision=decision,
                approval=approval,
                authorization=None,
                error_code=ErrorCode.FORBIDDEN,
            )

        if decision.decision == DecisionOutcome.REQUIRE_APPROVAL:
            if approval is not None:
                # Revalidation still returned REQUIRE_APPROVAL -> fail closed, do NOT execute.
                approval.invalidate()
                action.mark_dependency_failed(code=ErrorCode.CONFLICT, now=now)
                run.transition_to(RunState.FAILED, now=now, failure_code=ErrorCode.CONFLICT)
                if self._persistence is not None:
                    self._persistence.save_approval(approval)
                    self._persistence.save_decision(decision)
                    self._persistence.save_action(action)
                    self._persistence.save_run(run)
                return GatewayOutcome(
                    action=action,
                    decision=decision,
                    approval=approval,
                    authorization=None,
                    error_code=ErrorCode.CONFLICT,
                )

            unsupported = set(decision.obligations) - SUPPORTED_APPROVAL_OBLIGATIONS
            if unsupported:
                action.mark_dependency_failed(code=ErrorCode.POLICY_UNDEFINED, now=now)
                run.transition_to(RunState.FAILED, now=now, failure_code=ErrorCode.POLICY_UNDEFINED)
                if self._persistence is not None:
                    self._persistence.save_decision(decision)
                    self._persistence.save_action(action)
                    self._persistence.save_run(run)
                return GatewayOutcome(
                    action=action,
                    decision=decision,
                    approval=None,
                    authorization=None,
                    error_code=ErrorCode.POLICY_UNDEFINED,
                )

            new_approval = Approval(
                approval_id=f"apr_{uuid4().hex[:16]}",
                action_id=action.action_id,
                run_id=run.run_id,
                action_digest=action.action_digest,
                requester_principal_id=principal.principal_id,
                agent_profile_id=registration.profile_id,
                agent_profile_version=registration.profile_version,
                policy_version=decision.policy_version or run.policy_version,
                created_at=now,
                expires_at=now + self._approval_ttl,
            )
            action.apply_authorization_decision(
                decision,
                now=now,
                approval_id=new_approval.approval_id,
            )
            run.transition_to(
                RunState.WAITING_FOR_APPROVAL,
                now=now,
                pending_approval_id=new_approval.approval_id,
            )
            if self._persistence is not None:
                self._persistence.save_decision(decision)
                self._persistence.save_approval(new_approval)
                self._persistence.save_action(action)
                self._persistence.save_run(run)
            self._audit(
                run_id=run.run_id,
                action_id=action.action_id,
                event_type="ACTION_APPROVAL_REQUIRED",
                actor_type="system",
                actor_id="OPA_PEP",
                timestamp=now,
                correlation_id=run.correlation_id,
                registry_version=registration.profile_version,
                policy_version=decision.policy_version,
                details={
                    "decision_id": decision.decision_id,
                    "approval_id": new_approval.approval_id,
                    "reason_code": decision.reason_code,
                    "tool": action.canonical_action.tool,
                    "obligations": list(decision.obligations),
                },
            )
            return GatewayOutcome(
                action=action,
                decision=decision,
                approval=new_approval,
                authorization=None,
                error_code=None,
            )

        # DecisionOutcome.ALLOW -> verify all obligations are known and enforceable before minting auth.
        unsupported_allow = set(decision.obligations) - SUPPORTED_ALLOW_OBLIGATIONS
        if unsupported_allow:
            action.mark_dependency_failed(code=ErrorCode.POLICY_UNDEFINED, now=now)
            run.transition_to(RunState.FAILED, now=now, failure_code=ErrorCode.POLICY_UNDEFINED)
            if self._persistence is not None:
                self._persistence.save_decision(decision)
                self._persistence.save_action(action)
                self._persistence.save_run(run)
            self._audit(
                run_id=run.run_id,
                action_id=action.action_id,
                event_type="UNSUPPORTED_OBLIGATION_BLOCKED",
                actor_type="system",
                actor_id="OPA_PEP",
                timestamp=now,
                correlation_id=run.correlation_id,
                registry_version=registration.profile_version,
                policy_version=decision.policy_version,
                details={"unsupported_obligations": sorted(unsupported_allow)},
            )
            return GatewayOutcome(
                action=action,
                decision=decision,
                approval=approval,
                authorization=None,
                error_code=ErrorCode.POLICY_UNDEFINED,
            )

        action.apply_authorization_decision(
            decision,
            now=now,
            approval_id=approval.approval_id if approval is not None else None,
        )
        if run.state == RunState.WAITING_FOR_APPROVAL:
            run.transition_to(RunState.RUNNING, now=now)
        auth = self._authority.issue(
            action=action,
            decision_id=decision.decision_id,
            now=now,
            approval_id=approval.approval_id if approval is not None else None,
        )
        self._persist_and_audit(
            run=run,
            action=action,
            decision=decision,
            event_type="ACTION_AUTHORIZED",
            actor_id="OPA_PEP",
            now=now,
            registry_version=registration.profile_version,
        )
        return GatewayOutcome(
            action=action,
            decision=decision,
            approval=approval,
            authorization=auth,
            error_code=None,
        )

    def _persist_and_audit(
        self,
        *,
        run: Run,
        action: Action,
        decision: AuthorizationDecision,
        event_type: str,
        actor_id: str,
        now: datetime,
        registry_version: int,
    ) -> None:
        if self._persistence is not None:
            self._persistence.save_decision(decision)
            self._persistence.save_action(action)
            self._persistence.save_run(run)
        self._audit(
            run_id=run.run_id,
            action_id=action.action_id,
            event_type=event_type,
            actor_type="system",
            actor_id=actor_id,
            timestamp=now,
            correlation_id=run.correlation_id,
            registry_version=registry_version,
            policy_version=decision.policy_version,
            details={
                "decision_id": decision.decision_id,
                "source": decision.source.value,
                "decision": decision.decision.value,
                "reason_code": decision.reason_code,
                "tool": action.canonical_action.tool,
                "obligations": list(decision.obligations),
            },
        )

    def _audit(
        self,
        *,
        run_id: str,
        action_id: str | None,
        event_type: str,
        actor_type: str,
        actor_id: str,
        timestamp: datetime,
        correlation_id: str,
        registry_version: int | None,
        policy_version: str | None,
        details: dict[str, object],
    ) -> None:
        event = AuditEvent(
            event_id=f"evt_{uuid4().hex[:16]}",
            run_id=run_id,
            action_id=action_id,
            event_type=event_type,
            actor_type=actor_type,
            actor_id=actor_id,
            timestamp=timestamp,
            correlation_id=correlation_id,
            build_version=self._build_version,
            registry_version=registry_version,
            policy_version=policy_version,
            details=details,
        )
        if self._persistence is not None:
            self._persistence.append_audit_event(event)
        if self._telemetry is not None:
            self._telemetry.record_event(event)
