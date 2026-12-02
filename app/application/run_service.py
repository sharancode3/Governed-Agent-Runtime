"""Shared runtime service resolving pinned profiles and routing actions through PEP + Executor."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from app.agents.model_adapter import SUPPORTED_MODEL_REFS
from app.domain.entities import (
    Action,
    AuditEvent,
    AuthorizationDecision,
    ModelProposalCandidate,
    PrincipalContext,
    Run,
)
from app.domain.ports import (
    AgentRegistryPort,
    PersistencePort,
    PolicyDecisionPort,
    TelemetryPort,
    WorkflowStorePort,
)
from app.domain.states import DomainViolationError, ErrorCode, RunState
from app.policy.executor import AuthorizationSealAuthority
from app.policy.pep import GatewayOutcome, PolicyEnforcementPoint


@dataclass(frozen=True)
class ActionProposalSubmission:
    """Result of validating and gating one proposal through the shared runtime boundary."""

    outcome: GatewayOutcome

    @property
    def action(self) -> Action:
        return self.outcome.action

    @property
    def decision(self) -> AuthorizationDecision | None:
        return self.outcome.decision


class SharedRuntimeService:
    """Common control-plane service shared identically by all registered profiles."""

    def __init__(
        self,
        *,
        registry: AgentRegistryPort,
        build_version: str,
        policy_client: PolicyDecisionPort | None = None,
        pep: PolicyEnforcementPoint | None = None,
        persistence: PersistencePort | None = None,
        telemetry: TelemetryPort | None = None,
        effective_model_ref: str | None = None,
        profile_suspension_checker: Callable[[str], bool] | None = None,
    ) -> None:
        self._registry = registry
        self._build_version = build_version
        self._persistence = persistence
        self._telemetry = telemetry
        self._effective_model_ref = effective_model_ref
        self._profile_suspension_checker = profile_suspension_checker

        if pep is not None:
            self._pep: PolicyEnforcementPoint | None = pep
        elif policy_client is not None:
            self._pep = PolicyEnforcementPoint(
                policy_client=policy_client,
                authority=AuthorizationSealAuthority(),
                build_version=build_version,
                persistence=persistence,
                telemetry=telemetry,
            )
        else:
            self._pep = None

    def create_run(
        self,
        *,
        principal: PrincipalContext,
        agent_profile_id: str,
        task_summary: str,
        correlation_id: str,
        now: datetime | None = None,
        run_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> Run:
        """Resolve authorized profile selector, pin immutable version, and create Run before model calls."""
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        registration = self._registry.resolve_for_run(principal, agent_profile_id)
        if (
            self._profile_suspension_checker is not None
            and self._profile_suspension_checker(registration.profile_id)
        ):
            raise DomainViolationError(
                ErrorCode.AGENT_PROFILE_DISABLED,
                f"Agent profile '{registration.profile_id}' is suspended by active incident containment.",
            )
        if self._effective_model_ref is not None and (
            registration.model_ref not in SUPPORTED_MODEL_REFS
            or registration.model_ref != self._effective_model_ref
        ):
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                (
                    f"Profile '{registration.profile_id}' v{registration.profile_version} declares "
                    f"unsupported or mismatched model_ref '{registration.model_ref}' "
                    f"(runtime effective model: '{self._effective_model_ref}')."
                ),
            )
        effective_ref = self._effective_model_ref or registration.model_ref

        run = Run(
            run_id=run_id or f"run_{uuid4().hex[:16]}",
            principal_id=principal.principal_id,
            tenant_id=principal.tenant_id,
            agent_profile_id=registration.profile_id,
            agent_profile_version=registration.profile_version,
            policy_version=registration.policy_bundle_ref,
            build_version=self._build_version,
            task_summary=task_summary,
            budget=registration.budget,
            created_at=utc_now,
            updated_at=utc_now,
            correlation_id=correlation_id,
            idempotency_key=idempotency_key,
            state=RunState.RECEIVED,
            effective_model_ref=effective_ref,
        )
        run.transition_to(RunState.RUNNING, now=utc_now)

        if self._persistence is not None:
            self._persistence.save_run(run)
        event = AuditEvent(
            event_id=f"evt_{uuid4().hex[:16]}",
            run_id=run.run_id,
            action_id=None,
            event_type="RUN_CREATED",
            actor_type="principal",
            actor_id=principal.principal_id,
            timestamp=utc_now,
            correlation_id=run.correlation_id,
            build_version=self._build_version,
            registry_version=run.agent_profile_version,
            policy_version=run.policy_version,
            details={
                "agent_profile_id": run.agent_profile_id,
                "agent_profile_version": run.agent_profile_version,
                "declared_model_ref": registration.model_ref,
                "effective_model_ref": effective_ref,
                "state": run.state.value,
            },
        )
        if self._persistence is not None:
            self._persistence.append_audit_event(event)
        if self._telemetry is not None:
            self._telemetry.record_event(event)
        return run

    def evaluate_proposal(
        self,
        *,
        run: Run,
        principal: PrincipalContext,
        candidate: ModelProposalCandidate,
        idempotency_key: str,
        now: datetime | None = None,
        action_id: str | None = None,
    ) -> ActionProposalSubmission:
        """Validate, canonicalize, and route candidate solely through PolicyEnforcementPoint."""
        if self._pep is None:
            raise DomainViolationError(
                ErrorCode.POLICY_UNAVAILABLE,
                "Policy enforcement point is not configured.",
            )
        pinned_profile = self._registry.get_profile(
            run.agent_profile_id,
            version=run.agent_profile_version,
        )
        if pinned_profile is None:
            raise DomainViolationError(
                ErrorCode.AGENT_PROFILE_NOT_FOUND,
                "Pinned agent profile version is no longer available in registry.",
            )

        outcome = self._pep.evaluate_proposal(
            run=run,
            principal=principal,
            registration=pinned_profile,
            candidate=candidate,
            idempotency_key=idempotency_key,
            now=now,
            action_id=action_id,
        )
        return ActionProposalSubmission(outcome=outcome)


class RunApplicationService:
    """API-facing run lifecycle service enforcing auth scope, profile pinning, and idempotency."""

    def __init__(
        self,
        *,
        registry: AgentRegistryPort,
        store: WorkflowStorePort,
        build_version: str,
        telemetry: TelemetryPort | None = None,
        effective_model_ref: str | None = None,
        profile_suspension_checker: Callable[[str], bool] | None = None,
    ) -> None:
        self._registry = registry
        self._store = store
        self._build_version = build_version
        self._telemetry = telemetry
        self._effective_model_ref = effective_model_ref
        self._profile_suspension_checker = profile_suspension_checker

    def create_run(
        self,
        *,
        principal: PrincipalContext,
        agent_profile_id: str,
        task_summary: str,
        correlation_id: str,
        idempotency_key: str,
        now: datetime | None = None,
    ) -> tuple[Run, bool]:
        """Resolve enabled authorized profile, pin immutable version, and create/replay Run."""
        from app.domain.entities import canonical_sha256

        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        registration = self._registry.resolve_for_run(principal, agent_profile_id)
        if (
            self._profile_suspension_checker is not None
            and self._profile_suspension_checker(registration.profile_id)
        ):
            raise DomainViolationError(
                ErrorCode.AGENT_PROFILE_DISABLED,
                f"Agent profile '{registration.profile_id}' is suspended by active incident containment.",
            )
        if self._effective_model_ref is not None and (
            registration.model_ref not in SUPPORTED_MODEL_REFS
            or registration.model_ref != self._effective_model_ref
        ):
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                (
                    f"Profile '{registration.profile_id}' v{registration.profile_version} declares "
                    f"unsupported or mismatched model_ref '{registration.model_ref}' "
                    f"(runtime effective model: '{self._effective_model_ref}')."
                ),
            )
        effective_ref = self._effective_model_ref or registration.model_ref
        self._store.upsert_principal(principal)

        run = Run(
            run_id=f"run_{uuid4().hex[:16]}",
            principal_id=principal.principal_id,
            tenant_id=principal.tenant_id,
            agent_profile_id=registration.profile_id,
            agent_profile_version=registration.profile_version,
            policy_version=registration.policy_bundle_ref,
            build_version=self._build_version,
            task_summary=task_summary,
            budget=registration.budget,
            created_at=utc_now,
            updated_at=utc_now,
            correlation_id=correlation_id,
            idempotency_key=idempotency_key,
            state=RunState.RECEIVED,
            effective_model_ref=effective_ref,
        )
        run.transition_to(RunState.RUNNING, now=utc_now)

        request_hash = canonical_sha256(
            {
                "principal_id": principal.principal_id,
                "agent_profile_id": registration.profile_id,
                "task": task_summary,
            }
        )
        saved_run, replayed = self._store.create_run_idempotent(
            run=run,
            request_hash=request_hash,
        )
        if not replayed:
            event = AuditEvent(
                event_id=f"evt_{uuid4().hex[:16]}",
                run_id=saved_run.run_id,
                action_id=None,
                event_type="RUN_CREATED",
                actor_type="principal",
                actor_id=principal.principal_id,
                timestamp=utc_now,
                correlation_id=correlation_id,
                build_version=self._build_version,
                registry_version=saved_run.agent_profile_version,
                policy_version=saved_run.policy_version,
                details={
                    "agent_profile_id": saved_run.agent_profile_id,
                    "agent_profile_version": saved_run.agent_profile_version,
                    "declared_model_ref": registration.model_ref,
                    "effective_model_ref": effective_ref,
                    "state": saved_run.state.value,
                },
            )
            self._store.append_audit_event(event)
            if self._telemetry is not None:
                self._telemetry.record_event(event)
        return saved_run, replayed

    def get_run(self, *, principal: PrincipalContext, run_id: str) -> Run:
        """Load one Run strictly within caller owner or same-tenant operator scope."""
        run = self._store.get_run(run_id)
        if run is None:
            raise DomainViolationError(
                ErrorCode.NOT_FOUND,
                f"Run '{run_id}' was not found.",
            )
        self._assert_read_access(principal, run)
        return run

    def list_runs(
        self,
        *,
        principal: PrincipalContext,
        state: RunState | None = None,
        agent_profile_id: str | None = None,
        requester_principal_id: str | None = None,
        created_after: datetime | None = None,
        created_before: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Run], int]:
        """List runs strictly scoped by principal/tenant/operator role with bounded pagination."""
        if limit < 1 or limit > 200:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Pagination limit must be between 1 and 200.",
            )
        if offset < 0:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Pagination offset must be non-negative.",
            )

        clean_requester = requester_principal_id.strip() if requester_principal_id else None
        if clean_requester == "":
            clean_requester = None
        clean_profile = agent_profile_id.strip() if agent_profile_id else None
        if clean_profile == "":
            clean_profile = None

        norm_after = (
            created_after.astimezone(timezone.utc)
            if created_after is not None and created_after.tzinfo is not None
            else (created_after.replace(tzinfo=timezone.utc) if created_after is not None else None)
        )
        norm_before = (
            created_before.astimezone(timezone.utc)
            if created_before is not None and created_before.tzinfo is not None
            else (created_before.replace(tzinfo=timezone.utc) if created_before is not None else None)
        )
        if norm_after is not None and norm_before is not None and norm_after > norm_before:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "created_after must not exceed created_before.",
            )

        is_operator = "operator" in principal.roles
        if clean_requester is not None:
            if not is_operator and clean_requester != principal.principal_id:
                raise DomainViolationError(
                    ErrorCode.FORBIDDEN,
                    "Only operators may filter runs by another principal.",
                )
            scoped_principal_id: str | None = clean_requester
        else:
            scoped_principal_id = None if is_operator else principal.principal_id

        return self._store.list_runs_scoped(
            tenant_id=principal.tenant_id,
            principal_id=scoped_principal_id,
            state=state,
            agent_profile_id=clean_profile,
            created_after=norm_after,
            created_before=norm_before,
            limit=limit,
            offset=offset,
        )

    def list_run_events(
        self,
        *,
        principal: PrincipalContext,
        run_id: str,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AuditEvent], int]:
        """List paginated redacted audit events for an authorized Run."""
        run = self.get_run(principal=principal, run_id=run_id)
        return self._store.list_audit_events_paginated(run.run_id, limit=limit, offset=offset)

    def cancel_run(
        self,
        *,
        principal: PrincipalContext,
        run_id: str,
        reason: str | None = None,
        now: datetime | None = None,
    ) -> tuple[Run, bool]:
        """Cancel a run atomically if no in-flight action awaits reconciliation."""
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        cleaned_reason = (reason or "USER_CANCELLED").strip() or "USER_CANCELLED"
        return self._store.cancel_run_atomically(
            run_id=run_id,
            actor=principal,
            reason=cleaned_reason,
            build_version=self._build_version,
            now=utc_now,
        )

    @staticmethod
    def _assert_read_access(principal: PrincipalContext, run: Run) -> None:
        is_owner = run.principal_id == principal.principal_id and run.tenant_id == principal.tenant_id
        is_operator = "operator" in principal.roles and run.tenant_id == principal.tenant_id
        if not (is_owner or is_operator):
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "Principal is not authorized to read this Run.",
            )
