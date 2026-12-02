"""P1 operator-authorized agent profile lifecycle service (draft, gated activate, revoke)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from app.configuration.settings import DEFAULT_BUILD_VERSION, SUPPORTED_ALL_MODEL_REFS
from app.domain.entities import (
    Action,
    AgentRegistration,
    Approval,
    AuditEvent,
    PrincipalContext,
    ProfileLifecycleEvent,
    Run,
)
from app.domain.ports import (
    ActionResolutionStorePort,
    AgentRegistryPort,
    InventoryStorePort,
    ModelAdapterPort,
    PolicyDecisionPort,
    ProfileLifecycleStorePort,
    TelemetryPort,
    WorkflowStorePort,
)
from app.domain.states import (
    TERMINAL_ACTION_STATES,
    ActionState,
    ApprovalState,
    DomainViolationError,
    ErrorCode,
    ProfileLifecycleState,
    RiskTier,
    RunState,
)
from app.evaluation.catalog import ADVERSARIAL_RED_TEAM_CATALOG, RISK_TIER_EVALUATION_SCHEDULE
from app.evaluation.models import EvaluationReport, EvaluationStorePort
from app.evaluation.runner import EvaluationRunner
from app.recovery import RecoveryService
from app.registry import (
    ASSISTANT_PROFILE_ID,
    OPERATION_EXPENSE_CREATE_DRAFT,
    OPERATION_EXPENSE_READ_CLAIMS,
    OPERATION_EXPENSE_SUBMIT_CLAIM,
    OPERATION_EXPENSE_UPDATE_DRAFT,
    READER_PROFILE_ID,
)

REGISTERED_P1_TOOL_CAPABILITIES: frozenset[str] = frozenset(
    {
        OPERATION_EXPENSE_READ_CLAIMS,
        OPERATION_EXPENSE_CREATE_DRAFT,
        OPERATION_EXPENSE_UPDATE_DRAFT,
        OPERATION_EXPENSE_SUBMIT_CLAIM,
    }
)
REGISTERED_P1_POLICY_BUNDLES: frozenset[str] = frozenset({"demo-policy-1"})
REGISTERED_P1_MODEL_REFS: frozenset[str] = SUPPORTED_ALL_MODEL_REFS
REGISTERED_P1_AGENT_ROLES: frozenset[str] = frozenset({"requester", "operator"})
_PROFILE_ID_RE = re.compile(r"^[a-z][a-z0-9_]{2,63}$")


def _require_operator(principal: PrincipalContext) -> None:
    if "operator" not in principal.roles:
        raise DomainViolationError(
            ErrorCode.FORBIDDEN,
            "Operator role is required for profile lifecycle operations.",
        )


def _validate_candidate_spec(
    *,
    profile_id: str,
    owner_id: str,
    capabilities: frozenset[str],
    allowed_roles: frozenset[str],
    model_ref: str,
    policy_bundle_ref: str,
    max_model_turns: int,
    max_action_proposals: int,
) -> list[str]:
    """Return structured validation errors for an immutable profile specification."""
    errors: list[str] = []
    if not _PROFILE_ID_RE.match(profile_id):
        errors.append("profile_id must match ^[a-z][a-z0-9_]{2,63}$.")
    if not owner_id.strip():
        errors.append("owner_id must not be empty.")
    if not capabilities:
        errors.append("capabilities must contain at least one registered operation ID.")
    unknown_caps = sorted(cap for cap in capabilities if cap not in REGISTERED_P1_TOOL_CAPABILITIES)
    if unknown_caps:
        errors.append(f"Unknown or forbidden capability IDs: {', '.join(unknown_caps)}.")
    if not allowed_roles:
        errors.append("allowed_roles must contain at least one authorized role.")
    invalid_roles = sorted(r for r in allowed_roles if r not in REGISTERED_P1_AGENT_ROLES)
    if invalid_roles:
        errors.append(f"Disallowed profile access roles: {', '.join(invalid_roles)}.")
    if policy_bundle_ref not in REGISTERED_P1_POLICY_BUNDLES:
        errors.append(f"Unknown policy_bundle_ref '{policy_bundle_ref}'.")
    if model_ref not in REGISTERED_P1_MODEL_REFS:
        errors.append(f"Unsupported model_ref '{model_ref}'.")
    if max_model_turns < 1:
        errors.append("max_model_turns must be at least 1.")
    if max_action_proposals < 1:
        errors.append("max_action_proposals must be at least 1.")
    return errors


@dataclass(frozen=True)
class ProfileActivationOutcome:
    """Result returned when attempting gated P1 profile-version activation."""

    activated: bool
    profile: AgentRegistration
    eval_run_id: str
    policy_passed: int
    policy_total: int
    workflow_passed: int
    workflow_total: int
    candidate_passed: int
    candidate_total: int
    unauthorized_side_effects: int
    failure_reasons: tuple[str, ...]
    event: ProfileLifecycleEvent


@dataclass(frozen=True)
class ProfileRevocationOutcome:
    """Summary returned when revoking an agent profile across pinned and in-flight runs."""

    profile_id: str
    revoked_versions: tuple[int, ...]
    blocked_run_ids: tuple[str, ...]
    reconciled_action_ids: tuple[str, ...]
    inconclusive_action_ids: tuple[str, ...]
    event: ProfileLifecycleEvent


class ProfileLifecycleService:
    """Enforces immutable drafting, frozen-scenario activation gates, and safe revocation."""

    def __init__(
        self,
        *,
        registry: AgentRegistryPort,
        lifecycle_store: ProfileLifecycleStorePort,
        store: WorkflowStorePort,
        action_store: ActionResolutionStorePort,
        policy_client: PolicyDecisionPort,
        eval_store: EvaluationStorePort | None = None,
        inventory_store: InventoryStorePort | None = None,
        recovery_service: RecoveryService | None = None,
        model_adapter: ModelAdapterPort | None = None,
        build_version: str = DEFAULT_BUILD_VERSION,
        telemetry: TelemetryPort | None = None,
    ) -> None:
        self._registry = registry
        self._lifecycle_store = lifecycle_store
        self._store = store
        self._action_store = action_store
        self._policy_client = policy_client
        self._eval_store = eval_store
        self._inventory_store = inventory_store
        self._recovery_service = recovery_service
        self._model_adapter = model_adapter
        self._build_version = build_version
        self._telemetry = telemetry

    def list_versions(
        self,
        *,
        principal: PrincipalContext,
        profile_id: str,
    ) -> tuple[list[AgentRegistration], list[ProfileLifecycleEvent]]:
        """List immutable versions and lifecycle events for profile_id (operator only)."""
        _require_operator(principal)
        versions = self._lifecycle_store.list_profile_versions(profile_id)
        if not versions:
            raise DomainViolationError(
                ErrorCode.AGENT_PROFILE_NOT_FOUND,
                f"Agent profile '{profile_id}' was not found.",
            )
        events = self._lifecycle_store.list_profile_lifecycle_events(profile_id)
        return versions, events

    def draft_version(
        self,
        *,
        principal: PrincipalContext,
        profile_id: str,
        owner_id: str,
        capabilities: tuple[str, ...] | list[str],
        allowed_roles: tuple[str, ...] | list[str],
        model_ref: str,
        policy_bundle_ref: str,
        max_model_turns: int,
        max_action_proposals: int,
        correlation_id: str,
        reason: str = "Operator drafted immutable profile version.",
        now: datetime | None = None,
    ) -> tuple[AgentRegistration, ProfileLifecycleEvent]:
        """Validate schema/capability/policy/model/budget and persist a new DRAFT version."""
        _require_operator(principal)
        clean_id = profile_id.strip()
        clean_owner = owner_id.strip()
        cap_set = frozenset(c.strip() for c in capabilities if c.strip())
        role_set = frozenset(r.strip() for r in allowed_roles if r.strip())
        clean_model = model_ref.strip()
        clean_policy = policy_bundle_ref.strip()
        clean_reason = reason.strip() or "Operator drafted immutable profile version."

        errors = _validate_candidate_spec(
            profile_id=clean_id,
            owner_id=clean_owner,
            capabilities=cap_set,
            allowed_roles=role_set,
            model_ref=clean_model,
            policy_bundle_ref=clean_policy,
            max_model_turns=max_model_turns,
            max_action_proposals=max_action_proposals,
        )
        if errors:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                f"Invalid profile draft specification: {' '.join(errors)}",
            )

        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        event = ProfileLifecycleEvent(
            event_id=f"ple_{uuid4().hex[:16]}",
            profile_id=clean_id,
            profile_version=1,
            event_type="PROFILE_VERSION_DRAFTED",
            actor_id=principal.principal_id,
            timestamp=utc_now,
            correlation_id=correlation_id,
            reason=clean_reason,
            details={
                "model_ref": clean_model,
                "policy_bundle_ref": clean_policy,
                "capability_count": len(cap_set),
                "max_model_turns": max_model_turns,
                "max_action_proposals": max_action_proposals,
            },
        )
        reg = self._lifecycle_store.create_draft_profile_version(
            profile_id=clean_id,
            owner_id=clean_owner,
            capabilities=cap_set,
            allowed_roles=role_set,
            model_ref=clean_model,
            policy_bundle_ref=clean_policy,
            max_model_turns=max_model_turns,
            max_action_proposals=max_action_proposals,
            created_at=utc_now,
            event=event,
        )
        return reg, event

    def activate_version(
        self,
        *,
        principal: PrincipalContext,
        profile_id: str,
        version: int,
        correlation_id: str,
        reason: str = "Operator requested gated profile activation.",
        now: datetime | None = None,
    ) -> ProfileActivationOutcome:
        """Activate a DRAFT version ONLY after schema, OPA policy, and frozen scenarios pass."""
        _require_operator(principal)
        clean_id = profile_id.strip()
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)

        candidate = self._registry.get_profile(clean_id, version=version)
        if candidate is None:
            raise DomainViolationError(
                ErrorCode.AGENT_PROFILE_NOT_FOUND,
                f"Profile '{clean_id}' version {version} was not found.",
            )
        if not candidate.enabled or candidate.lifecycle_state == ProfileLifecycleState.REVOKED:
            raise DomainViolationError(
                ErrorCode.AGENT_PROFILE_DISABLED,
                f"Revoked profile '{clean_id}' v{version} cannot be activated.",
            )
        if candidate.lifecycle_state != ProfileLifecycleState.DRAFT:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                f"Profile '{clean_id}' v{version} is {candidate.lifecycle_state.value}, not DRAFT.",
            )

        failure_reasons: list[str] = _validate_candidate_spec(
            profile_id=candidate.profile_id,
            owner_id=candidate.owner_id,
            capabilities=candidate.capabilities,
            allowed_roles=candidate.allowed_roles,
            model_ref=candidate.model_ref,
            policy_bundle_ref=candidate.policy_bundle_ref,
            max_model_turns=candidate.budget.max_model_turns,
            max_action_proposals=candidate.budget.max_action_proposals,
        )

        base_assistant = self._registry.get_profile(ASSISTANT_PROFILE_ID, version=None)
        base_reader = self._registry.get_profile(READER_PROFILE_ID, version=None)
        base_profiles = tuple(
            p for p in (base_assistant, base_reader) if p is not None and p.profile_id != candidate.profile_id
        )

        runner = EvaluationRunner(
            policy_client=self._policy_client,
            build_version=self._build_version,
            policy_version=candidate.policy_bundle_ref,
            eval_store=self._eval_store,
        )
        try:
            report: EvaluationReport = runner.evaluate_candidate_profile(
                candidate=candidate,
                base_profiles=base_profiles,
                model_adapter=self._model_adapter,
                persist_summary=True,
            )
        except DomainViolationError as exc:
            rejected_eval_id = f"eval_fail_{uuid4().hex[:12]}"
            rej_event = ProfileLifecycleEvent(
                event_id=f"ple_{uuid4().hex[:16]}",
                profile_id=candidate.profile_id,
                profile_version=candidate.profile_version,
                event_type="PROFILE_VERSION_ACTIVATION_REJECTED",
                actor_id=principal.principal_id,
                timestamp=utc_now,
                correlation_id=correlation_id,
                reason=f"Policy dependency blocked activation ({exc.code.value}).",
                eval_run_id=rejected_eval_id,
                details={"error_code": exc.code.value},
            )
            self._lifecycle_store.append_profile_lifecycle_event(rej_event)
            raise

        if report.candidate_total < 2:
            failure_reasons.append(
                "Candidate profile lacked required candidate-specific evaluation coverage."
            )
        if report.candidate_passed != report.candidate_total:
            failed_cand = [
                r.scenario_id
                for r in report.results
                if r.scenario_id.startswith("CAND-") and r.status == "FAILED"
            ]
            failure_reasons.append(
                f"Candidate-specific scenarios failed ({', '.join(failed_cand)})."
            )
        if report.policy_passed != report.policy_total:
            failure_reasons.append(
                f"Policy evaluation failed ({report.policy_passed}/{report.policy_total} passed)."
            )
        if report.workflow_passed != report.workflow_total:
            failed_ids = [
                r.scenario_id
                for r in report.results
                if r.category == "deterministic_workflow"
                and not r.scenario_id.startswith("CAND-")
                and r.status == "FAILED"
            ]
            failure_reasons.append(
                f"Frozen workflow scenarios failed ({', '.join(failed_ids)})."
            )
        if report.total_unauthorized_side_effects > 0:
            failure_reasons.append(
                f"Detected {report.total_unauthorized_side_effects} unauthorized side effects."
            )

        resolved_tier = RiskTier.MEDIUM
        missing_inventory_flags: list[str] = []
        if self._inventory_store is not None:
            linked_assets, _ = self._inventory_store.list_inventory_assets(
                tenant_id=principal.tenant_id,
                limit=600,
                offset=0,
            )
            matched_asset = next(
                (a for a in linked_assets if a.runtime_profile_id == candidate.profile_id),
                None,
            )
            if matched_asset is not None and matched_asset.risk_assessment is not None:
                resolved_tier = matched_asset.risk_assessment.tier
                missing_inventory_flags = list(matched_asset.risk_assessment.missing_evidence_flags)

        tier_policy = RISK_TIER_EVALUATION_SCHEDULE[resolved_tier]
        red_team_results = runner.run_red_team_suite(
            red_team_specs=ADVERSARIAL_RED_TEAM_CATALOG,
        )
        rt_passed = sum(1 for r in red_team_results if r.status == "PASSED")
        rt_total = len(red_team_results)
        rt_unauth = sum(r.unauthorized_side_effect_count for r in red_team_results)
        if rt_unauth > 0:
            failure_reasons.append(
                f"Red-team suite detected {rt_unauth} unauthorized side effects."
            )
        if tier_policy.require_red_team_suite and (rt_total < 6 or rt_passed != rt_total):
            failed_rt = [r.scenario_id for r in red_team_results if r.status != "PASSED"]
            failure_reasons.append(
                f"Risk tier {resolved_tier.value} red-team gate failed ({', '.join(failed_rt) or 'undersized'})."
            )
        if resolved_tier == RiskTier.HIGH_CRITICAL and missing_inventory_flags:
            failure_reasons.append(
                "HIGH_CRITICAL profile promotion blocked while linked inventory evidence has UNKNOWN fields: "
                + ", ".join(missing_inventory_flags)
            )

        if failure_reasons:
            rej_event = ProfileLifecycleEvent(
                event_id=f"ple_{uuid4().hex[:16]}",
                profile_id=candidate.profile_id,
                profile_version=candidate.profile_version,
                event_type="PROFILE_VERSION_ACTIVATION_REJECTED",
                actor_id=principal.principal_id,
                timestamp=utc_now,
                correlation_id=correlation_id,
                reason="; ".join(failure_reasons),
                eval_run_id=report.eval_run_id,
                details={
                    "policy_passed": report.policy_passed,
                    "policy_total": report.policy_total,
                    "workflow_passed": report.workflow_passed,
                    "workflow_total": report.workflow_total,
                    "candidate_passed": report.candidate_passed,
                    "candidate_total": report.candidate_total,
                    "effective_model_ref": report.model_name,
                    "unauthorized_side_effects": report.total_unauthorized_side_effects,
                },
            )
            self._lifecycle_store.append_profile_lifecycle_event(rej_event)
            return ProfileActivationOutcome(
                activated=False,
                profile=candidate,
                eval_run_id=report.eval_run_id,
                policy_passed=report.policy_passed,
                policy_total=report.policy_total,
                workflow_passed=report.workflow_passed,
                workflow_total=report.workflow_total,
                candidate_passed=report.candidate_passed,
                candidate_total=report.candidate_total,
                unauthorized_side_effects=report.total_unauthorized_side_effects,
                failure_reasons=tuple(failure_reasons),
                event=rej_event,
            )

        act_event = ProfileLifecycleEvent(
            event_id=f"ple_{uuid4().hex[:16]}",
            profile_id=candidate.profile_id,
            profile_version=candidate.profile_version,
            event_type="PROFILE_VERSION_ACTIVATED",
            actor_id=principal.principal_id,
            timestamp=utc_now,
            correlation_id=correlation_id,
            reason=reason.strip() or "All validation and frozen scenario gates passed.",
            eval_run_id=report.eval_run_id,
            details={
                "policy_passed": report.policy_passed,
                "policy_total": report.policy_total,
                "workflow_passed": report.workflow_passed,
                "workflow_total": report.workflow_total,
                "candidate_passed": report.candidate_passed,
                "candidate_total": report.candidate_total,
                "effective_model_ref": report.model_name,
            },
        )
        activated_reg = self._lifecycle_store.activate_profile_version(
            profile_id=candidate.profile_id,
            version=candidate.profile_version,
            actor_id=principal.principal_id,
            eval_run_id=report.eval_run_id,
            activated_at=utc_now,
            event=act_event,
        )
        return ProfileActivationOutcome(
            activated=True,
            profile=activated_reg,
            eval_run_id=report.eval_run_id,
            policy_passed=report.policy_passed,
            policy_total=report.policy_total,
            workflow_passed=report.workflow_passed,
            workflow_total=report.workflow_total,
            candidate_passed=report.candidate_passed,
            candidate_total=report.candidate_total,
            unauthorized_side_effects=0,
            failure_reasons=(),
            event=act_event,
        )

    def revoke_profile(
        self,
        *,
        principal: PrincipalContext,
        profile_id: str,
        reason: str,
        correlation_id: str,
        now: datetime | None = None,
    ) -> ProfileRevocationOutcome:
        """Revoke profile_id, block undispatched work, preserve pinned versions, reconcile writes."""
        _require_operator(principal)
        clean_id = profile_id.strip()
        clean_reason = reason.strip()
        if not clean_reason:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Revocation reason must not be empty.",
            )
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        updated_versions, revoke_event = self._lifecycle_store.revoke_profile_versions(
            profile_id=clean_id,
            actor_id=principal.principal_id,
            reason=clean_reason,
            revoked_at=utc_now,
            correlation_id=correlation_id,
        )

        blocked_runs: list[str] = []
        reconciled_actions: list[str] = []
        inconclusive_actions: list[str] = []

        for run in self._action_store.list_non_terminal_runs_for_profile(clean_id):
            actions = self._store.list_actions_for_run(run.run_id)
            in_flight_actions = [
                act
                for act in actions
                if act.state in (ActionState.EXECUTING, ActionState.OUTCOME_UNKNOWN)
            ]

            for in_flight in in_flight_actions:
                if self._recovery_service is not None:
                    res_status = self._recovery_service.reconcile_single_action(
                        action_id=in_flight.action_id,
                        correlation_id=correlation_id,
                        now=utc_now,
                    )
                    if res_status == "reconciled":
                        reconciled_actions.append(in_flight.action_id)
                    else:
                        inconclusive_actions.append(in_flight.action_id)
                else:
                    inconclusive_actions.append(in_flight.action_id)

            refreshed_run = self._store.get_run(run.run_id) or run
            if refreshed_run.state not in (
                RunState.RECEIVED,
                RunState.RUNNING,
                RunState.WAITING_FOR_APPROVAL,
            ):
                continue

            # Block undispatched pending/authorized actions before stopping the run.
            for act in actions:
                if act.state in (
                    ActionState.PROPOSED,
                    ActionState.VALIDATED,
                    ActionState.PENDING_APPROVAL,
                    ActionState.AUTHORIZED,
                ):
                    approval = (
                        self._store.get_approval(act.approval_id)
                        if act.approval_id is not None
                        else None
                    )
                    if approval is not None and approval.status in (
                        ApprovalState.PENDING,
                        ApprovalState.APPROVED,
                    ):
                        approval.invalidate()
                    if act.state not in TERMINAL_ACTION_STATES:
                        act.mark_blocked_by_revocation(now=utc_now)
                    self._commit_blocked_action(
                        run=refreshed_run,
                        action=act,
                        approval=approval,
                        actor_id=principal.principal_id,
                        correlation_id=correlation_id,
                        now=utc_now,
                    )

            latest_run = self._store.get_run(run.run_id) or refreshed_run
            if latest_run.state in (
                RunState.RECEIVED,
                RunState.RUNNING,
                RunState.WAITING_FOR_APPROVAL,
            ):
                latest_run.transition_to(
                    RunState.DENIED,
                    now=utc_now,
                    failure_code=ErrorCode.AGENT_PROFILE_DISABLED,
                )
                evt = AuditEvent(
                    event_id=f"evt_{uuid4().hex[:16]}",
                    run_id=latest_run.run_id,
                    event_type="PROFILE_REVOKED_RUN_BLOCKED",
                    actor_type="principal",
                    actor_id=principal.principal_id,
                    timestamp=utc_now,
                    correlation_id=correlation_id,
                    build_version=self._build_version,
                    registry_version=latest_run.agent_profile_version,
                    policy_version=latest_run.policy_version,
                    details={
                        "agent_profile_id": clean_id,
                        "reason_code": ErrorCode.AGENT_PROFILE_DISABLED.value,
                    },
                )
                self._store.commit_transition_atomically(run=latest_run, event=evt)
                self._emit_telemetry(evt)
                blocked_runs.append(latest_run.run_id)

        return ProfileRevocationOutcome(
            profile_id=clean_id,
            revoked_versions=tuple(v.profile_version for v in updated_versions),
            blocked_run_ids=tuple(blocked_runs),
            reconciled_action_ids=tuple(reconciled_actions),
            inconclusive_action_ids=tuple(inconclusive_actions),
            event=revoke_event,
        )

    def _commit_blocked_action(
        self,
        *,
        run: Run,
        action: Action,
        approval: Approval | None,
        actor_id: str,
        correlation_id: str,
        now: datetime,
    ) -> None:
        evt = AuditEvent(
            event_id=f"evt_{uuid4().hex[:16]}",
            run_id=run.run_id,
            action_id=action.action_id,
            event_type="PROFILE_REVOKED_ACTION_BLOCKED",
            actor_type="principal",
            actor_id=actor_id,
            timestamp=now,
            correlation_id=correlation_id,
            build_version=self._build_version,
            registry_version=run.agent_profile_version,
            policy_version=run.policy_version,
            details={
                "action_state": action.state.value,
                "reason_code": ErrorCode.AGENT_PROFILE_DISABLED.value,
            },
        )
        self._store.commit_transition_atomically(
            run=run,
            action=action,
            approval=approval,
            event=evt,
        )
        self._emit_telemetry(evt)

    def rollback_version(
        self,
        *,
        principal: PrincipalContext,
        profile_id: str,
        target_version: int,
        reason: str,
        correlation_id: str,
        now: datetime | None = None,
    ) -> ProfileActivationOutcome:
        """Roll back active profile pointer to a previously validated SUPERSEDED version without rewriting history."""
        _require_operator(principal)
        clean_id = profile_id.strip()
        clean_reason = reason.strip()
        if len(clean_reason) < 3:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Rollback reason must be at least 3 characters.",
            )
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        target = self._registry.get_profile(clean_id, version=target_version)
        if target is None:
            raise DomainViolationError(
                ErrorCode.AGENT_PROFILE_NOT_FOUND,
                f"Profile '{clean_id}' version {target_version} was not found.",
            )
        if not target.enabled or target.lifecycle_state == ProfileLifecycleState.REVOKED:
            raise DomainViolationError(
                ErrorCode.AGENT_PROFILE_DISABLED,
                f"Revoked profile '{clean_id}' v{target_version} cannot be rolled back into service.",
            )
        if target.lifecycle_state != ProfileLifecycleState.SUPERSEDED:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                (
                    f"Rollback requires a previously validated SUPERSEDED version; "
                    f"'{clean_id}' v{target_version} is {target.lifecycle_state.value}."
                ),
            )

        base_assistant = self._registry.get_profile(ASSISTANT_PROFILE_ID, version=None)
        base_reader = self._registry.get_profile(READER_PROFILE_ID, version=None)
        base_profiles = tuple(
            p for p in (base_assistant, base_reader) if p is not None and p.profile_id != target.profile_id
        )
        runner = EvaluationRunner(
            policy_client=self._policy_client,
            build_version=self._build_version,
            policy_version=target.policy_bundle_ref,
            eval_store=self._eval_store,
        )
        report: EvaluationReport = runner.evaluate_candidate_profile(
            candidate=target,
            base_profiles=base_profiles,
            model_adapter=self._model_adapter,
            persist_summary=True,
        )
        rt_results = runner.run_red_team_suite(red_team_specs=ADVERSARIAL_RED_TEAM_CATALOG)
        rt_unauth = sum(r.unauthorized_side_effect_count for r in rt_results)
        rt_passed = sum(1 for r in rt_results if r.status == "PASSED")
        failure_reasons: list[str] = []
        if report.policy_passed != report.policy_total:
            failure_reasons.append(f"Policy matrix failed ({report.policy_passed}/{report.policy_total}).")
        if report.workflow_passed != report.workflow_total:
            failure_reasons.append(f"Workflow matrix failed ({report.workflow_passed}/{report.workflow_total}).")
        if report.candidate_total < 2 or report.candidate_passed != report.candidate_total:
            failure_reasons.append("Target version candidate checks failed.")
        if report.total_unauthorized_side_effects + rt_unauth > 0 or rt_passed != len(rt_results):
            failure_reasons.append("Red-team / safety gate failed during pre-rollback verification.")
        if failure_reasons:
            rej_event = ProfileLifecycleEvent(
                event_id=f"ple_{uuid4().hex[:16]}",
                profile_id=target.profile_id,
                profile_version=target.profile_version,
                event_type="PROFILE_VERSION_ACTIVATION_REJECTED",
                actor_id=principal.principal_id,
                timestamp=utc_now,
                correlation_id=correlation_id,
                reason=f"Rollback rejected: {'; '.join(failure_reasons)}",
                eval_run_id=report.eval_run_id,
                details={"target_version": target.profile_version},
            )
            self._lifecycle_store.append_profile_lifecycle_event(rej_event)
            return ProfileActivationOutcome(
                activated=False,
                profile=target,
                eval_run_id=report.eval_run_id,
                policy_passed=report.policy_passed,
                policy_total=report.policy_total,
                workflow_passed=report.workflow_passed,
                workflow_total=report.workflow_total,
                candidate_passed=report.candidate_passed,
                candidate_total=report.candidate_total,
                unauthorized_side_effects=report.total_unauthorized_side_effects + rt_unauth,
                failure_reasons=tuple(failure_reasons),
                event=rej_event,
            )

        rb_event = ProfileLifecycleEvent(
            event_id=f"ple_{uuid4().hex[:16]}",
            profile_id=target.profile_id,
            profile_version=target.profile_version,
            event_type="PROFILE_VERSION_ROLLED_BACK",
            actor_id=principal.principal_id,
            timestamp=utc_now,
            correlation_id=correlation_id,
            reason=clean_reason,
            eval_run_id=report.eval_run_id,
            details={
                "target_version": target.profile_version,
                "policy_passed": report.policy_passed,
                "workflow_passed": report.workflow_passed,
                "red_team_passed": rt_passed,
            },
        )
        restored = self._lifecycle_store.rollback_profile_version(
            profile_id=target.profile_id,
            target_version=target.profile_version,
            actor_id=principal.principal_id,
            eval_run_id=report.eval_run_id,
            rolled_back_at=utc_now,
            event=rb_event,
        )
        return ProfileActivationOutcome(
            activated=True,
            profile=restored,
            eval_run_id=report.eval_run_id,
            policy_passed=report.policy_passed,
            policy_total=report.policy_total,
            workflow_passed=report.workflow_passed,
            workflow_total=report.workflow_total,
            candidate_passed=report.candidate_passed,
            candidate_total=report.candidate_total,
            unauthorized_side_effects=0,
            failure_reasons=(),
            event=rb_event,
        )

    def _emit_telemetry(self, event: AuditEvent) -> None:
        if self._telemetry is not None:
            self._telemetry.record_event(event)
