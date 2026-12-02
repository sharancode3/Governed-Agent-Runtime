"""Server-owned immutable profile registry and safe read-only catalog service."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime
from uuid import uuid4

from app.domain.entities import (
    AgentRegistration,
    PrincipalContext,
    ProfileLifecycleEvent,
    RunBudget,
)
from app.domain.states import DomainViolationError, ErrorCode, ProfileLifecycleState
from app.registry.seed import DEFAULT_P0_MODEL_REF, build_temporary_seed_profiles


@dataclass(frozen=True)
class AgentProfileSummary:
    """Safe read-only catalog projection exposing no secrets or credentials."""

    profile_id: str
    profile_version: int
    enabled: bool
    capabilities: tuple[str, ...]
    model_ref: str
    policy_bundle_ref: str
    max_model_turns: int
    max_action_proposals: int

    @classmethod
    def from_registration(cls, reg: AgentRegistration) -> AgentProfileSummary:
        """Build a safe public catalog projection from an AgentRegistration."""
        return cls(
            profile_id=reg.profile_id,
            profile_version=reg.profile_version,
            enabled=reg.enabled,
            capabilities=tuple(sorted(reg.capabilities)),
            model_ref=reg.model_ref,
            policy_bundle_ref=reg.policy_bundle_ref,
            max_model_turns=reg.budget.max_model_turns,
            max_action_proposals=reg.budget.max_action_proposals,
        )


class InMemoryAgentRegistry:
    """In-memory implementation of AgentRegistryPort with immutable profile versions.

    Temporary P0 storage until Phase 4 wires PostgreSQL persistence.
    Mutating or overwriting an existing (profile_id, profile_version) pair is forbidden.
    """

    def __init__(
        self,
        initial_profiles: Iterable[AgentRegistration] | None = None,
        *,
        active_versions: dict[str, int] | None = None,
    ) -> None:
        self._versions: dict[tuple[str, int], AgentRegistration] = {}
        self._active_versions: dict[str, int] = {}
        self._lifecycle_events: list[ProfileLifecycleEvent] = []

        profiles = (
            list(initial_profiles)
            if initial_profiles is not None
            else list(build_temporary_seed_profiles())
        )
        for profile in profiles:
            self._register_immutable(profile, activate=False)

        if active_versions is not None:
            for profile_id, version in active_versions.items():
                if (profile_id, version) not in self._versions:
                    raise DomainViolationError(
                        ErrorCode.AGENT_PROFILE_NOT_FOUND,
                        f"Configured active version ({profile_id}, v{version}) does not exist.",
                    )
                self._active_versions[profile_id] = version
        else:
            for (profile_id, version) in sorted(self._versions):
                self._active_versions[profile_id] = version

    @classmethod
    def with_p0_seed(cls, *, model_ref: str = DEFAULT_P0_MODEL_REF) -> InMemoryAgentRegistry:
        """Construct registry pre-seeded with the immutable P0 expense profiles."""
        return cls(build_temporary_seed_profiles(model_ref=model_ref))

    def _register_immutable(self, registration: AgentRegistration, *, activate: bool) -> None:
        key = (registration.profile_id, registration.profile_version)
        if key in self._versions:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                f"Profile version '{registration.profile_id}' v{registration.profile_version} is immutable and already exists.",
            )
        self._versions[key] = registration
        if activate or registration.profile_id not in self._active_versions:
            self._active_versions[registration.profile_id] = registration.profile_version

    def list_accessible_profiles(self, principal: PrincipalContext) -> list[AgentRegistration]:
        """List active, enabled profiles the authenticated principal is permitted to invoke."""
        visible: list[AgentRegistration] = []
        for profile_id in sorted(self._active_versions):
            version = self._active_versions[profile_id]
            reg = self._versions[(profile_id, version)]
            if reg.enabled and bool(principal.roles & reg.allowed_roles):
                visible.append(reg)
        return visible

    def list_profile_summaries(self, principal: PrincipalContext) -> list[AgentProfileSummary]:
        """Return safe read-only catalog views filtered to caller access."""
        return [
            AgentProfileSummary.from_registration(reg)
            for reg in self.list_accessible_profiles(principal)
        ]

    def get_profile(
        self,
        profile_id: str,
        version: int | None = None,
    ) -> AgentRegistration | None:
        """Fetch an exact immutable profile version (or active version when omitted)."""
        if not isinstance(profile_id, str) or not profile_id.strip():
            return None
        normalized_id = profile_id.strip()
        resolved_version = version if version is not None else self._active_versions.get(normalized_id)
        if resolved_version is None:
            return None
        return self._versions.get((normalized_id, resolved_version))

    def get_profile_summary(
        self,
        principal: PrincipalContext,
        profile_id: str,
        version: int | None = None,
    ) -> AgentProfileSummary:
        """Authorize caller access and return a safe profile catalog projection."""
        registration = self._authorize_profile_access(principal, profile_id, version=version)
        return AgentProfileSummary.from_registration(registration)

    def resolve_for_run(self, principal: PrincipalContext, profile_id: str) -> AgentRegistration:
        """Validate untrusted profile selector, caller access, and enabled state for new runs."""
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise DomainViolationError(
                ErrorCode.AGENT_PROFILE_NOT_FOUND,
                "Requested agent profile is unavailable.",
            )
        return self._authorize_profile_access(principal, profile_id.strip(), version=None)

    def _authorize_profile_access(
        self,
        principal: PrincipalContext,
        profile_id: str,
        *,
        version: int | None,
    ) -> AgentRegistration:
        registration = self.get_profile(profile_id, version=version)
        if registration is None:
            versions = self.list_profile_versions(profile_id)
            if versions and any(v.lifecycle_state == ProfileLifecycleState.REVOKED for v in versions):
                raise DomainViolationError(
                    ErrorCode.AGENT_PROFILE_DISABLED,
                    "Requested agent profile has been revoked.",
                )
            # Safe error: do not expose valid profile IDs or registry state.
            raise DomainViolationError(
                ErrorCode.AGENT_PROFILE_NOT_FOUND,
                "Requested agent profile is unavailable.",
            )
        if not registration.enabled:
            # Reject disabled profiles without disclosing internal model/capability settings.
            raise DomainViolationError(
                ErrorCode.AGENT_PROFILE_DISABLED,
                "Requested agent profile is not enabled.",
            )
        if not (principal.roles & registration.allowed_roles):
            # Reject unauthorized callers without exposing profile metadata.
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "Principal is not authorized to access the requested agent profile.",
            )
        return registration

    def list_profile_versions(self, profile_id: str) -> list[AgentRegistration]:
        """List all immutable versions registered for profile_id newest-first."""
        normalized = profile_id.strip()
        items = [reg for (pid, _ver), reg in self._versions.items() if pid == normalized]
        return sorted(items, key=lambda r: r.profile_version, reverse=True)

    def list_all_profile_versions(self) -> list[AgentRegistration]:
        """List all immutable profile versions across all profiles."""
        return sorted(
            self._versions.values(),
            key=lambda r: (r.profile_id, -r.profile_version),
        )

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
    ) -> AgentRegistration:
        """Create the next sequential immutable DRAFT version in memory."""
        existing = self.list_profile_versions(profile_id)
        next_ver = max((r.profile_version for r in existing), default=0) + 1
        reg = AgentRegistration(
            profile_id=profile_id,
            profile_version=next_ver,
            owner_id=owner_id,
            enabled=True,
            capabilities=capabilities,
            model_ref=model_ref,
            policy_bundle_ref=policy_bundle_ref,
            budget=RunBudget(
                max_model_turns=max_model_turns,
                max_action_proposals=max_action_proposals,
            ),
            allowed_roles=allowed_roles,
            created_at=created_at,
            lifecycle_state=ProfileLifecycleState.DRAFT,
            is_active=False,
        )
        self._versions[(profile_id, next_ver)] = reg
        self._lifecycle_events.append(
            ProfileLifecycleEvent(
                event_id=event.event_id,
                profile_id=profile_id,
                profile_version=next_ver,
                event_type=event.event_type,
                actor_id=event.actor_id,
                timestamp=event.timestamp,
                correlation_id=event.correlation_id,
                reason=event.reason,
                eval_run_id=event.eval_run_id,
                details=event.details,
            )
        )
        return reg

    def activate_profile_version(
        self,
        *,
        profile_id: str,
        version: int,
        actor_id: str,
        eval_run_id: str,
        activated_at: datetime,
        event: ProfileLifecycleEvent,
    ) -> AgentRegistration:
        """Activate a DRAFT version and mark any previous active version SUPERSEDED."""
        target = self._versions.get((profile_id, version))
        if target is None:
            raise DomainViolationError(
                ErrorCode.AGENT_PROFILE_NOT_FOUND,
                f"Profile '{profile_id}' version {version} was not found.",
            )
        if not target.enabled or target.lifecycle_state == ProfileLifecycleState.REVOKED:
            raise DomainViolationError(
                ErrorCode.AGENT_PROFILE_DISABLED,
                f"Revoked profile version '{profile_id}' v{version} cannot be activated.",
            )
        if target.lifecycle_state != ProfileLifecycleState.DRAFT:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                f"Profile version '{profile_id}' v{version} is {target.lifecycle_state.value}, not DRAFT.",
            )
        prev_ver = self._active_versions.get(profile_id)
        if prev_ver is not None and (profile_id, prev_ver) in self._versions:
            prev = self._versions[(profile_id, prev_ver)]
            self._versions[(profile_id, prev_ver)] = replace(
                prev,
                is_active=False,
                lifecycle_state=ProfileLifecycleState.SUPERSEDED,
            )
        updated = replace(
            target,
            is_active=True,
            enabled=True,
            lifecycle_state=ProfileLifecycleState.ACTIVE,
            activated_by=actor_id,
            activated_at=activated_at,
            activation_eval_run_id=eval_run_id,
        )
        self._versions[(profile_id, version)] = updated
        self._active_versions[profile_id] = version
        self._lifecycle_events.append(event)
        return updated

    def rollback_profile_version(
        self,
        *,
        profile_id: str,
        target_version: int,
        actor_id: str,
        eval_run_id: str,
        rolled_back_at: datetime,
        event: ProfileLifecycleEvent,
    ) -> AgentRegistration:
        """Reactivate a previously validated SUPERSEDED version without altering history."""
        target = self._versions.get((profile_id, target_version))
        if target is None:
            raise DomainViolationError(
                ErrorCode.AGENT_PROFILE_NOT_FOUND,
                f"Profile '{profile_id}' version {target_version} was not found.",
            )
        if not target.enabled or target.lifecycle_state == ProfileLifecycleState.REVOKED:
            raise DomainViolationError(
                ErrorCode.AGENT_PROFILE_DISABLED,
                f"Revoked profile version '{profile_id}' v{target_version} cannot be rolled back.",
            )
        if target.lifecycle_state != ProfileLifecycleState.SUPERSEDED:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                (
                    f"Profile version '{profile_id}' v{target_version} is "
                    f"{target.lifecycle_state.value}, not SUPERSEDED."
                ),
            )
        prev_ver = self._active_versions.get(profile_id)
        if prev_ver is not None and (profile_id, prev_ver) in self._versions:
            prev = self._versions[(profile_id, prev_ver)]
            self._versions[(profile_id, prev_ver)] = replace(
                prev,
                is_active=False,
                lifecycle_state=ProfileLifecycleState.SUPERSEDED,
            )
        updated = replace(
            target,
            is_active=True,
            enabled=True,
            lifecycle_state=ProfileLifecycleState.ACTIVE,
            activated_by=actor_id,
            activated_at=rolled_back_at,
            activation_eval_run_id=eval_run_id,
        )
        self._versions[(profile_id, target_version)] = updated
        self._active_versions[profile_id] = target_version
        self._lifecycle_events.append(event)
        return updated

    def append_profile_lifecycle_event(self, event: ProfileLifecycleEvent) -> None:
        self._lifecycle_events.append(event)

    def list_profile_lifecycle_events(self, profile_id: str) -> list[ProfileLifecycleEvent]:
        normalized = profile_id.strip()
        return [e for e in self._lifecycle_events if e.profile_id == normalized]

    def revoke_profile_versions(
        self,
        *,
        profile_id: str,
        actor_id: str,
        reason: str,
        revoked_at: datetime,
        correlation_id: str,
        eval_run_id: str | None = None,
    ) -> tuple[list[AgentRegistration], ProfileLifecycleEvent]:
        """Revoke active/draft versions for profile_id in memory."""
        versions = self.list_profile_versions(profile_id)
        if not versions:
            raise DomainViolationError(
                ErrorCode.AGENT_PROFILE_NOT_FOUND,
                f"Agent profile '{profile_id}' was not found.",
            )
        self._active_versions.pop(profile_id, None)
        updated: list[AgentRegistration] = []
        for reg in versions:
            rev = replace(
                reg,
                enabled=False,
                is_active=False,
                lifecycle_state=ProfileLifecycleState.REVOKED,
                revoked_by=reg.revoked_by or actor_id,
                revoked_at=reg.revoked_at or revoked_at,
                revocation_reason=reg.revocation_reason or reason,
            )
            self._versions[(profile_id, reg.profile_version)] = rev
            updated.append(rev)
        event = ProfileLifecycleEvent(
            event_id=f"ple_{uuid4().hex[:16]}",
            profile_id=profile_id,
            profile_version=updated[0].profile_version,
            event_type="PROFILE_REVOKED",
            actor_id=actor_id,
            timestamp=revoked_at,
            correlation_id=correlation_id,
            reason=reason,
            eval_run_id=eval_run_id,
            details={"revoked_versions": [r.profile_version for r in updated]},
        )
        self._lifecycle_events.append(event)
        return updated, event
