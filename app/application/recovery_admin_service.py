"""P1 recovery inspection, evidence-backed manual resolution, and operational scorecard services."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from app.configuration.settings import DEFAULT_BUILD_VERSION
from app.domain.entities import (
    Action,
    ActionResolution,
    AuditEvent,
    PrincipalContext,
    Run,
    ToolExecution,
)
from app.domain.ports import (
    ActionResolutionStorePort,
    TelemetryPort,
    WorkflowStorePort,
)
from app.domain.states import (
    ActionState,
    DomainViolationError,
    ErrorCode,
    ManualResolutionOutcome,
    RunState,
)
from app.evaluation.models import EvaluationStorePort
from app.recovery import RecoveryService
from app.telemetry import redact_text

SMALL_SAMPLE_THRESHOLD = 30


def _require_operator(principal: PrincipalContext) -> None:
    if "operator" not in principal.roles:
        raise DomainViolationError(
            ErrorCode.FORBIDDEN,
            "Operator role is required for this operations endpoint.",
        )


@dataclass(frozen=True)
class ActionDetailView:
    """Authorized view of an action, its run context, executions, and optional resolution."""

    action: Action
    run: Run
    executions: tuple[ToolExecution, ...]
    resolution: ActionResolution | None


@dataclass(frozen=True)
class ReconciliationTriggerResult:
    """Result returned by read-only reconciliation trigger without blind re-dispatch."""

    action: Action
    run: Run
    outcome: str
    executions: tuple[ToolExecution, ...]


@dataclass(frozen=True)
class ManualResolutionResult:
    """Atomic result after privileged operator resolution of a NEEDS_OPERATOR action."""

    resolution: ActionResolution
    action: Action
    run: Run


class ActionRecoveryAdminService:
    """Enforces role/tenant boundaries for action inspection, reconciliation, and resolution."""

    def __init__(
        self,
        *,
        store: WorkflowStorePort,
        action_store: ActionResolutionStorePort,
        recovery_service: RecoveryService,
        build_version: str = DEFAULT_BUILD_VERSION,
        telemetry: TelemetryPort | None = None,
    ) -> None:
        self._store = store
        self._action_store = action_store
        self._recovery_service = recovery_service
        self._build_version = build_version
        self._telemetry = telemetry

    def get_action_detail(
        self,
        *,
        principal: PrincipalContext,
        action_id: str,
    ) -> ActionDetailView:
        """Inspect action state, executions, and reconciliation evidence in caller scope."""
        action = self._store.get_action(action_id)
        if action is None:
            raise DomainViolationError(ErrorCode.NOT_FOUND, f"Action '{action_id}' was not found.")
        run = self._store.get_run(action.run_id)
        if run is None:  # pragma: no cover
            raise DomainViolationError(ErrorCode.NOT_FOUND, f"Run '{action.run_id}' was not found.")
        if run.tenant_id != principal.tenant_id:
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "Action belongs to another tenant scope.",
            )
        if "operator" not in principal.roles and run.principal_id != principal.principal_id:
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "Caller is not authorized to inspect this action.",
            )
        executions = tuple(self._store.list_tool_executions(action.action_id))
        resolution = self._action_store.get_action_resolution(action.action_id)
        return ActionDetailView(
            action=action,
            run=run,
            executions=executions,
            resolution=resolution,
        )

    def list_actions_for_recovery(
        self,
        *,
        principal: PrincipalContext,
        states: tuple[ActionState, ...] = (ActionState.OUTCOME_UNKNOWN, ActionState.NEEDS_OPERATOR),
        limit: int = 50,
    ) -> list[tuple[Action, Run]]:
        """List actions currently awaiting reconciliation or manual operator attention."""
        _require_operator(principal)
        return self._action_store.list_actions_by_states(
            tenant_id=principal.tenant_id,
            states=states,
            limit=limit,
        )

    def trigger_reconciliation(
        self,
        *,
        principal: PrincipalContext,
        action_id: str,
        correlation_id: str,
        now: datetime | None = None,
    ) -> ReconciliationTriggerResult:
        """Run read-only downstream lookup; escalate to NEEDS_OPERATOR when inconclusive."""
        _require_operator(principal)
        action = self._store.get_action(action_id)
        if action is None:
            raise DomainViolationError(ErrorCode.NOT_FOUND, f"Action '{action_id}' was not found.")
        run = self._store.get_run(action.run_id)
        if run is None:  # pragma: no cover
            raise DomainViolationError(ErrorCode.NOT_FOUND, f"Run '{action.run_id}' was not found.")
        if run.tenant_id != principal.tenant_id:
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "Action belongs to another tenant scope.",
            )

        outcome = self._recovery_service.reconcile_single_action(
            action_id=action.action_id,
            correlation_id=correlation_id,
            escalate_to_needs_operator=True,
            now=now,
        )
        refreshed_action = self._store.get_action(action.action_id) or action
        refreshed_run = self._store.get_run(run.run_id) or run
        executions = tuple(self._store.list_tool_executions(action.action_id))
        return ReconciliationTriggerResult(
            action=refreshed_action,
            run=refreshed_run,
            outcome=outcome,
            executions=executions,
        )

    def record_manual_resolution(
        self,
        *,
        principal: PrincipalContext,
        action_id: str,
        resolution: ManualResolutionOutcome,
        evidence_ref: str,
        reason: str,
        correlation_id: str,
        now: datetime | None = None,
    ) -> ManualResolutionResult:
        """Apply operator manual resolution strictly to NEEDS_OPERATOR actions with evidence."""
        _require_operator(principal)
        clean_evidence = redact_text(evidence_ref.strip())
        clean_reason = redact_text(reason.strip())
        if len(clean_evidence) < 3:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "evidence_ref must identify an inspection/reconciliation evidence reference.",
            )
        if len(clean_reason) < 5:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "reason must explain the evidence-backed operator resolution.",
            )

        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        action = self._store.get_action(action_id)
        if action is None:
            raise DomainViolationError(ErrorCode.NOT_FOUND, f"Action '{action_id}' was not found.")
        run = self._store.get_run(action.run_id)
        if run is None:  # pragma: no cover
            raise DomainViolationError(ErrorCode.NOT_FOUND, f"Run '{action.run_id}' was not found.")
        if run.tenant_id != principal.tenant_id:
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "Action belongs to another tenant scope.",
            )
        if action.state != ActionState.NEEDS_OPERATOR:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                (
                    f"Manual operator resolution requires action state NEEDS_OPERATOR; "
                    f"current state is {action.state.value}."
                ),
            )

        target_action_state = (
            ActionState.SUCCEEDED
            if resolution == ManualResolutionOutcome.EFFECT_CONFIRMED
            else ActionState.FAILED
        )
        error_code = (
            None
            if resolution == ManualResolutionOutcome.EFFECT_CONFIRMED
            else ErrorCode.TOOL_FAILURE
        )
        action.resolve_unknown_outcome(
            target=target_action_state,
            now=utc_now,
            error_code=error_code,
        )

        target_run_state = (
            RunState.SUCCEEDED
            if resolution == ManualResolutionOutcome.EFFECT_CONFIRMED
            else RunState.FAILED
        )
        if run.state == RunState.NEEDS_RECONCILIATION:
            run.transition_to(RunState.NEEDS_OPERATOR, now=utc_now, failure_code=ErrorCode.OUTCOME_UNKNOWN)
        if run.state == RunState.NEEDS_OPERATOR:
            run.transition_to(target_run_state, now=utc_now, failure_code=error_code)

        res_record = ActionResolution(
            resolution_id=f"res_{uuid4().hex[:16]}",
            action_id=action.action_id,
            run_id=run.run_id,
            operator_id=principal.principal_id,
            resolution=resolution,
            evidence_ref=clean_evidence,
            reason=clean_reason,
            resolved_at=utc_now,
            correlation_id=correlation_id,
        )
        evt = AuditEvent(
            event_id=f"evt_{uuid4().hex[:16]}",
            run_id=run.run_id,
            action_id=action.action_id,
            event_type="OPERATOR_MANUAL_RESOLUTION",
            actor_type="principal",
            actor_id=principal.principal_id,
            timestamp=utc_now,
            correlation_id=correlation_id,
            build_version=self._build_version,
            registry_version=run.agent_profile_version,
            policy_version=run.policy_version,
            details={
                "resolution_id": res_record.resolution_id,
                "resolution": resolution.value,
                "evidence_ref": clean_evidence,
                "action_state": action.state.value,
                "run_state": run.state.value,
            },
        )
        self._action_store.record_manual_resolution_atomically(
            resolution=res_record,
            action=action,
            run=run,
            event=evt,
        )
        if self._telemetry is not None:
            self._telemetry.record_event(evt)
        return ManualResolutionResult(
            resolution=res_record,
            action=action,
            run=run,
        )


class OperationalScorecardService:
    """Computes P1 runtime telemetry scorecard separated from offline deterministic evaluation."""

    def __init__(
        self,
        *,
        action_store: ActionResolutionStorePort,
        eval_store: EvaluationStorePort | None = None,
    ) -> None:
        self._action_store = action_store
        self._eval_store = eval_store

    def get_scorecard(
        self,
        *,
        principal: PrincipalContext,
        agent_profile_id: str | None = None,
    ) -> dict[str, object]:
        """Return separate runtime telemetry counts and deterministic evaluation evidence."""
        _require_operator(principal)
        clean_filter = agent_profile_id.strip() if agent_profile_id and agent_profile_id.strip() else None

        raw_rows = self._action_store.build_operational_scorecard_rows(
            tenant_id=principal.tenant_id,
            agent_profile_id=clean_filter,
        )
        runtime_entries: list[dict[str, object]] = []
        for row in raw_rows:
            raw_total = row.get("total_runs", 0)
            total_runs = raw_total if isinstance(raw_total, int) else 0
            disclosure = (
                f"Small sample (n={total_runs} < {SMALL_SAMPLE_THRESHOLD}); not statistically representative."
                if total_runs < SMALL_SAMPLE_THRESHOLD
                else None
            )
            runtime_entries.append(
                {
                    **row,
                    "small_sample_disclosure": disclosure,
                }
            )

        eval_records: list[dict[str, object]] = []
        if self._eval_store is not None and hasattr(self._eval_store, "list_evaluation_runs"):
            all_evals = self._eval_store.list_evaluation_runs(limit=10)
            if clean_filter:
                for ev in all_evals:
                    summary = ev.get("summary") or {}
                    by_prof = summary.get("by_profile", [])
                    filtered_prof = [
                        p for p in by_prof if isinstance(p, dict) and p.get("agent_profile_id") == clean_filter
                    ]
                    if filtered_prof or ev.get("agent_profile_id") in ("all", clean_filter):
                        eval_records.append(ev)
            else:
                eval_records = all_evals

        return {
            "tenant_id": principal.tenant_id,
            "runtime_telemetry_by_profile": runtime_entries,
            "deterministic_evaluation_runs": eval_records,
            "measurement_disclosures": [
                "Runtime telemetry counts (from durable PostgreSQL runs/actions/events) are reported separately from deterministic scenario evaluation runs.",
                "Unmeasured latency, token usage, or provider USD cost fields remain null rather than defaulted to zero.",
                "Provider pricing integration is omitted in this synthetic prototype; provider_cost_usd is null.",
            ],
        }
