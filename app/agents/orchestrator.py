"""Bounded single-agent orchestration state machine enforcing budgets and PEP gates."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from app.agents.model_adapter import SUPPORTED_MODEL_REFS, ModelCallError
from app.cost.service import CostAndCapacityService
from app.domain.entities import (
    Action,
    AuditEvent,
    PrincipalContext,
    Run,
)
from app.domain.ports import (
    AgentRegistryPort,
    DependencyBreakerPort,
    ModelAdapterPort,
    TelemetryPort,
    WorkflowStorePort,
)
from app.domain.states import (
    ActionState,
    DomainViolationError,
    ErrorCode,
    RunState,
    TelemetryOutcomeCategory,
)
from app.policy.executor import ActionExecutor
from app.policy.pep import PolicyEnforcementPoint

_SAFE_RETRY_OPERATIONS: frozenset[str] = frozenset({"expense.read_claims"})


@dataclass(frozen=True)
class OrchestrationResult:
    """Summary returned by RunOrchestrator after reaching a terminal or waiting state."""

    run: Run
    actions: tuple[Action, ...]
    assistant_message: str | None = None


class RunOrchestrator:
    """Explicit bounded propose -> validate -> PEP -> execute -> observe loop.

    Never bypasses PolicyEnforcementPoint or invokes ToolAdapterPort directly.
    """

    def __init__(
        self,
        *,
        registry: AgentRegistryPort,
        store: WorkflowStorePort,
        model_adapter: ModelAdapterPort,
        pep: PolicyEnforcementPoint,
        executor: ActionExecutor,
        build_version: str,
        max_model_retries: int = 2,
        retry_backoff_seconds: float = 0.05,
        max_safe_tool_retries: int = 2,
        safe_retry_backoff_seconds: float = 0.05,
        telemetry: TelemetryPort | None = None,
        breaker_registry: DependencyBreakerPort | None = None,
        cost_service: CostAndCapacityService | None = None,
    ) -> None:
        self._registry = registry
        self._store = store
        self._model_adapter = model_adapter
        self._pep = pep
        self._executor = executor
        self._build_version = build_version
        self._max_model_retries = max_model_retries
        self._retry_backoff_seconds = retry_backoff_seconds
        self._max_safe_tool_retries = max_safe_tool_retries
        self._safe_retry_backoff_seconds = safe_retry_backoff_seconds
        self._telemetry = telemetry
        self._breaker_registry = breaker_registry
        self._cost_service = cost_service

    def _halt_limit_reached(
        self,
        *,
        run: Run,
        limit_reason: str,
        limit_type: str,
        now: datetime,
        extra_details: dict[str, object] | None = None,
    ) -> Run:
        """Transition RUNNING run to LIMIT_REACHED with durable audit + telemetry without aborting persistence."""
        latest = self._store.get_run(run.run_id) or run
        if latest.state == RunState.RUNNING:
            latest.transition_to(RunState.LIMIT_REACHED, now=now, limit_reason=limit_reason)
            details: dict[str, object] = {"limit_type": limit_type, "limit_reason": limit_reason}
            if extra_details:
                details.update(extra_details)
            evt = AuditEvent(
                event_id=f"evt_{uuid4().hex[:16]}",
                run_id=latest.run_id,
                event_type="RUN_LIMIT_REACHED",
                actor_type="system",
                actor_id="BUDGET_GUARD",
                timestamp=now,
                correlation_id=latest.correlation_id,
                build_version=self._build_version,
                registry_version=latest.agent_profile_version,
                policy_version=latest.policy_version,
                details=details,
            )
            self._store.commit_transition_atomically(run=latest, event=evt)
            self._record_telemetry(evt)
        return latest

    def execute_run(
        self,
        *,
        run_id: str,
        principal: PrincipalContext,
        now: datetime | None = None,
    ) -> OrchestrationResult:
        """Execute bounded model turns and PEP-gated proposals until pause, finish, or limit."""
        run = self._store.get_run(run_id)
        if run is None:
            raise DomainViolationError(
                ErrorCode.NOT_FOUND,
                f"Run '{run_id}' was not found.",
            )
        if run.principal_id != principal.principal_id or run.tenant_id != principal.tenant_id:
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "Principal context does not match Run owner scope.",
            )
        if run.state != RunState.RUNNING:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                f"Cannot orchestrate Run in state {run.state.value}.",
            )

        pinned = self._registry.get_profile(
            run.agent_profile_id,
            version=run.agent_profile_version,
        )
        active = self._registry.get_profile(run.agent_profile_id, version=None)
        if pinned is None or not pinned.enabled or (active is not None and not active.enabled):
            utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
            code = (
                ErrorCode.AGENT_PROFILE_NOT_FOUND
                if pinned is None
                else ErrorCode.AGENT_PROFILE_DISABLED
            )
            run.transition_to(RunState.FAILED, now=utc_now, failure_code=code)
            evt = AuditEvent(
                event_id=f"evt_{uuid4().hex[:16]}",
                run_id=run.run_id,
                event_type="RUN_BLOCKED_PROFILE_UNAVAILABLE",
                actor_type="system",
                actor_id="AGENT_REGISTRY",
                timestamp=utc_now,
                correlation_id=run.correlation_id,
                build_version=self._build_version,
                registry_version=run.agent_profile_version,
                policy_version=run.policy_version,
                details={"reason_code": code.value},
            )
            self._store.commit_transition_atomically(run=run, event=evt)
            self._record_telemetry(evt)
            return OrchestrationResult(run=run, actions=())

        effective_model_ref = getattr(self._model_adapter, "model_ref", None)
        if isinstance(effective_model_ref, str) and (
            pinned.model_ref not in SUPPORTED_MODEL_REFS
            or pinned.model_ref != effective_model_ref
        ):
            utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
            run.transition_to(RunState.FAILED, now=utc_now, failure_code=ErrorCode.VALIDATION_ERROR)
            mismatch_evt = AuditEvent(
                event_id=f"evt_{uuid4().hex[:16]}",
                run_id=run.run_id,
                event_type="RUN_BLOCKED_MODEL_MISMATCH",
                actor_type="system",
                actor_id="ORCHESTRATOR",
                timestamp=utc_now,
                correlation_id=run.correlation_id,
                build_version=self._build_version,
                registry_version=run.agent_profile_version,
                policy_version=run.policy_version,
                details={
                    "reason_code": ErrorCode.VALIDATION_ERROR.value,
                    "declared_model_ref": pinned.model_ref,
                    "effective_model_ref": effective_model_ref,
                },
            )
            self._store.commit_transition_atomically(run=run, event=mismatch_evt)
            self._record_telemetry(mismatch_evt)
            return OrchestrationResult(run=run, actions=())
        if run.effective_model_ref is None and isinstance(effective_model_ref, str):
            run.effective_model_ref = effective_model_ref

        allowed_tools = tuple(sorted(pinned.capabilities))
        history_summary: list[str] = [
            f"{act.canonical_action.tool}:{act.state.value}:"
            f"{act.result_class.value if act.result_class else 'pending'}"
            for act in self._store.list_actions_for_run(run_id)
        ]
        executed_actions: list[Action] = []
        last_assistant_message: str | None = None
        transient_failures = 0
        run_pool_id: str | None = None
        if self._cost_service is not None and (
            pinned.budget.max_total_tokens is not None
            or pinned.budget.max_estimated_cost_usd is not None
        ):
            run_pool_id = f"pool_run_{run.run_id}"
            self._cost_service._store.upsert_budget_pool(
                pool_id=run_pool_id,
                tenant_id=run.tenant_id,
                scope_type="RUN",
                scope_id=run.run_id,
                max_tokens=pinned.budget.max_total_tokens,
                max_estimated_cost_usd=pinned.budget.max_estimated_cost_usd,
                now=(now or datetime.now(timezone.utc)).astimezone(timezone.utc),
            )

        while run.state == RunState.RUNNING:
            step_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)

            # 0a. Pre-call elapsed-time hard boundary check.
            if pinned.budget.max_elapsed_seconds is not None:
                elapsed_sec = (step_now - run.created_at).total_seconds()
                if elapsed_sec >= pinned.budget.max_elapsed_seconds:
                    run = self._halt_limit_reached(
                        run=run,
                        limit_reason="ELAPSED_TIME_BUDGET_EXCEEDED",
                        limit_type="elapsed_seconds",
                        now=step_now,
                        extra_details={
                            "elapsed_seconds": round(elapsed_sec, 3),
                            "max_elapsed_seconds": pinned.budget.max_elapsed_seconds,
                        },
                    )
                    break

            # 0b. Pre-call token/cost pool reservation BEFORE consuming a turn slot.
            turn_res_id: str | None = None
            if self._cost_service is not None and run_pool_id is not None:
                req_tok = 1 if pinned.budget.max_total_tokens is not None else 0
                _, res_obj, allowed_budget, budget_reason = self._cost_service.reserve_budget(
                    pool_id=run_pool_id,
                    run_id=run.run_id,
                    tokens_requested=req_tok,
                    cost_requested_usd=0.0,
                    now=step_now,
                )
                if not allowed_budget:
                    run = self._halt_limit_reached(
                        run=run,
                        limit_reason=budget_reason,
                        limit_type="token_or_cost",
                        now=step_now,
                    )
                    break
                turn_res_id = res_obj.reservation_id if res_obj is not None else None

            # 1. Atomically reserve one model turn BEFORE calling provider.
            run, turn_reserved = self._store.reserve_model_turn_atomically(
                run_id=run.run_id,
                build_version=self._build_version,
                now=step_now,
            )
            if not turn_reserved:
                if self._cost_service is not None and turn_res_id is not None:
                    self._cost_service.settle_or_refund_budget(
                        reservation_id=turn_res_id,
                        actual_tokens=0,
                        actual_cost_usd=0.0,
                        refund=True,
                        now=step_now,
                    )
                break

            # 2. Check model dependency circuit breaker BEFORE calling provider (never skips authz).
            if self._breaker_registry is not None:
                permitted, _, br_status = self._breaker_registry.before_call("model_primary")
                if not permitted:
                    if self._cost_service is not None and turn_res_id is not None:
                        self._cost_service.settle_or_refund_budget(
                            reservation_id=turn_res_id,
                            actual_tokens=0,
                            actual_cost_usd=0.0,
                            refund=True,
                            now=step_now,
                        )
                    halt_now = datetime.now(timezone.utc)
                    latest = self._store.get_run(run.run_id) or run
                    if latest.state == RunState.RUNNING:
                        latest.transition_to(
                            RunState.FAILED,
                            now=halt_now,
                            failure_code=ErrorCode.DEPENDENCY_NOT_READY,
                        )
                        halt_evt = AuditEvent(
                            event_id=f"evt_{uuid4().hex[:16]}",
                            run_id=latest.run_id,
                            event_type="MODEL_BREAKER_OPEN_HALTED",
                            actor_type="system",
                            actor_id="CIRCUIT_BREAKER",
                            timestamp=halt_now,
                            correlation_id=latest.correlation_id,
                            build_version=self._build_version,
                            registry_version=latest.agent_profile_version,
                            policy_version=latest.policy_version,
                            details={
                                "dependency_name": "model_primary",
                                "state": br_status.state.value,
                                "error_code": ErrorCode.DEPENDENCY_NOT_READY.value,
                            },
                        )
                        self._store.commit_transition_atomically(run=latest, event=halt_evt)
                        self._record_telemetry(halt_evt)
                    run = latest
                    break

            # 3. Invoke provider-neutral ModelAdapterPort (never dispatches tools directly).
            try:
                turn_result = self._model_adapter.propose_next(
                    run=run,
                    history_summary=tuple(history_summary),
                    allowed_tools=allowed_tools,
                )
            except Exception as exc:
                if self._cost_service is not None and turn_res_id is not None:
                    self._cost_service.settle_or_refund_budget(
                        reservation_id=turn_res_id,
                        actual_tokens=0,
                        actual_cost_usd=0.0,
                        refund=True,
                        now=datetime.now(timezone.utc),
                    )
                if self._cost_service is not None:
                    self._cost_service.record_turn_usage(
                        tenant_id=run.tenant_id,
                        run_id=run.run_id,
                        agent_profile_id=run.agent_profile_id,
                        agent_profile_version=run.agent_profile_version,
                        turn_number=run.consumed_model_turns,
                        model_ref=effective_model_ref if isinstance(effective_model_ref, str) else pinned.model_ref,
                        provider=getattr(self._model_adapter, "provider", None),
                        measurement_source="UNMEASURED",
                        outcome_category=TelemetryOutcomeCategory.DEPENDENCY_ERROR.value,
                        event_time=datetime.now(timezone.utc),
                    )
                is_retryable = isinstance(exc, ModelCallError) and exc.retryable
                err_code = (
                    exc.code
                    if isinstance(exc, DomainViolationError)
                    else ErrorCode.DEPENDENCY_NOT_READY
                )
                if self._breaker_registry is not None:
                    self._breaker_registry.record_failure(
                        "model_primary", error_code=err_code.value
                    )
                fail_now = datetime.now(timezone.utc)
                if is_retryable and transient_failures < self._max_model_retries:
                    transient_failures += 1
                    retry_evt = AuditEvent(
                        event_id=f"evt_{uuid4().hex[:16]}",
                        run_id=run.run_id,
                        event_type="MODEL_CALL_FAILED",
                        actor_type="system",
                        actor_id="ORCHESTRATOR",
                        timestamp=fail_now,
                        correlation_id=run.correlation_id,
                        build_version=self._build_version,
                        registry_version=run.agent_profile_version,
                        policy_version=run.policy_version,
                        details={
                            "error_code": err_code.value,
                            "retryable": True,
                            "attempt": transient_failures,
                        },
                    )
                    self._store.append_audit_event(retry_evt)
                    self._record_telemetry(retry_evt)
                    if self._retry_backoff_seconds > 0:
                        time.sleep(self._retry_backoff_seconds * transient_failures)
                    continue

                latest = self._store.get_run(run.run_id) or run
                if latest.state == RunState.RUNNING:
                    latest.transition_to(RunState.FAILED, now=fail_now, failure_code=err_code)
                    fail_evt = AuditEvent(
                        event_id=f"evt_{uuid4().hex[:16]}",
                        run_id=latest.run_id,
                        event_type="MODEL_CALL_FAILED",
                        actor_type="system",
                        actor_id="ORCHESTRATOR",
                        timestamp=fail_now,
                        correlation_id=latest.correlation_id,
                        build_version=self._build_version,
                        registry_version=latest.agent_profile_version,
                        policy_version=latest.policy_version,
                        details={
                            "error_code": err_code.value,
                            "retryable": False,
                            "attempts_exhausted": transient_failures + 1,
                        },
                    )
                    self._store.commit_transition_atomically(run=latest, event=fail_evt)
                    self._record_telemetry(fail_evt)
                run = latest
                break

            transient_failures = 0
            if self._breaker_registry is not None:
                self._breaker_registry.record_success("model_primary")
            if turn_result.assistant_message is not None:
                last_assistant_message = turn_result.assistant_message

            obs_now = datetime.now(timezone.utc)
            post_limit_reason: str | None = None
            if self._cost_service is not None:
                usage_rec = self._cost_service.record_turn_usage(
                    tenant_id=run.tenant_id,
                    run_id=run.run_id,
                    agent_profile_id=run.agent_profile_id,
                    agent_profile_version=run.agent_profile_version,
                    turn_number=run.consumed_model_turns,
                    model_ref=(
                        effective_model_ref
                        if isinstance(effective_model_ref, str)
                        else pinned.model_ref
                    ),
                    provider=getattr(self._model_adapter, "provider", None),
                    measurement_source=turn_result.measurement_source,
                    input_tokens=turn_result.input_tokens,
                    output_tokens=turn_result.output_tokens,
                    latency_ms=turn_result.latency_ms,
                    provider_reported_cost_usd=turn_result.provider_cost_usd,
                    outcome_category=TelemetryOutcomeCategory.SUCCEEDED.value,
                    event_time=obs_now,
                )
                if turn_res_id is not None:
                    settled_pool, _ = self._cost_service.settle_or_refund_budget(
                        reservation_id=turn_res_id,
                        actual_tokens=usage_rec.total_tokens or 0,
                        actual_cost_usd=(
                            usage_rec.provider_reported_cost_usd
                            if usage_rec.provider_reported_cost_usd is not None
                            else (usage_rec.estimated_cost_usd or 0.0)
                        ),
                        refund=False,
                        now=obs_now,
                    )
                    if (
                        settled_pool.max_tokens is not None
                        and settled_pool.consumed_tokens > settled_pool.max_tokens
                    ):
                        post_limit_reason = "POST_CALL_TOKEN_BUDGET_EXCEEDED"
                    elif (
                        settled_pool.max_estimated_cost_usd is not None
                        and settled_pool.consumed_cost_usd > settled_pool.max_estimated_cost_usd + 1e-12
                    ):
                        post_limit_reason = "POST_CALL_COST_BUDGET_EXCEEDED"

            turn_details: dict[str, object] = {
                "turn_number": run.consumed_model_turns,
                "proposal_count": len(turn_result.proposals),
            }
            if isinstance(effective_model_ref, str):
                turn_details["effective_model_ref"] = effective_model_ref
            if turn_result.input_tokens is not None:
                turn_details["input_tokens"] = turn_result.input_tokens
            if turn_result.output_tokens is not None:
                turn_details["output_tokens"] = turn_result.output_tokens
            if turn_result.latency_ms is not None:
                turn_details["latency_ms"] = turn_result.latency_ms

            turn_evt = AuditEvent(
                event_id=f"evt_{uuid4().hex[:16]}",
                run_id=run.run_id,
                event_type="MODEL_TURN_COMPLETED",
                actor_type="system",
                actor_id="ORCHESTRATOR",
                timestamp=obs_now,
                correlation_id=run.correlation_id,
                build_version=self._build_version,
                registry_version=run.agent_profile_version,
                policy_version=run.policy_version,
                details=turn_details,
            )

            if post_limit_reason is not None:
                self._store.append_audit_event(turn_evt)
                self._record_telemetry(turn_evt)
                run = self._halt_limit_reached(
                    run=run,
                    limit_reason=post_limit_reason,
                    limit_type="token_or_cost",
                    now=obs_now,
                )
                break

            # 3. Non-action response consumes turn only, not proposal budget, and finishes cleanly.
            if not turn_result.proposals:
                latest_before_finish = self._store.get_run(run.run_id) or run
                if latest_before_finish.state == RunState.RUNNING:
                    latest_before_finish.transition_to(RunState.SUCCEEDED, now=obs_now)
                    done_evt = AuditEvent(
                        event_id=f"evt_{uuid4().hex[:16]}",
                        run_id=latest_before_finish.run_id,
                        event_type="RUN_COMPLETED",
                        actor_type="system",
                        actor_id="ORCHESTRATOR",
                        timestamp=obs_now,
                        correlation_id=latest_before_finish.correlation_id,
                        build_version=self._build_version,
                        registry_version=latest_before_finish.agent_profile_version,
                        policy_version=latest_before_finish.policy_version,
                        details={
                            "consumed_model_turns": latest_before_finish.consumed_model_turns,
                            "consumed_action_proposals": latest_before_finish.consumed_action_proposals,
                        },
                    )
                    self._store.append_audit_event(turn_evt)
                    self._store.commit_transition_atomically(
                        run=latest_before_finish,
                        event=done_evt,
                    )
                    self._record_telemetry(turn_evt)
                    self._record_telemetry(done_evt)
                run = latest_before_finish
                break

            self._store.append_audit_event(turn_evt)
            self._record_telemetry(turn_evt)

            # 4. Process each candidate after atomic per-candidate proposal-budget reservation.
            for candidate in turn_result.proposals:
                if run.state != RunState.RUNNING:
                    break

                prop_now = datetime.now(timezone.utc)
                run, prop_reserved = self._store.reserve_action_proposal_atomically(
                    run_id=run.run_id,
                    build_version=self._build_version,
                    now=prop_now,
                )
                if not prop_reserved:
                    return OrchestrationResult(
                        run=run,
                        actions=tuple(executed_actions),
                        assistant_message=last_assistant_message,
                    )

                action_idem = (
                    f"{run.run_id}:t{run.consumed_model_turns}:p{run.consumed_action_proposals}"
                )
                outcome = self._pep.evaluate_proposal(
                    run=run,
                    principal=principal,
                    registration=pinned,
                    candidate=candidate,
                    idempotency_key=action_idem,
                    now=prop_now,
                )
                executed_actions.append(outcome.action)

                if outcome.action.state == ActionState.PENDING_APPROVAL:
                    return OrchestrationResult(
                        run=run,
                        actions=tuple(executed_actions),
                        assistant_message=last_assistant_message,
                    )

                if outcome.action.state in (ActionState.DENIED, ActionState.EXPIRED):
                    return OrchestrationResult(
                        run=run,
                        actions=tuple(executed_actions),
                        assistant_message=last_assistant_message,
                    )

                if run.state != RunState.RUNNING:
                    return OrchestrationResult(
                        run=run,
                        actions=tuple(executed_actions),
                        assistant_message=last_assistant_message,
                    )

                if outcome.action.state == ActionState.FAILED:
                    # Invalid candidate failed validation cleanly after counting against proposal budget.
                    err_label = (
                        outcome.error_code.value if outcome.error_code else "VALIDATION_ERROR"
                    )
                    history_summary.append(
                        f"proposal_rejected:{outcome.action.canonical_action.tool}:{err_label}"
                    )
                    continue

                if (
                    outcome.action.state == ActionState.AUTHORIZED
                    and outcome.authorization is not None
                ):
                    exec_res = self._executor.execute(
                        action=outcome.action,
                        authorization=outcome.authorization,
                        principal=principal,
                        correlation_id=run.correlation_id,
                        policy_version=run.policy_version,
                        now=datetime.now(timezone.utc),
                    )
                    obs_action = exec_res.action
                    executed_actions[-1] = obs_action

                    # Bounded retry strictly for documented safe-to-repeat read operations.
                    safe_retry_count = 0
                    while (
                        obs_action.state == ActionState.FAILED
                        and obs_action.failure_code == ErrorCode.TOOL_FAILURE
                        and obs_action.canonical_action.tool in _SAFE_RETRY_OPERATIONS
                        and safe_retry_count < self._max_safe_tool_retries
                        and run.state == RunState.RUNNING
                    ):
                        safe_retry_count += 1
                        retry_ts = datetime.now(timezone.utc)
                        retry_evt = AuditEvent(
                            event_id=f"evt_{uuid4().hex[:16]}",
                            run_id=run.run_id,
                            action_id=obs_action.action_id,
                            event_type="SAFE_TOOL_RETRY_SCHEDULED",
                            actor_type="system",
                            actor_id="ORCHESTRATOR",
                            timestamp=retry_ts,
                            correlation_id=run.correlation_id,
                            build_version=self._build_version,
                            registry_version=run.agent_profile_version,
                            policy_version=run.policy_version,
                            details={
                                "tool": obs_action.canonical_action.tool,
                                "prior_action_id": obs_action.action_id,
                                "retry_attempt": safe_retry_count,
                                "backoff_seconds": self._safe_retry_backoff_seconds * safe_retry_count,
                            },
                        )
                        self._store.append_audit_event(retry_evt)
                        self._record_telemetry(retry_evt)

                        if self._safe_retry_backoff_seconds > 0:
                            time.sleep(self._safe_retry_backoff_seconds * safe_retry_count)

                        retry_now = datetime.now(timezone.utc)
                        run, retry_reserved = self._store.reserve_action_proposal_atomically(
                            run_id=run.run_id,
                            build_version=self._build_version,
                            now=retry_now,
                        )
                        if not retry_reserved:
                            return OrchestrationResult(
                                run=run,
                                actions=tuple(executed_actions),
                                assistant_message=last_assistant_message,
                            )

                        retry_idem = (
                            f"{run.run_id}:t{run.consumed_model_turns}:p{run.consumed_action_proposals}"
                        )
                        retry_outcome = self._pep.evaluate_proposal(
                            run=run,
                            principal=principal,
                            registration=pinned,
                            candidate=candidate,
                            idempotency_key=retry_idem,
                            now=retry_now,
                        )
                        executed_actions.append(retry_outcome.action)
                        if (
                            retry_outcome.action.state != ActionState.AUTHORIZED
                            or retry_outcome.authorization is None
                            or run.state != RunState.RUNNING
                        ):
                            return OrchestrationResult(
                                run=run,
                                actions=tuple(executed_actions),
                                assistant_message=last_assistant_message,
                            )

                        exec_res = self._executor.execute(
                            action=retry_outcome.action,
                            authorization=retry_outcome.authorization,
                            principal=principal,
                            correlation_id=run.correlation_id,
                            policy_version=run.policy_version,
                            now=datetime.now(timezone.utc),
                        )
                        obs_action = exec_res.action
                        executed_actions[-1] = obs_action

                    finish_ts = datetime.now(timezone.utc)
                    if obs_action.state == ActionState.OUTCOME_UNKNOWN:
                        run.transition_to(
                            RunState.NEEDS_RECONCILIATION,
                            now=finish_ts,
                            failure_code=ErrorCode.OUTCOME_UNKNOWN,
                        )
                        self._store.save_run(run)
                        return OrchestrationResult(
                            run=run,
                            actions=tuple(executed_actions),
                            assistant_message=last_assistant_message,
                        )
                    if obs_action.state == ActionState.FAILED:
                        run.transition_to(
                            RunState.FAILED,
                            now=finish_ts,
                            failure_code=obs_action.failure_code or ErrorCode.TOOL_FAILURE,
                        )
                        self._store.save_run(run)
                        return OrchestrationResult(
                            run=run,
                            actions=tuple(executed_actions),
                            assistant_message=last_assistant_message,
                        )
                    ref = exec_res.execution.outcome_ref or "ok"
                    history_summary.append(f"{obs_action.canonical_action.tool}:{ref}")

        return OrchestrationResult(
            run=run,
            actions=tuple(executed_actions),
            assistant_message=last_assistant_message,
        )

    def _record_telemetry(self, event: AuditEvent) -> None:
        if self._telemetry is not None:
            self._telemetry.record_event(event)
