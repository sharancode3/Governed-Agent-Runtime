"""Transactional PostgreSQL repositories for domain entities and agent registry."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import psycopg
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from app.domain.entities import (
    Action,
    ActionResolution,
    AgentRegistration,
    Approval,
    AuditEvent,
    AuthorizationDecision,
    CanonicalAction,
    PrincipalContext,
    ProfileLifecycleEvent,
    Run,
    RunBudget,
    ToolExecution,
)
from app.domain.states import (
    ActionState,
    ApprovalState,
    DecisionOutcome,
    DecisionSource,
    DomainViolationError,
    ErrorCode,
    ManualResolutionOutcome,
    ProfileLifecycleState,
    RunState,
    ToolResultClass,
    validate_run_transition,
)
from app.persistence.db import db_transaction
from app.registry.seed import DEFAULT_P0_MODEL_REF, build_temporary_seed_profiles


class PostgresAgentRegistry:
    """PostgreSQL-backed immutable versioned agent profile catalog implementing AgentRegistryPort."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def seed_profiles(
        self,
        profiles: Iterable[AgentRegistration] | None = None,
        *,
        active_profile_versions: dict[str, int] | None = None,
        model_ref: str = DEFAULT_P0_MODEL_REF,
    ) -> None:
        """Idempotently seed immutable profile versions without overwriting existing versions."""
        items = (
            list(profiles)
            if profiles is not None
            else list(build_temporary_seed_profiles(model_ref=model_ref))
        )
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                for reg in items:
                    cur.execute(
                        """
                        INSERT INTO agent_registry (
                            profile_id, profile_version, owner_id, enabled,
                            capabilities, allowed_roles, model_ref, policy_bundle_ref,
                            max_model_turns, max_action_proposals, is_active, created_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, FALSE, %s)
                        ON CONFLICT (profile_id, profile_version) DO NOTHING
                        """,
                        (
                            reg.profile_id,
                            reg.profile_version,
                            reg.owner_id,
                            reg.enabled,
                            Jsonb(sorted(reg.capabilities)),
                            Jsonb(sorted(reg.allowed_roles)),
                            reg.model_ref,
                            reg.policy_bundle_ref,
                            reg.budget.max_model_turns,
                            reg.budget.max_action_proposals,
                            reg.created_at,
                        ),
                    )
                if active_profile_versions is not None:
                    for pid, ver in active_profile_versions.items():
                        cur.execute(
                            """
                            UPDATE agent_registry
                            SET is_active = FALSE,
                                lifecycle_state = CASE
                                    WHEN lifecycle_state = 'ACTIVE' THEN 'SUPERSEDED'
                                    ELSE lifecycle_state
                                END
                            WHERE profile_id = %s
                            """,
                            (pid,),
                        )
                        cur.execute(
                            """
                            UPDATE agent_registry
                            SET is_active = TRUE,
                                lifecycle_state = CASE WHEN enabled THEN 'ACTIVE' ELSE 'REVOKED' END
                            WHERE profile_id = %s AND profile_version = %s
                            """,
                            (pid, ver),
                        )
                else:
                    # Activate latest seeded version only if the profile has no active version yet.
                    seen_ids = sorted({reg.profile_id for reg in items})
                    for pid in seen_ids:
                        cur.execute(
                            """
                            SELECT 1 FROM agent_registry
                            WHERE profile_id = %s AND is_active = TRUE
                            """,
                            (pid,),
                        )
                        if cur.fetchone() is None:
                            cur.execute(
                                """
                                UPDATE agent_registry
                                SET is_active = TRUE,
                                    lifecycle_state = CASE WHEN enabled THEN 'ACTIVE' ELSE 'REVOKED' END
                                WHERE profile_id = %s
                                  AND profile_version = (
                                      SELECT MAX(profile_version) FROM agent_registry WHERE profile_id = %s
                                  )
                                """,
                                (pid, pid),
                            )

    def list_accessible_profiles(self, principal: PrincipalContext) -> list[AgentRegistration]:
        """List active, enabled profiles visible to the caller."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT profile_id, profile_version, owner_id, enabled,
                           capabilities, allowed_roles, model_ref, policy_bundle_ref,
                           max_model_turns, max_action_proposals, created_at,
                           lifecycle_state, is_active, activated_by, activated_at,
                           activation_eval_run_id, revoked_by, revoked_at, revocation_reason
                    FROM agent_registry
                    WHERE is_active = TRUE AND enabled = TRUE
                    ORDER BY profile_id ASC
                    """
                )
                rows = cur.fetchall()

        visible: list[AgentRegistration] = []
        for row in rows:
            reg = _row_to_agent_registration(row)
            if principal.roles & reg.allowed_roles:
                visible.append(reg)
        return visible

    def get_profile(
        self,
        profile_id: str,
        version: int | None = None,
    ) -> AgentRegistration | None:
        """Load an exact immutable profile version or current active version."""
        if not isinstance(profile_id, str) or not profile_id.strip():
            return None
        pid = profile_id.strip()
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                if version is not None:
                    cur.execute(
                        """
                        SELECT profile_id, profile_version, owner_id, enabled,
                               capabilities, allowed_roles, model_ref, policy_bundle_ref,
                               max_model_turns, max_action_proposals, created_at,
                               lifecycle_state, is_active, activated_by, activated_at,
                               activation_eval_run_id, revoked_by, revoked_at, revocation_reason
                        FROM agent_registry
                        WHERE profile_id = %s AND profile_version = %s
                        """,
                        (pid, version),
                    )
                else:
                    cur.execute(
                        """
                        SELECT profile_id, profile_version, owner_id, enabled,
                               capabilities, allowed_roles, model_ref, policy_bundle_ref,
                               max_model_turns, max_action_proposals, created_at,
                               lifecycle_state, is_active, activated_by, activated_at,
                               activation_eval_run_id, revoked_by, revoked_at, revocation_reason
                        FROM agent_registry
                        WHERE profile_id = %s AND is_active = TRUE
                        """,
                        (pid,),
                    )
                row = cur.fetchone()
        return _row_to_agent_registration(row) if row is not None else None

    def resolve_for_run(self, principal: PrincipalContext, profile_id: str) -> AgentRegistration:
        """Resolve an untrusted profile selector safely against enabled active registry rows."""
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise DomainViolationError(
                ErrorCode.AGENT_PROFILE_NOT_FOUND,
                "Requested agent profile is unavailable.",
            )
        pid = profile_id.strip()
        reg = self.get_profile(pid, version=None)
        if reg is None:
            versions = self.list_profile_versions(pid)
            if versions and any(v.lifecycle_state == ProfileLifecycleState.REVOKED for v in versions):
                raise DomainViolationError(
                    ErrorCode.AGENT_PROFILE_DISABLED,
                    "Requested agent profile has been revoked.",
                )
            raise DomainViolationError(
                ErrorCode.AGENT_PROFILE_NOT_FOUND,
                "Requested agent profile is unavailable.",
            )
        if not reg.enabled:
            raise DomainViolationError(
                ErrorCode.AGENT_PROFILE_DISABLED,
                "Requested agent profile is not enabled.",
            )
        if not (principal.roles & reg.allowed_roles):
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "Principal is not authorized to access the requested agent profile.",
            )
        return reg

    def list_profile_versions(self, profile_id: str) -> list[AgentRegistration]:
        """List all immutable versions registered for profile_id newest-first."""
        if not isinstance(profile_id, str) or not profile_id.strip():
            return []
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT profile_id, profile_version, owner_id, enabled,
                           capabilities, allowed_roles, model_ref, policy_bundle_ref,
                           max_model_turns, max_action_proposals, created_at,
                           lifecycle_state, is_active, activated_by, activated_at,
                           activation_eval_run_id, revoked_by, revoked_at, revocation_reason
                    FROM agent_registry
                    WHERE profile_id = %s
                    ORDER BY profile_version DESC
                    """,
                    (profile_id.strip(),),
                )
                rows = cur.fetchall()
        return [_row_to_agent_registration(row) for row in rows]

    def list_all_profile_versions(self) -> list[AgentRegistration]:
        """List all immutable profile versions across all profile IDs."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT profile_id, profile_version, owner_id, enabled,
                           capabilities, allowed_roles, model_ref, policy_bundle_ref,
                           max_model_turns, max_action_proposals, created_at,
                           lifecycle_state, is_active, activated_by, activated_at,
                           activation_eval_run_id, revoked_by, revoked_at, revocation_reason
                    FROM agent_registry
                    ORDER BY profile_id ASC, profile_version DESC
                    """
                )
                rows = cur.fetchall()
        return [_row_to_agent_registration(row) for row in rows]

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
        """Create the next immutable DRAFT profile version and audit lifecycle event atomically."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT COALESCE(MAX(profile_version), 0)
                    FROM agent_registry
                    WHERE profile_id = %s
                    """,
                    (profile_id,),
                )
                row = cur.fetchone()
                next_version = int(row[0]) + 1 if row is not None else 1

                reg = AgentRegistration(
                    profile_id=profile_id,
                    profile_version=next_version,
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
                cur.execute(
                    """
                    INSERT INTO agent_registry (
                        profile_id, profile_version, owner_id, enabled,
                        capabilities, allowed_roles, model_ref, policy_bundle_ref,
                        max_model_turns, max_action_proposals, is_active,
                        lifecycle_state, created_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, FALSE, 'DRAFT', %s)
                    """,
                    (
                        reg.profile_id,
                        reg.profile_version,
                        reg.owner_id,
                        reg.enabled,
                        Jsonb(sorted(reg.capabilities)),
                        Jsonb(sorted(reg.allowed_roles)),
                        reg.model_ref,
                        reg.policy_bundle_ref,
                        reg.budget.max_model_turns,
                        reg.budget.max_action_proposals,
                        reg.created_at,
                    ),
                )
                draft_event = ProfileLifecycleEvent(
                    event_id=event.event_id,
                    profile_id=reg.profile_id,
                    profile_version=reg.profile_version,
                    event_type=event.event_type,
                    actor_id=event.actor_id,
                    timestamp=event.timestamp,
                    correlation_id=event.correlation_id,
                    reason=event.reason,
                    eval_run_id=event.eval_run_id,
                    details=event.details,
                )
                self._insert_lifecycle_event(cur, draft_event)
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
        """Promote a validated DRAFT version to ACTIVE while marking prior ACTIVE as SUPERSEDED."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT profile_version, enabled, lifecycle_state, is_active
                    FROM agent_registry
                    WHERE profile_id = %s
                    FOR UPDATE
                    """,
                    (profile_id,),
                )
                rows = cur.fetchall()
                target = next((r for r in rows if int(r[0]) == version), None)
                if target is None:
                    raise DomainViolationError(
                        ErrorCode.AGENT_PROFILE_NOT_FOUND,
                        f"Profile '{profile_id}' version {version} was not found.",
                    )
                if not target[1] or target[2] == ProfileLifecycleState.REVOKED.value:
                    raise DomainViolationError(
                        ErrorCode.AGENT_PROFILE_DISABLED,
                        f"Revoked profile version '{profile_id}' v{version} cannot be activated.",
                    )
                if target[2] != ProfileLifecycleState.DRAFT.value:
                    raise DomainViolationError(
                        ErrorCode.CONFLICT,
                        f"Profile version '{profile_id}' v{version} is in state {target[2]}, not DRAFT.",
                    )

                cur.execute(
                    """
                    UPDATE agent_registry
                    SET is_active = FALSE,
                        lifecycle_state = 'SUPERSEDED'
                    WHERE profile_id = %s AND is_active = TRUE
                    """,
                    (profile_id,),
                )
                cur.execute(
                    """
                    UPDATE agent_registry
                    SET is_active = TRUE,
                        enabled = TRUE,
                        lifecycle_state = 'ACTIVE',
                        activated_by = %s,
                        activated_at = %s,
                        activation_eval_run_id = %s
                    WHERE profile_id = %s AND profile_version = %s
                    """,
                    (actor_id, activated_at, eval_run_id, profile_id, version),
                )
                self._insert_lifecycle_event(cur, event)
                cur.execute(
                    """
                    SELECT profile_id, profile_version, owner_id, enabled,
                           capabilities, allowed_roles, model_ref, policy_bundle_ref,
                           max_model_turns, max_action_proposals, created_at,
                           lifecycle_state, is_active, activated_by, activated_at,
                           activation_eval_run_id, revoked_by, revoked_at, revocation_reason
                    FROM agent_registry
                    WHERE profile_id = %s AND profile_version = %s
                    """,
                    (profile_id, version),
                )
                updated_row = cur.fetchone()
        if updated_row is None:  # pragma: no cover
            raise DomainViolationError(ErrorCode.AGENT_PROFILE_NOT_FOUND, "Activated profile vanished.")
        return _row_to_agent_registration(updated_row)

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
        """Reactivate a previously validated SUPERSEDED immutable version without altering history."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT profile_version, enabled, lifecycle_state
                    FROM agent_registry
                    WHERE profile_id = %s
                    FOR UPDATE
                    """,
                    (profile_id,),
                )
                rows = cur.fetchall()
                target = next((r for r in rows if int(r[0]) == target_version), None)
                if target is None:
                    raise DomainViolationError(
                        ErrorCode.AGENT_PROFILE_NOT_FOUND,
                        f"Profile '{profile_id}' version {target_version} was not found.",
                    )
                if not target[1] or target[2] == ProfileLifecycleState.REVOKED.value:
                    raise DomainViolationError(
                        ErrorCode.AGENT_PROFILE_DISABLED,
                        f"Revoked profile version '{profile_id}' v{target_version} cannot be rolled back.",
                    )
                if target[2] != ProfileLifecycleState.SUPERSEDED.value:
                    raise DomainViolationError(
                        ErrorCode.CONFLICT,
                        f"Profile version '{profile_id}' v{target_version} is {target[2]}, not SUPERSEDED.",
                    )
                cur.execute(
                    """
                    UPDATE agent_registry
                    SET is_active = FALSE,
                        lifecycle_state = 'SUPERSEDED'
                    WHERE profile_id = %s AND is_active = TRUE
                    """,
                    (profile_id,),
                )
                cur.execute(
                    """
                    UPDATE agent_registry
                    SET is_active = TRUE,
                        enabled = TRUE,
                        lifecycle_state = 'ACTIVE',
                        activated_by = %s,
                        activated_at = %s,
                        activation_eval_run_id = %s
                    WHERE profile_id = %s AND profile_version = %s
                    """,
                    (actor_id, rolled_back_at, eval_run_id, profile_id, target_version),
                )
                self._insert_lifecycle_event(cur, event)
                cur.execute(
                    """
                    SELECT profile_id, profile_version, owner_id, enabled,
                           capabilities, allowed_roles, model_ref, policy_bundle_ref,
                           max_model_turns, max_action_proposals, created_at,
                           lifecycle_state, is_active, activated_by, activated_at,
                           activation_eval_run_id, revoked_by, revoked_at, revocation_reason
                    FROM agent_registry
                    WHERE profile_id = %s AND profile_version = %s
                    """,
                    (profile_id, target_version),
                )
                updated_row = cur.fetchone()
        if updated_row is None:  # pragma: no cover
            raise DomainViolationError(ErrorCode.AGENT_PROFILE_NOT_FOUND, "Rolled-back profile vanished.")
        return _row_to_agent_registration(updated_row)

    def append_profile_lifecycle_event(self, event: ProfileLifecycleEvent) -> None:
        """Persist an append-only profile lifecycle governance event."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                self._insert_lifecycle_event(cur, event)

    def list_profile_lifecycle_events(self, profile_id: str) -> list[ProfileLifecycleEvent]:
        """List ordered lifecycle governance events for profile_id."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT event_id, profile_id, profile_version, event_type,
                           actor_id, event_timestamp, correlation_id, reason, eval_run_id, details
                    FROM agent_lifecycle_events
                    WHERE profile_id = %s
                    ORDER BY seq_num ASC
                    """,
                    (profile_id.strip(),),
                )
                rows = cur.fetchall()
        return [
            ProfileLifecycleEvent(
                event_id=r[0],
                profile_id=r[1],
                profile_version=r[2],
                event_type=r[3],
                actor_id=r[4],
                timestamp=r[5],
                correlation_id=r[6],
                reason=r[7],
                eval_run_id=r[8],
                details=dict(r[9] or {}),
            )
            for r in rows
        ]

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
        """Revoke active/draft versions of profile_id without erasing historical version rows."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT profile_version
                    FROM agent_registry
                    WHERE profile_id = %s
                    ORDER BY profile_version DESC
                    FOR UPDATE
                    """,
                    (profile_id,),
                )
                versions = cur.fetchall()
                if not versions:
                    raise DomainViolationError(
                        ErrorCode.AGENT_PROFILE_NOT_FOUND,
                        f"Agent profile '{profile_id}' was not found.",
                    )
                latest_version = int(versions[0][0])
                cur.execute(
                    """
                    UPDATE agent_registry
                    SET enabled = FALSE,
                        is_active = FALSE,
                        lifecycle_state = 'REVOKED',
                        revoked_by = COALESCE(revoked_by, %s),
                        revoked_at = COALESCE(revoked_at, %s),
                        revocation_reason = COALESCE(revocation_reason, %s)
                    WHERE profile_id = %s
                    """,
                    (actor_id, revoked_at, reason, profile_id),
                )
                event = ProfileLifecycleEvent(
                    event_id=f"ple_{uuid4().hex[:16]}",
                    profile_id=profile_id,
                    profile_version=latest_version,
                    event_type="PROFILE_REVOKED",
                    actor_id=actor_id,
                    timestamp=revoked_at,
                    correlation_id=correlation_id,
                    reason=reason,
                    eval_run_id=eval_run_id,
                    details={"revoked_versions": [int(v[0]) for v in versions]},
                )
                self._insert_lifecycle_event(cur, event)
                cur.execute(
                    """
                    SELECT profile_id, profile_version, owner_id, enabled,
                           capabilities, allowed_roles, model_ref, policy_bundle_ref,
                           max_model_turns, max_action_proposals, created_at,
                           lifecycle_state, is_active, activated_by, activated_at,
                           activation_eval_run_id, revoked_by, revoked_at, revocation_reason
                    FROM agent_registry
                    WHERE profile_id = %s
                    ORDER BY profile_version DESC
                    """,
                    (profile_id,),
                )
                updated_rows = cur.fetchall()
        return [_row_to_agent_registration(r) for r in updated_rows], event

    @staticmethod
    def _insert_lifecycle_event(cur: psycopg.Cursor[Any], event: ProfileLifecycleEvent) -> None:
        cur.execute(
            """
            INSERT INTO agent_lifecycle_events (
                event_id, profile_id, profile_version, event_type,
                actor_id, event_timestamp, correlation_id, reason, eval_run_id, details
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                event.event_id,
                event.profile_id,
                event.profile_version,
                event.event_type,
                event.actor_id,
                event.timestamp,
                event.correlation_id,
                event.reason,
                event.eval_run_id,
                Jsonb(dict(event.details)),
            ),
        )


class PostgresPersistenceRepository:
    """PostgreSQL repository implementing PersistencePort and transactional idempotency."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def upsert_principal(self, principal: PrincipalContext) -> None:
        """Persist synthetic principal fixture record."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO principals (principal_id, roles, tenant_id, auth_method, created_at)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (principal_id) DO UPDATE
                    SET roles = EXCLUDED.roles,
                        tenant_id = EXCLUDED.tenant_id,
                        auth_method = EXCLUDED.auth_method
                    """,
                    (
                        principal.principal_id,
                        Jsonb(sorted(principal.roles)),
                        principal.tenant_id,
                        principal.auth_method,
                        datetime.now(timezone.utc),
                    ),
                )

    def create_run_idempotent(
        self,
        *,
        run: Run,
        request_hash: str,
    ) -> tuple[Run, bool]:
        """Insert Run using scoped idempotency key; reuse matching replay or reject conflict."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                if run.idempotency_key is not None:
                    cur.execute(
                        """
                        INSERT INTO runs (
                            run_id, principal_id, tenant_id, agent_profile_id, agent_profile_version,
                            policy_version, build_version, task_summary, state,
                            max_model_turns, max_action_proposals,
                            consumed_model_turns, consumed_action_proposals,
                            pending_approval_id, failure_code, limit_reason,
                            correlation_id, idempotency_key,
                            prior_run_id, version, created_at, updated_at, finished_at,
                            effective_model_ref, idempotency_request_hash
                        )
                        VALUES (
                            %s, %s, %s, %s, %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                        )
                        ON CONFLICT (principal_id, agent_profile_id, idempotency_key)
                            WHERE idempotency_key IS NOT NULL
                        DO NOTHING
                        RETURNING run_id
                        """,
                        (*_run_params(run), request_hash),
                    )
                    inserted = cur.fetchone()
                    if inserted is not None:
                        return run, False

                    cur.execute(
                        """
                        SELECT run_id, principal_id, tenant_id, agent_profile_id, agent_profile_version,
                               policy_version, build_version, task_summary, state,
                               max_model_turns, max_action_proposals,
                               consumed_model_turns, consumed_action_proposals,
                               pending_approval_id, failure_code, limit_reason,
                               correlation_id, idempotency_key, idempotency_request_hash,
                               prior_run_id, version, created_at, updated_at, finished_at,
                               effective_model_ref
                        FROM runs
                        WHERE principal_id = %s AND agent_profile_id = %s AND idempotency_key = %s
                        """,
                        (run.principal_id, run.agent_profile_id, run.idempotency_key),
                    )
                    row = cur.fetchone()
                    if row is None:
                        raise DomainViolationError(
                            ErrorCode.DEPENDENCY_NOT_READY,
                            "Idempotent run lookup failed unexpectedly.",
                        )
                    existing_hash = row[18]
                    if existing_hash != request_hash:
                        raise DomainViolationError(
                            ErrorCode.IDEMPOTENCY_CONFLICT,
                            "Idempotency-Key reused with a different normalized run request.",
                        )
                    return _row_to_run(row), True

                cur.execute(
                    """
                    INSERT INTO runs (
                        run_id, principal_id, tenant_id, agent_profile_id, agent_profile_version,
                        policy_version, build_version, task_summary, state,
                        max_model_turns, max_action_proposals,
                        consumed_model_turns, consumed_action_proposals,
                        pending_approval_id, failure_code, limit_reason,
                        correlation_id, idempotency_key,
                        prior_run_id, version, created_at, updated_at, finished_at,
                        effective_model_ref, idempotency_request_hash
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                    )
                    """,
                    (*_run_params(run), request_hash),
                )
                return run, False

    def save_run(self, run: Run) -> None:
        """Insert or update a Run using optimistic version ordering."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                self._upsert_run(cur, run)

    def get_run(self, run_id: str) -> Run | None:
        """Load a Run by ID."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT run_id, principal_id, tenant_id, agent_profile_id, agent_profile_version,
                           policy_version, build_version, task_summary, state,
                           max_model_turns, max_action_proposals,
                           consumed_model_turns, consumed_action_proposals,
                           pending_approval_id, failure_code, limit_reason,
                           correlation_id, idempotency_key, idempotency_request_hash,
                           prior_run_id, version, created_at, updated_at, finished_at,
                           effective_model_ref
                    FROM runs
                    WHERE run_id = %s
                    """,
                    (run_id,),
                )
                row = cur.fetchone()
        return _row_to_run(row) if row is not None else None

    def register_action_idempotent(
        self,
        *,
        action: Action,
        principal_id: str,
    ) -> tuple[Action, bool]:
        """Persist Action atomically respecting principal+tool+idempotency_key uniqueness."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO actions (
                        action_id, run_id, principal_id, tool, target,
                        canonical_arguments, resource_version, action_digest, idempotency_key,
                        state, authorization_decision_id, approval_id, attempt_count,
                        result_class, failure_code, created_at, updated_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (principal_id, tool, idempotency_key) DO NOTHING
                    RETURNING action_id
                    """,
                    _action_params(action, principal_id=principal_id),
                )
                inserted = cur.fetchone()
                if inserted is not None:
                    return action, False

                cur.execute(
                    """
                    SELECT action_id, run_id, principal_id, tool, target,
                           canonical_arguments, resource_version, action_digest, idempotency_key,
                           state, authorization_decision_id, approval_id, attempt_count,
                           result_class, failure_code, created_at, updated_at
                    FROM actions
                    WHERE principal_id = %s AND tool = %s AND idempotency_key = %s
                    """,
                    (principal_id, action.canonical_action.tool, action.idempotency_key),
                )
                row = cur.fetchone()
                if row is None:
                    raise DomainViolationError(
                        ErrorCode.DEPENDENCY_NOT_READY,
                        "Idempotent action lookup failed unexpectedly.",
                    )
                existing = _row_to_action(row)
                # Verify matching canonical operation parameters (without action_id differences blocking replay)
                if not _same_canonical_action(existing.canonical_action, action.canonical_action):
                    raise DomainViolationError(
                        ErrorCode.IDEMPOTENCY_CONFLICT,
                        "Action idempotency key reused with a different canonical payload.",
                    )
                return existing, True

    def save_action(self, action: Action) -> None:
        """Persist or update Action state."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                self._upsert_action(cur, action)

    def get_action(self, action_id: str) -> Action | None:
        """Load an Action by ID."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT action_id, run_id, principal_id, tool, target,
                           canonical_arguments, resource_version, action_digest, idempotency_key,
                           state, authorization_decision_id, approval_id, attempt_count,
                           result_class, failure_code, created_at, updated_at
                    FROM actions
                    WHERE action_id = %s
                    """,
                    (action_id,),
                )
                row = cur.fetchone()
        return _row_to_action(row) if row is not None else None

    def save_decision(self, decision: AuthorizationDecision) -> None:
        """Persist an AuthorizationDecision record."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                self._insert_decision(cur, decision)

    def get_decision(self, decision_id: str) -> AuthorizationDecision | None:
        """Fetch AuthorizationDecision by ID."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT decision_id, action_id, source, decision, reason_code,
                           registry_version, policy_id, policy_version,
                           obligations, input_digest, evaluated_at
                    FROM authorization_decisions
                    WHERE decision_id = %s
                    """,
                    (decision_id,),
                )
                row = cur.fetchone()
        return _row_to_decision(row) if row is not None else None

    def save_approval(self, approval: Approval) -> None:
        """Persist or update an Approval record, enforcing one-pending-per-action DB constraint."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                self._upsert_approval(cur, approval)

    def get_approval(self, approval_id: str) -> Approval | None:
        """Fetch an Approval by ID."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT approval_id, action_id, run_id, action_digest,
                           requester_principal_id, agent_profile_id, agent_profile_version,
                           policy_version, status, approver_id, decision_comment,
                           created_at, expires_at, decided_at
                    FROM approvals
                    WHERE approval_id = %s
                    """,
                    (approval_id,),
                )
                row = cur.fetchone()
        return _row_to_approval(row) if row is not None else None

    def save_tool_execution(self, execution: ToolExecution) -> None:
        """Persist or update a ToolExecution attempt record before/after dispatch."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO tool_executions (
                        execution_id, action_id, downstream_idempotency_key,
                        attempt_sequence, dispatched_at, responded_at,
                        result_class, outcome_ref, error_code
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (execution_id) DO UPDATE
                    SET responded_at = EXCLUDED.responded_at,
                        result_class = EXCLUDED.result_class,
                        outcome_ref = EXCLUDED.outcome_ref,
                        error_code = EXCLUDED.error_code
                    """,
                    (
                        execution.execution_id,
                        execution.action_id,
                        execution.downstream_idempotency_key,
                        execution.attempt_sequence,
                        execution.dispatched_at,
                        execution.responded_at,
                        execution.result_class.value if execution.result_class else None,
                        execution.outcome_ref,
                        execution.error_code.value if execution.error_code else None,
                    ),
                )

    def list_tool_executions(self, action_id: str) -> list[ToolExecution]:
        """List execution attempts for an Action in ascending sequence order."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT execution_id, action_id, downstream_idempotency_key,
                           attempt_sequence, dispatched_at, responded_at,
                           result_class, outcome_ref, error_code
                    FROM tool_executions
                    WHERE action_id = %s
                    ORDER BY attempt_sequence ASC
                    """,
                    (action_id,),
                )
                rows = cur.fetchall()
        return [_row_to_tool_execution(row) for row in rows]

    def append_audit_event(self, event: AuditEvent) -> None:
        """Append an AuditEvent row."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                self._insert_audit_event(cur, event)

    def list_audit_events(self, run_id: str) -> list[AuditEvent]:
        """Fetch ordered audit events for a Run."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT event_id, run_id, action_id, event_type, actor_type, actor_id,
                           event_timestamp, registry_version, policy_version, build_version,
                           correlation_id, details
                    FROM audit_events
                    WHERE run_id = %s
                    ORDER BY seq_num ASC
                    """,
                    (run_id,),
                )
                rows = cur.fetchall()
        return [_row_to_audit_event(row) for row in rows]

    def get_principal(self, principal_id: str) -> PrincipalContext | None:
        """Fetch a persisted synthetic principal record by ID."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT principal_id, roles, tenant_id, auth_method
                    FROM principals
                    WHERE principal_id = %s
                    """,
                    (principal_id,),
                )
                row = cur.fetchone()
        if row is None:
            return None
        return PrincipalContext(
            principal_id=row[0],
            roles=frozenset(row[1]),
            tenant_id=row[2],
            auth_method=row[3],
        )

    def list_actions_for_run(self, run_id: str) -> list[Action]:
        """List all persisted actions belonging to a Run ordered by creation timestamp."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT action_id, run_id, principal_id, tool, target,
                           canonical_arguments, resource_version, action_digest, idempotency_key,
                           state, authorization_decision_id, approval_id, attempt_count,
                           result_class, failure_code, created_at, updated_at
                    FROM actions
                    WHERE run_id = %s
                    ORDER BY created_at ASC
                    """,
                    (run_id,),
                )
                rows = cur.fetchall()
        return [_row_to_action(row) for row in rows]

    def list_audit_events_paginated(
        self,
        run_id: str,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AuditEvent], int]:
        """Fetch a page of ordered audit events for a Run along with total count."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) FROM audit_events WHERE run_id = %s",
                    (run_id,),
                )
                count_row = cur.fetchone()
                total = int(count_row[0]) if count_row is not None else 0
                cur.execute(
                    """
                    SELECT event_id, run_id, action_id, event_type, actor_type, actor_id,
                           event_timestamp, registry_version, policy_version, build_version,
                           correlation_id, details
                    FROM audit_events
                    WHERE run_id = %s
                    ORDER BY seq_num ASC
                    LIMIT %s OFFSET %s
                    """,
                    (run_id, limit, offset),
                )
                rows = cur.fetchall()
        return [_row_to_audit_event(row) for row in rows], total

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
    ) -> tuple[list[Run], int]:
        """List runs strictly scoped by tenant and optional owner/state/profile/time filters."""
        conditions: list[str] = ["tenant_id = %s"]
        params: list[Any] = [tenant_id]
        if principal_id is not None:
            conditions.append("principal_id = %s")
            params.append(principal_id)
        if state is not None:
            conditions.append("state = %s")
            params.append(state.value)
        if agent_profile_id is not None:
            conditions.append("agent_profile_id = %s")
            params.append(agent_profile_id)
        if created_after is not None:
            conditions.append("created_at >= %s")
            params.append(created_after)
        if created_before is not None:
            conditions.append("created_at <= %s")
            params.append(created_before)

        where_sql = " AND ".join(conditions)
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT COUNT(*) FROM runs WHERE {where_sql}",  # noqa: S608
                    params,
                )
                count_row = cur.fetchone()
                total = int(count_row[0]) if count_row is not None else 0

                cur.execute(
                    f"""
                    SELECT run_id, principal_id, tenant_id, agent_profile_id, agent_profile_version,
                           policy_version, build_version, task_summary, state,
                           max_model_turns, max_action_proposals,
                           consumed_model_turns, consumed_action_proposals,
                           pending_approval_id, failure_code, limit_reason,
                           correlation_id, idempotency_key, idempotency_request_hash,
                           prior_run_id, version, created_at, updated_at, finished_at,
                           effective_model_ref
                    FROM runs
                    WHERE {where_sql}
                    ORDER BY created_at DESC, run_id DESC
                    LIMIT %s OFFSET %s
                    """,  # noqa: S608
                    [*params, limit, offset],
                )
                rows = cur.fetchall()
        return [_row_to_run(row) for row in rows], total

    def list_approvals_scoped(
        self,
        *,
        tenant_id: str,
        status: ApprovalState | None = ApprovalState.PENDING,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[tuple[Approval, Action, AuthorizationDecision | None]], int]:
        """List approvals with normalized action and decision context inside tenant scope."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                status_val = status.value if status is not None else None
                cur.execute(
                    """
                    SELECT COUNT(*)
                    FROM approvals a
                    JOIN runs r ON r.run_id = a.run_id
                    WHERE r.tenant_id = %s
                      AND (%s::text IS NULL OR a.status = %s)
                    """,
                    (tenant_id, status_val, status_val),
                )
                count_row = cur.fetchone()
                total = int(count_row[0]) if count_row is not None else 0

                cur.execute(
                    """
                    SELECT
                        a.approval_id, a.action_id, a.run_id, a.action_digest,
                        a.requester_principal_id, a.agent_profile_id, a.agent_profile_version,
                        a.policy_version, a.status, a.approver_id, a.decision_comment,
                        a.created_at, a.expires_at, a.decided_at,
                        act.action_id, act.run_id, act.principal_id, act.tool, act.target,
                        act.canonical_arguments, act.resource_version, act.action_digest,
                        act.idempotency_key, act.state, act.authorization_decision_id,
                        act.approval_id, act.attempt_count, act.result_class, act.failure_code,
                        act.created_at, act.updated_at,
                        d.decision_id, d.action_id, d.source, d.decision, d.reason_code,
                        d.registry_version, d.policy_id, d.policy_version,
                        d.obligations, d.input_digest, d.evaluated_at
                    FROM approvals a
                    JOIN runs r ON r.run_id = a.run_id
                    JOIN actions act ON act.action_id = a.action_id
                    LEFT JOIN authorization_decisions d ON d.decision_id = act.authorization_decision_id
                    WHERE r.tenant_id = %s
                      AND (%s::text IS NULL OR a.status = %s)
                    ORDER BY a.created_at DESC
                    LIMIT %s OFFSET %s
                    """,
                    (tenant_id, status_val, status_val, limit, offset),
                )
                rows = cur.fetchall()

        results: list[tuple[Approval, Action, AuthorizationDecision | None]] = []
        for row in rows:
            apr = _row_to_approval(row[:14])
            act = _row_to_action(row[14:31])
            dec = _row_to_decision(row[31:42]) if row[31] is not None else None
            results.append((apr, act, dec))
        return results, total

    def get_approval_with_context(
        self, approval_id: str
    ) -> tuple[Approval, Action, Run, AuthorizationDecision | None] | None:
        """Load one approval alongside its normalized Action, Run, and AuthorizationDecision."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        a.approval_id, a.action_id, a.run_id, a.action_digest,
                        a.requester_principal_id, a.agent_profile_id, a.agent_profile_version,
                        a.policy_version, a.status, a.approver_id, a.decision_comment,
                        a.created_at, a.expires_at, a.decided_at,
                        act.action_id, act.run_id, act.principal_id, act.tool, act.target,
                        act.canonical_arguments, act.resource_version, act.action_digest,
                        act.idempotency_key, act.state, act.authorization_decision_id,
                        act.approval_id, act.attempt_count, act.result_class, act.failure_code,
                        act.created_at, act.updated_at,
                        r.run_id, r.principal_id, r.tenant_id, r.agent_profile_id,
                        r.agent_profile_version, r.policy_version, r.build_version,
                        r.task_summary, r.state, r.max_model_turns, r.max_action_proposals,
                        r.consumed_model_turns, r.consumed_action_proposals, r.pending_approval_id,
                        r.failure_code, r.limit_reason, r.correlation_id, r.idempotency_key,
                        r.idempotency_request_hash, r.prior_run_id, r.version,
                        r.created_at, r.updated_at, r.finished_at,
                        d.decision_id, d.action_id, d.source, d.decision, d.reason_code,
                        d.registry_version, d.policy_id, d.policy_version,
                        d.obligations, d.input_digest, d.evaluated_at
                    FROM approvals a
                    JOIN actions act ON act.action_id = a.action_id
                    JOIN runs r ON r.run_id = a.run_id
                    LEFT JOIN authorization_decisions d ON d.decision_id = act.authorization_decision_id
                    WHERE a.approval_id = %s
                    """,
                    (approval_id,),
                )
                row = cur.fetchone()
        if row is None:
            return None
        apr = _row_to_approval(row[:14])
        act = _row_to_action(row[14:31])
        run = _row_to_run(row[31:55])
        dec = _row_to_decision(row[55:66]) if row[55] is not None else None
        return apr, act, run, dec

    def decide_approval_atomically(
        self,
        *,
        approval_id: str,
        decision: ApprovalState,
        approver: PrincipalContext,
        comment: str | None,
        build_version: str,
        now: datetime,
    ) -> tuple[Approval, Action, Run, bool, bool]:
        """Lock approval/action/run rows in PostgreSQL and apply a one-time decision."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT approval_id, action_id, run_id, action_digest,
                           requester_principal_id, agent_profile_id, agent_profile_version,
                           policy_version, status, approver_id, decision_comment,
                           created_at, expires_at, decided_at
                    FROM approvals
                    WHERE approval_id = %s
                    FOR UPDATE
                    """,
                    (approval_id,),
                )
                apr_row = cur.fetchone()
                if apr_row is None:
                    raise DomainViolationError(
                        ErrorCode.NOT_FOUND,
                        f"Approval '{approval_id}' was not found.",
                    )
                approval = _row_to_approval(apr_row)

                cur.execute(
                    """
                    SELECT action_id, run_id, principal_id, tool, target,
                           canonical_arguments, resource_version, action_digest, idempotency_key,
                           state, authorization_decision_id, approval_id, attempt_count,
                           result_class, failure_code, created_at, updated_at
                    FROM actions
                    WHERE action_id = %s
                    FOR UPDATE
                    """,
                    (approval.action_id,),
                )
                act_row = cur.fetchone()
                cur.execute(
                    """
                    SELECT run_id, principal_id, tenant_id, agent_profile_id, agent_profile_version,
                           policy_version, build_version, task_summary, state,
                           max_model_turns, max_action_proposals,
                           consumed_model_turns, consumed_action_proposals,
                           pending_approval_id, failure_code, limit_reason,
                           correlation_id, idempotency_key, idempotency_request_hash,
                           prior_run_id, version, created_at, updated_at, finished_at
                    FROM runs
                    WHERE run_id = %s
                    FOR UPDATE
                    """,
                    (approval.run_id,),
                )
                run_row = cur.fetchone()
                if act_row is None or run_row is None:
                    raise DomainViolationError(
                        ErrorCode.CONFLICT,
                        "Linked action or run for approval is missing.",
                    )
                action = _row_to_action(act_row)
                run = _row_to_run(run_row)

                if run.tenant_id != approver.tenant_id:
                    raise DomainViolationError(
                        ErrorCode.FORBIDDEN,
                        "Approver belongs to a different tenant scope.",
                    )
                if approval.requester_principal_id == approver.principal_id:
                    raise DomainViolationError(
                        ErrorCode.FORBIDDEN,
                        "Self-approval is forbidden.",
                    )

                if approval.status == decision and approval.approver_id == approver.principal_id:
                    return approval, action, run, True, False
                if approval.status == ApprovalState.EXPIRED:
                    raise DomainViolationError(
                        ErrorCode.APPROVAL_EXPIRED,
                        "Approval has already expired.",
                    )
                if approval.status != ApprovalState.PENDING:
                    raise DomainViolationError(
                        ErrorCode.CONFLICT,
                        f"Approval is already in state {approval.status.value}.",
                    )

                if now >= approval.expires_at:
                    approval.expire()
                    if action.state == ActionState.PENDING_APPROVAL:
                        action.mark_expired(now=now)
                    if run.state == RunState.WAITING_FOR_APPROVAL:
                        run.transition_to(
                            RunState.DENIED,
                            now=now,
                            failure_code=ErrorCode.APPROVAL_EXPIRED,
                        )
                    self._upsert_approval(cur, approval)
                    self._upsert_action(cur, action)
                    self._upsert_run(cur, run)
                    self._insert_audit_event(
                        cur,
                        AuditEvent(
                            event_id=f"evt_{uuid4().hex[:16]}",
                            run_id=run.run_id,
                            action_id=action.action_id,
                            event_type="APPROVAL_EXPIRED",
                            actor_type="principal",
                            actor_id=approver.principal_id,
                            timestamp=now,
                            correlation_id=run.correlation_id,
                            build_version=build_version,
                            registry_version=run.agent_profile_version,
                            policy_version=run.policy_version,
                            details={"approval_id": approval.approval_id},
                        ),
                    )
                    return approval, action, run, False, True

                if action.state != ActionState.PENDING_APPROVAL or run.state != RunState.WAITING_FOR_APPROVAL:
                    raise DomainViolationError(
                        ErrorCode.CONFLICT,
                        "Run or Action is no longer awaiting approval.",
                    )

                approval.decide(
                    decision=decision,
                    approver_id=approver.principal_id,
                    decided_at=now,
                    comment=comment,
                )
                self._upsert_approval(cur, approval)

                if decision == ApprovalState.REJECTED:
                    action.mark_rejected_or_invalidated(code=ErrorCode.FORBIDDEN, now=now)
                    run.transition_to(
                        RunState.DENIED,
                        now=now,
                        failure_code=ErrorCode.FORBIDDEN,
                    )
                    self._upsert_action(cur, action)
                    self._upsert_run(cur, run)
                    event_type = "APPROVAL_REJECTED"
                else:
                    event_type = "APPROVAL_APPROVED"

                self._insert_audit_event(
                    cur,
                    AuditEvent(
                        event_id=f"evt_{uuid4().hex[:16]}",
                        run_id=run.run_id,
                        action_id=action.action_id,
                        event_type=event_type,
                        actor_type="principal",
                        actor_id=approver.principal_id,
                        timestamp=now,
                        correlation_id=run.correlation_id,
                        build_version=build_version,
                        registry_version=run.agent_profile_version,
                        policy_version=run.policy_version,
                        details={
                            "approval_id": approval.approval_id,
                            "decision": decision.value,
                            "comment_present": comment is not None,
                        },
                    ),
                )
                return approval, action, run, False, False

    def cancel_run_atomically(
        self,
        *,
        run_id: str,
        actor: PrincipalContext,
        reason: str,
        build_version: str,
        now: datetime,
    ) -> tuple[Run, bool]:
        """Cancel an eligible Run atomically, invalidating any pending approval."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT run_id, principal_id, tenant_id, agent_profile_id, agent_profile_version,
                           policy_version, build_version, task_summary, state,
                           max_model_turns, max_action_proposals,
                           consumed_model_turns, consumed_action_proposals,
                           pending_approval_id, failure_code, limit_reason,
                           correlation_id, idempotency_key, idempotency_request_hash,
                           prior_run_id, version, created_at, updated_at, finished_at
                    FROM runs
                    WHERE run_id = %s
                    FOR UPDATE
                    """,
                    (run_id,),
                )
                run_row = cur.fetchone()
                if run_row is None:
                    raise DomainViolationError(
                        ErrorCode.NOT_FOUND,
                        f"Run '{run_id}' was not found.",
                    )
                run = _row_to_run(run_row)

                is_owner = run.principal_id == actor.principal_id and run.tenant_id == actor.tenant_id
                is_operator = "operator" in actor.roles and run.tenant_id == actor.tenant_id
                if not (is_owner or is_operator):
                    raise DomainViolationError(
                        ErrorCode.FORBIDDEN,
                        "Principal is not authorized to cancel this Run.",
                    )

                cur.execute(
                    """
                    SELECT action_id, run_id, principal_id, tool, target,
                           canonical_arguments, resource_version, action_digest, idempotency_key,
                           state, authorization_decision_id, approval_id, attempt_count,
                           result_class, failure_code, created_at, updated_at
                    FROM actions
                    WHERE run_id = %s
                    FOR UPDATE
                    """,
                    (run_id,),
                )
                actions = [_row_to_action(r) for r in cur.fetchall()]
                if any(
                    a.state in (ActionState.EXECUTING, ActionState.OUTCOME_UNKNOWN) for a in actions
                ):
                    raise DomainViolationError(
                        ErrorCode.CONFLICT,
                        "Run has an in-flight or ambiguous action requiring reconciliation before finalization.",
                    )

                validate_run_transition(run.state, RunState.CANCELLED)

                approval_invalidated = False
                if run.pending_approval_id is not None:
                    cur.execute(
                        """
                        SELECT approval_id, action_id, run_id, action_digest,
                               requester_principal_id, agent_profile_id, agent_profile_version,
                               policy_version, status, approver_id, decision_comment,
                               created_at, expires_at, decided_at
                        FROM approvals
                        WHERE approval_id = %s
                        FOR UPDATE
                        """,
                        (run.pending_approval_id,),
                    )
                    apr_row = cur.fetchone()
                    if apr_row is not None:
                        apr = _row_to_approval(apr_row)
                        if apr.status == ApprovalState.PENDING:
                            apr.invalidate()
                            self._upsert_approval(cur, apr)
                            approval_invalidated = True
                        for act in actions:
                            if act.action_id == apr.action_id and act.state == ActionState.PENDING_APPROVAL:
                                act.mark_rejected_or_invalidated(code=ErrorCode.CONFLICT, now=now)
                                self._upsert_action(cur, act)

                run.transition_to(RunState.CANCELLED, now=now, limit_reason=reason)
                self._upsert_run(cur, run)
                self._insert_audit_event(
                    cur,
                    AuditEvent(
                        event_id=f"evt_{uuid4().hex[:16]}",
                        run_id=run.run_id,
                        action_id=None,
                        event_type="RUN_CANCELLED",
                        actor_type="principal",
                        actor_id=actor.principal_id,
                        timestamp=now,
                        correlation_id=run.correlation_id,
                        build_version=build_version,
                        registry_version=run.agent_profile_version,
                        policy_version=run.policy_version,
                        details={
                            "reason": reason,
                            "pending_approval_invalidated": approval_invalidated,
                            "completed_actions_preserved": sum(
                                1 for a in actions if a.state == ActionState.SUCCEEDED
                            ),
                        },
                    ),
                )
                return run, approval_invalidated

    def reserve_model_turn_atomically(
        self,
        *,
        run_id: str,
        build_version: str,
        now: datetime,
    ) -> tuple[Run, bool]:
        """Atomically reserve one model-turn slot under PostgreSQL row lock before provider call."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT run_id, principal_id, tenant_id, agent_profile_id, agent_profile_version,
                           policy_version, build_version, task_summary, state,
                           max_model_turns, max_action_proposals,
                           consumed_model_turns, consumed_action_proposals,
                           pending_approval_id, failure_code, limit_reason,
                           correlation_id, idempotency_key, idempotency_request_hash,
                           prior_run_id, version, created_at, updated_at, finished_at
                    FROM runs
                    WHERE run_id = %s
                    FOR UPDATE
                    """,
                    (run_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise DomainViolationError(
                        ErrorCode.NOT_FOUND,
                        f"Run '{run_id}' was not found.",
                    )
                run = _row_to_run(row)
                if run.state == RunState.LIMIT_REACHED:
                    return run, False
                if run.state != RunState.RUNNING:
                    raise DomainViolationError(
                        ErrorCode.CONFLICT,
                        f"Cannot reserve model turn while Run is in state {run.state.value}.",
                    )

                if run.consumed_model_turns >= run.budget.max_model_turns:
                    run.transition_to(
                        RunState.LIMIT_REACHED,
                        now=now,
                        limit_reason="MODEL_TURN_BUDGET_EXCEEDED",
                    )
                    self._upsert_run(cur, run)
                    self._insert_audit_event(
                        cur,
                        AuditEvent(
                            event_id=f"evt_{uuid4().hex[:16]}",
                            run_id=run.run_id,
                            action_id=None,
                            event_type="RUN_LIMIT_REACHED",
                            actor_type="system",
                            actor_id="BUDGET_GUARD",
                            timestamp=now,
                            correlation_id=run.correlation_id,
                            build_version=build_version,
                            registry_version=run.agent_profile_version,
                            policy_version=run.policy_version,
                            details={
                                "limit_type": "model_turns",
                                "consumed_model_turns": run.consumed_model_turns,
                                "max_model_turns": run.budget.max_model_turns,
                            },
                        ),
                    )
                    return run, False

                turn_number = run.reserve_model_turn(now=now)
                self._upsert_run(cur, run)
                self._insert_audit_event(
                    cur,
                    AuditEvent(
                        event_id=f"evt_{uuid4().hex[:16]}",
                        run_id=run.run_id,
                        action_id=None,
                        event_type="MODEL_TURN_RESERVED",
                        actor_type="system",
                        actor_id="BUDGET_GUARD",
                        timestamp=now,
                        correlation_id=run.correlation_id,
                        build_version=build_version,
                        registry_version=run.agent_profile_version,
                        policy_version=run.policy_version,
                        details={
                            "turn_number": turn_number,
                            "max_model_turns": run.budget.max_model_turns,
                        },
                    ),
                )
                return run, True

    def reserve_action_proposal_atomically(
        self,
        *,
        run_id: str,
        build_version: str,
        now: datetime,
    ) -> tuple[Run, bool]:
        """Atomically reserve one action-proposal slot under PostgreSQL row lock before validation."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT run_id, principal_id, tenant_id, agent_profile_id, agent_profile_version,
                           policy_version, build_version, task_summary, state,
                           max_model_turns, max_action_proposals,
                           consumed_model_turns, consumed_action_proposals,
                           pending_approval_id, failure_code, limit_reason,
                           correlation_id, idempotency_key, idempotency_request_hash,
                           prior_run_id, version, created_at, updated_at, finished_at
                    FROM runs
                    WHERE run_id = %s
                    FOR UPDATE
                    """,
                    (run_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise DomainViolationError(
                        ErrorCode.NOT_FOUND,
                        f"Run '{run_id}' was not found.",
                    )
                run = _row_to_run(row)
                if run.state == RunState.LIMIT_REACHED:
                    return run, False
                if run.state != RunState.RUNNING:
                    raise DomainViolationError(
                        ErrorCode.CONFLICT,
                        f"Cannot reserve action proposal while Run is in state {run.state.value}.",
                    )

                if run.consumed_action_proposals >= run.budget.max_action_proposals:
                    run.transition_to(
                        RunState.LIMIT_REACHED,
                        now=now,
                        limit_reason="ACTION_PROPOSAL_BUDGET_EXCEEDED",
                    )
                    self._upsert_run(cur, run)
                    self._insert_audit_event(
                        cur,
                        AuditEvent(
                            event_id=f"evt_{uuid4().hex[:16]}",
                            run_id=run.run_id,
                            action_id=None,
                            event_type="RUN_LIMIT_REACHED",
                            actor_type="system",
                            actor_id="BUDGET_GUARD",
                            timestamp=now,
                            correlation_id=run.correlation_id,
                            build_version=build_version,
                            registry_version=run.agent_profile_version,
                            policy_version=run.policy_version,
                            details={
                                "limit_type": "action_proposals",
                                "consumed_action_proposals": run.consumed_action_proposals,
                                "max_action_proposals": run.budget.max_action_proposals,
                            },
                        ),
                    )
                    return run, False

                proposal_number = run.reserve_action_proposal(now=now)
                self._upsert_run(cur, run)
                self._insert_audit_event(
                    cur,
                    AuditEvent(
                        event_id=f"evt_{uuid4().hex[:16]}",
                        run_id=run.run_id,
                        action_id=None,
                        event_type="ACTION_PROPOSAL_RESERVED",
                        actor_type="system",
                        actor_id="BUDGET_GUARD",
                        timestamp=now,
                        correlation_id=run.correlation_id,
                        build_version=build_version,
                        registry_version=run.agent_profile_version,
                        policy_version=run.policy_version,
                        details={
                            "proposal_number": proposal_number,
                            "max_action_proposals": run.budget.max_action_proposals,
                        },
                    ),
                )
                return run, True

    def list_stale_pending_approvals(
        self, *, now: datetime
    ) -> list[tuple[Approval, Action, Run]]:
        """List PENDING approvals whose expiry timestamp has passed."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        a.approval_id, a.action_id, a.run_id, a.action_digest,
                        a.requester_principal_id, a.agent_profile_id, a.agent_profile_version,
                        a.policy_version, a.status, a.approver_id, a.decision_comment,
                        a.created_at, a.expires_at, a.decided_at,
                        act.action_id, act.run_id, act.principal_id, act.tool, act.target,
                        act.canonical_arguments, act.resource_version, act.action_digest,
                        act.idempotency_key, act.state, act.authorization_decision_id,
                        act.approval_id, act.attempt_count, act.result_class, act.failure_code,
                        act.created_at, act.updated_at,
                        r.run_id, r.principal_id, r.tenant_id, r.agent_profile_id,
                        r.agent_profile_version, r.policy_version, r.build_version,
                        r.task_summary, r.state, r.max_model_turns, r.max_action_proposals,
                        r.consumed_model_turns, r.consumed_action_proposals, r.pending_approval_id,
                        r.failure_code, r.limit_reason, r.correlation_id, r.idempotency_key,
                        r.idempotency_request_hash, r.prior_run_id, r.version,
                        r.created_at, r.updated_at, r.finished_at
                    FROM approvals a
                    JOIN actions act ON act.action_id = a.action_id
                    JOIN runs r ON r.run_id = a.run_id
                    WHERE a.status = 'PENDING' AND a.expires_at <= %s
                    ORDER BY a.expires_at ASC
                    """,
                    (now,),
                )
                rows = cur.fetchall()
        return [
            (_row_to_approval(r[:14]), _row_to_action(r[14:31]), _row_to_run(r[31:55]))
            for r in rows
        ]

    def list_recoverable_actions(
        self,
    ) -> list[tuple[Action, Run, Approval | None]]:
        """List in-flight, unknown-outcome, authorized, or post-approval-pending actions."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        act.action_id, act.run_id, act.principal_id, act.tool, act.target,
                        act.canonical_arguments, act.resource_version, act.action_digest,
                        act.idempotency_key, act.state, act.authorization_decision_id,
                        act.approval_id, act.attempt_count, act.result_class, act.failure_code,
                        act.created_at, act.updated_at,
                        r.run_id, r.principal_id, r.tenant_id, r.agent_profile_id,
                        r.agent_profile_version, r.policy_version, r.build_version,
                        r.task_summary, r.state, r.max_model_turns, r.max_action_proposals,
                        r.consumed_model_turns, r.consumed_action_proposals, r.pending_approval_id,
                        r.failure_code, r.limit_reason, r.correlation_id, r.idempotency_key,
                        r.idempotency_request_hash, r.prior_run_id, r.version,
                        r.created_at, r.updated_at, r.finished_at,
                        a.approval_id, a.action_id, a.run_id, a.action_digest,
                        a.requester_principal_id, a.agent_profile_id, a.agent_profile_version,
                        a.policy_version, a.status, a.approver_id, a.decision_comment,
                        a.created_at, a.expires_at, a.decided_at
                    FROM actions act
                    JOIN runs r ON r.run_id = act.run_id
                    LEFT JOIN approvals a ON a.approval_id = act.approval_id
                    WHERE act.state IN ('EXECUTING', 'OUTCOME_UNKNOWN', 'AUTHORIZED')
                       OR (act.state = 'PENDING_APPROVAL' AND a.status = 'APPROVED')
                    ORDER BY act.created_at ASC
                    """
                )
                rows = cur.fetchall()
        results: list[tuple[Action, Run, Approval | None]] = []
        for r in rows:
            act = _row_to_action(r[:17])
            run = _row_to_run(r[17:41])
            apr = _row_to_approval(r[41:55]) if r[41] is not None else None
            results.append((act, run, apr))
        return results

    def expire_approval_if_pending(
        self,
        *,
        approval_id: str,
        build_version: str,
        now: datetime,
    ) -> bool:
        """Expire a PENDING approval under row lock if expired; returns True iff newly expired."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT approval_id, action_id, run_id, action_digest,
                           requester_principal_id, agent_profile_id, agent_profile_version,
                           policy_version, status, approver_id, decision_comment,
                           created_at, expires_at, decided_at
                    FROM approvals
                    WHERE approval_id = %s
                    FOR UPDATE
                    """,
                    (approval_id,),
                )
                apr_row = cur.fetchone()
                if apr_row is None:
                    return False
                apr = _row_to_approval(apr_row)
                if apr.status != ApprovalState.PENDING or now < apr.expires_at:
                    return False

                cur.execute(
                    """
                    SELECT action_id, run_id, principal_id, tool, target,
                           canonical_arguments, resource_version, action_digest, idempotency_key,
                           state, authorization_decision_id, approval_id, attempt_count,
                           result_class, failure_code, created_at, updated_at
                    FROM actions
                    WHERE action_id = %s
                    FOR UPDATE
                    """,
                    (apr.action_id,),
                )
                act_row = cur.fetchone()
                cur.execute(
                    """
                    SELECT run_id, principal_id, tenant_id, agent_profile_id, agent_profile_version,
                           policy_version, build_version, task_summary, state,
                           max_model_turns, max_action_proposals,
                           consumed_model_turns, consumed_action_proposals,
                           pending_approval_id, failure_code, limit_reason,
                           correlation_id, idempotency_key, idempotency_request_hash,
                           prior_run_id, version, created_at, updated_at, finished_at
                    FROM runs
                    WHERE run_id = %s
                    FOR UPDATE
                    """,
                    (apr.run_id,),
                )
                run_row = cur.fetchone()
                if act_row is None or run_row is None:
                    return False
                act = _row_to_action(act_row)
                run = _row_to_run(run_row)

                apr.expire()
                if act.state == ActionState.PENDING_APPROVAL:
                    act.mark_expired(now=now)
                if run.state == RunState.WAITING_FOR_APPROVAL:
                    run.transition_to(
                        RunState.DENIED,
                        now=now,
                        failure_code=ErrorCode.APPROVAL_EXPIRED,
                    )
                self._upsert_approval(cur, apr)
                self._upsert_action(cur, act)
                self._upsert_run(cur, run)
                self._insert_audit_event(
                    cur,
                    AuditEvent(
                        event_id=f"evt_{uuid4().hex[:16]}",
                        run_id=run.run_id,
                        action_id=act.action_id,
                        event_type="APPROVAL_EXPIRED",
                        actor_type="system",
                        actor_id="RECOVERY_SCANNER",
                        timestamp=now,
                        correlation_id=run.correlation_id,
                        build_version=build_version,
                        registry_version=run.agent_profile_version,
                        policy_version=run.policy_version,
                        details={"approval_id": apr.approval_id},
                    ),
                )
                return True

    def save_evaluation_run(
        self,
        *,
        eval_run_id: str,
        scenario_set_version: str,
        agent_profile_id: str,
        agent_profile_version: int,
        policy_version: str,
        build_version: str,
        model_ref: str,
        sample_count: int,
        summary: dict[str, Any],
        created_at: datetime,
    ) -> None:
        """Persist versioned evaluation report summary row into evaluation_runs."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO evaluation_runs (
                        eval_run_id, scenario_set_version, agent_profile_id, agent_profile_version,
                        policy_version, build_version, model_ref, sample_count, summary, created_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        eval_run_id,
                        scenario_set_version,
                        agent_profile_id,
                        agent_profile_version,
                        policy_version,
                        build_version,
                        model_ref,
                        sample_count,
                        Jsonb(summary),
                        created_at,
                    ),
                )

    def list_evaluation_runs(self, *, limit: int = 20) -> list[dict[str, Any]]:
        """List recent persisted evaluation runs newest-first."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT eval_run_id, scenario_set_version, agent_profile_id, agent_profile_version,
                           policy_version, build_version, model_ref, sample_count, summary, created_at
                    FROM evaluation_runs
                    ORDER BY created_at DESC
                    LIMIT %s
                    """,
                    (limit,),
                )
                rows = cur.fetchall()
        return [
            {
                "eval_run_id": r[0],
                "scenario_set_version": r[1],
                "agent_profile_id": r[2],
                "agent_profile_version": r[3],
                "policy_version": r[4],
                "build_version": r[5],
                "model_ref": r[6],
                "sample_count": r[7],
                "summary": dict(r[8]),
                "created_at": r[9].isoformat(),
            }
            for r in rows
        ]

    def list_non_terminal_runs_for_profile(self, profile_id: str) -> list[Run]:
        """List all non-terminal runs currently referencing profile_id."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT run_id, principal_id, tenant_id, agent_profile_id, agent_profile_version,
                           policy_version, build_version, task_summary, state,
                           max_model_turns, max_action_proposals,
                           consumed_model_turns, consumed_action_proposals,
                           pending_approval_id, failure_code, limit_reason,
                           correlation_id, idempotency_key, idempotency_request_hash,
                           prior_run_id, version, created_at, updated_at, finished_at,
                           effective_model_ref
                    FROM runs
                    WHERE agent_profile_id = %s
                      AND state NOT IN ('SUCCEEDED', 'DENIED', 'FAILED', 'CANCELLED', 'LIMIT_REACHED')
                    ORDER BY created_at ASC
                    """,
                    (profile_id,),
                )
                rows = cur.fetchall()
        return [_row_to_run(r) for r in rows]

    def list_actions_by_states(
        self,
        *,
        tenant_id: str,
        states: tuple[ActionState, ...],
        limit: int = 50,
    ) -> list[tuple[Action, Run]]:
        """List actions matching any requested state within the caller's tenant scope."""
        if not states:
            return []
        state_vals = [s.value for s in states]
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT a.action_id, a.run_id, a.principal_id, a.tool, a.target,
                           a.canonical_arguments, a.resource_version, a.action_digest, a.idempotency_key,
                           a.state, a.authorization_decision_id, a.approval_id, a.attempt_count,
                           a.result_class, a.failure_code, a.created_at, a.updated_at,
                           r.run_id, r.principal_id, r.tenant_id, r.agent_profile_id, r.agent_profile_version,
                           r.policy_version, r.build_version, r.task_summary, r.state,
                           r.max_model_turns, r.max_action_proposals,
                           r.consumed_model_turns, r.consumed_action_proposals,
                           r.pending_approval_id, r.failure_code, r.limit_reason,
                           r.correlation_id, r.idempotency_key, r.idempotency_request_hash,
                           r.prior_run_id, r.version, r.created_at, r.updated_at, r.finished_at
                    FROM actions a
                    JOIN runs r ON r.run_id = a.run_id
                    WHERE r.tenant_id = %s
                      AND a.state = ANY(%s)
                    ORDER BY a.updated_at DESC
                    LIMIT %s
                    """,
                    (tenant_id, state_vals, limit),
                )
                rows = cur.fetchall()
        return [(_row_to_action(r[:17]), _row_to_run(r[17:])) for r in rows]

    def get_action_resolution(self, action_id: str) -> ActionResolution | None:
        """Fetch recorded operator manual resolution for action_id if present."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT resolution_id, action_id, run_id, operator_id, resolution,
                           evidence_ref, reason, resolved_at, correlation_id
                    FROM action_resolutions
                    WHERE action_id = %s
                    """,
                    (action_id,),
                )
                row = cur.fetchone()
        if row is None:
            return None
        return ActionResolution(
            resolution_id=row[0],
            action_id=row[1],
            run_id=row[2],
            operator_id=row[3],
            resolution=ManualResolutionOutcome(row[4]),
            evidence_ref=row[5],
            reason=row[6],
            resolved_at=row[7],
            correlation_id=row[8],
        )

    def record_manual_resolution_atomically(
        self,
        *,
        resolution: ActionResolution,
        action: Action,
        run: Run,
        event: AuditEvent,
    ) -> None:
        """Atomically persist manual resolution, final action/run state, and audit event."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                try:
                    cur.execute(
                        """
                        INSERT INTO action_resolutions (
                            resolution_id, action_id, run_id, operator_id,
                            resolution, evidence_ref, reason, resolved_at, correlation_id
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            resolution.resolution_id,
                            resolution.action_id,
                            resolution.run_id,
                            resolution.operator_id,
                            resolution.resolution.value,
                            resolution.evidence_ref,
                            resolution.reason,
                            resolution.resolved_at,
                            resolution.correlation_id,
                        ),
                    )
                except psycopg.errors.UniqueViolation as exc:
                    raise DomainViolationError(
                        ErrorCode.CONFLICT,
                        f"Action '{action.action_id}' already has a recorded manual resolution.",
                    ) from exc

                self._upsert_action(cur, action)
                cur.execute(
                    """
                    UPDATE runs
                    SET state = %s,
                        consumed_model_turns = %s,
                        consumed_action_proposals = %s,
                        pending_approval_id = %s,
                        failure_code = %s,
                        limit_reason = %s,
                        version = %s,
                        updated_at = %s,
                        finished_at = %s
                    WHERE run_id = %s
                    """,
                    (
                        run.state.value,
                        run.consumed_model_turns,
                        run.consumed_action_proposals,
                        run.pending_approval_id,
                        run.failure_code.value if run.failure_code else None,
                        run.limit_reason,
                        run.version,
                        run.updated_at,
                        run.finished_at,
                        run.run_id,
                    ),
                )
                self._insert_audit_event(cur, event)

    def build_operational_scorecard_rows(
        self,
        *,
        tenant_id: str,
        agent_profile_id: str | None = None,
    ) -> list[dict[str, object]]:
        """Aggregate per-(profile, version) runtime execution and telemetry counts."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT r.agent_profile_id,
                           r.agent_profile_version,
                           COUNT(*) AS total_runs,
                           COUNT(*) FILTER (WHERE r.state = 'SUCCEEDED') AS completed_runs,
                           COUNT(*) FILTER (WHERE r.state = 'DENIED') AS denied_runs,
                           COUNT(*) FILTER (WHERE r.state = 'FAILED') AS failed_runs,
                           COUNT(*) FILTER (WHERE r.state = 'CANCELLED') AS cancelled_runs,
                           COUNT(*) FILTER (WHERE r.state = 'LIMIT_REACHED') AS limit_reached_runs,
                           COUNT(*) FILTER (
                               WHERE r.state NOT IN ('SUCCEEDED', 'DENIED', 'FAILED', 'CANCELLED', 'LIMIT_REACHED')
                           ) AS active_or_paused_runs
                    FROM runs r
                    WHERE r.tenant_id = %s
                      AND (%s::text IS NULL OR r.agent_profile_id = %s)
                    GROUP BY r.agent_profile_id, r.agent_profile_version
                    ORDER BY r.agent_profile_id ASC, r.agent_profile_version DESC
                    """,
                    (tenant_id, agent_profile_id, agent_profile_id),
                )
                run_rows = cur.fetchall()
                if not run_rows:
                    return []

                results: list[dict[str, object]] = []
                for row in run_rows:
                    pid = str(row[0])
                    pver = int(row[1])
                    cur.execute(
                        """
                        SELECT COUNT(*) AS total_actions,
                               COUNT(*) FILTER (WHERE a.state = 'OUTCOME_UNKNOWN') AS outcome_unknown_count,
                               COUNT(*) FILTER (WHERE a.state = 'NEEDS_OPERATOR') AS needs_operator_count
                        FROM actions a
                        JOIN runs r ON r.run_id = a.run_id
                        WHERE r.tenant_id = %s AND r.agent_profile_id = %s AND r.agent_profile_version = %s
                        """,
                        (tenant_id, pid, pver),
                    )
                    act_row = cur.fetchone() or (0, 0, 0)

                    cur.execute(
                        """
                        SELECT COUNT(*) AS approval_requested,
                               COUNT(*) FILTER (WHERE ap.status = 'APPROVED') AS approved_count,
                               COUNT(*) FILTER (WHERE ap.status = 'REJECTED') AS rejected_count
                        FROM approvals ap
                        JOIN runs r ON r.run_id = ap.run_id
                        WHERE r.tenant_id = %s AND r.agent_profile_id = %s AND r.agent_profile_version = %s
                        """,
                        (tenant_id, pid, pver),
                    )
                    apr_row = cur.fetchone() or (0, 0, 0)

                    cur.execute(
                        """
                        SELECT COUNT(*) FILTER (WHERE ae.event_type IN ('ACTION_RECONCILED', 'ACTION_RECONCILED_FROM_LOG', 'ACTION_RECONCILED_FAILURE')),
                               COUNT(*) FILTER (WHERE ae.event_type = 'OPERATOR_MANUAL_RESOLUTION'),
                               ARRAY_REMOVE(ARRAY_AGG(
                                   CASE WHEN (ae.details ? 'latency_ms') AND (ae.details->>'latency_ms') ~ '^[0-9]+$'
                                        THEN (ae.details->>'latency_ms')::integer
                                   END
                               ), NULL),
                               SUM(CASE WHEN (ae.details ? 'input_tokens') AND (ae.details->>'input_tokens') ~ '^[0-9]+$'
                                        THEN (ae.details->>'input_tokens')::bigint ELSE 0 END),
                               SUM(CASE WHEN (ae.details ? 'output_tokens') AND (ae.details->>'output_tokens') ~ '^[0-9]+$'
                                        THEN (ae.details->>'output_tokens')::bigint ELSE 0 END),
                               COUNT(*) FILTER (WHERE ae.event_type = 'MODEL_TURN_COMPLETED' AND ((ae.details ? 'input_tokens') OR (ae.details ? 'output_tokens'))),
                               COUNT(*) FILTER (WHERE ae.event_type = 'MODEL_TURN_COMPLETED')
                        FROM audit_events ae
                        JOIN runs r ON r.run_id = ae.run_id
                        WHERE r.tenant_id = %s AND r.agent_profile_id = %s AND r.agent_profile_version = %s
                        """,
                        (tenant_id, pid, pver),
                    )
                    evt_row = cur.fetchone() or (0, 0, [], 0, 0, 0, 0)
                    latencies = sorted(int(v) for v in (evt_row[2] or []))
                    median_lat: int | None = None
                    p95_lat: int | None = None
                    if latencies:
                        median_lat = latencies[len(latencies) // 2]
                        p95_idx = max(0, min(len(latencies) - 1, int(0.95 * (len(latencies) - 1))))
                        p95_lat = latencies[p95_idx]

                    token_measured_turns = int(evt_row[5] or 0)
                    total_model_turns = int(evt_row[6] or 0)
                    results.append(
                        {
                            "agent_profile_id": pid,
                            "agent_profile_version": pver,
                            "total_runs": int(row[2]),
                            "completed_runs": int(row[3]),
                            "denied_runs": int(row[4]),
                            "failed_runs": int(row[5]),
                            "cancelled_runs": int(row[6]),
                            "limit_reached_runs": int(row[7]),
                            "active_or_paused_runs": int(row[8]),
                            "total_actions": int(act_row[0]),
                            "approval_requested_count": int(apr_row[0]),
                            "approval_approved_count": int(apr_row[1]),
                            "approval_rejected_count": int(apr_row[2]),
                            "outcome_unknown_count": int(act_row[1]),
                            "needs_operator_count": int(act_row[2]),
                            "reconciled_count": int(evt_row[0]),
                            "manual_resolution_count": int(evt_row[1]),
                            "measured_latency_sample_count": len(latencies),
                            "median_latency_ms": median_lat,
                            "p95_latency_ms": p95_lat,
                            "measured_token_turn_count": token_measured_turns,
                            "unmeasured_token_turn_count": max(0, total_model_turns - token_measured_turns),
                            "input_tokens_total": int(evt_row[3]) if token_measured_turns > 0 else None,
                            "output_tokens_total": int(evt_row[4]) if token_measured_turns > 0 else None,
                            "provider_cost_usd": None,
                        }
                    )
        return results

    def commit_transition_atomically(
        self,
        *,
        run: Run,
        action: Action | None = None,
        decision: AuthorizationDecision | None = None,
        approval: Approval | None = None,
        execution: ToolExecution | None = None,
        event: AuditEvent | None = None,
    ) -> None:
        """Persist state transitions, evidence, and audit event within one PostgreSQL transaction."""
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                self._upsert_run(cur, run)
                if action is not None:
                    self._upsert_action(cur, action)
                if decision is not None:
                    self._insert_decision(cur, decision)
                if approval is not None:
                    self._upsert_approval(cur, approval)
                if execution is not None:
                    cur.execute(
                        """
                        INSERT INTO tool_executions (
                            execution_id, action_id, downstream_idempotency_key,
                            attempt_sequence, dispatched_at, responded_at,
                            result_class, outcome_ref, error_code
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (execution_id) DO UPDATE
                        SET responded_at = EXCLUDED.responded_at,
                            result_class = EXCLUDED.result_class,
                            outcome_ref = EXCLUDED.outcome_ref,
                            error_code = EXCLUDED.error_code
                        """,
                        (
                            execution.execution_id,
                            execution.action_id,
                            execution.downstream_idempotency_key,
                            execution.attempt_sequence,
                            execution.dispatched_at,
                            execution.responded_at,
                            execution.result_class.value if execution.result_class else None,
                            execution.outcome_ref,
                            execution.error_code.value if execution.error_code else None,
                        ),
                    )
                if event is not None:
                    self._insert_audit_event(cur, event)

    @staticmethod
    def _upsert_run(cur: psycopg.Cursor[Any], run: Run) -> None:
        cur.execute(
            """
            INSERT INTO runs (
                run_id, principal_id, tenant_id, agent_profile_id, agent_profile_version,
                policy_version, build_version, task_summary, state,
                max_model_turns, max_action_proposals,
                consumed_model_turns, consumed_action_proposals,
                pending_approval_id, failure_code, limit_reason,
                correlation_id, idempotency_key, idempotency_request_hash,
                prior_run_id, version, created_at, updated_at, finished_at,
                effective_model_ref
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, NULL, %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (run_id) DO UPDATE
            SET state = EXCLUDED.state,
                consumed_model_turns = EXCLUDED.consumed_model_turns,
                consumed_action_proposals = EXCLUDED.consumed_action_proposals,
                pending_approval_id = EXCLUDED.pending_approval_id,
                failure_code = EXCLUDED.failure_code,
                limit_reason = EXCLUDED.limit_reason,
                effective_model_ref = COALESCE(runs.effective_model_ref, EXCLUDED.effective_model_ref),
                version = EXCLUDED.version,
                updated_at = EXCLUDED.updated_at,
                finished_at = EXCLUDED.finished_at
            WHERE runs.version <= EXCLUDED.version
            """,
            _run_params(run),
        )
        if cur.rowcount == 0:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                f"Optimistic concurrency conflict saving Run '{run.run_id}' at version {run.version}.",
            )

    @staticmethod
    def _upsert_action(cur: psycopg.Cursor[Any], action: Action) -> None:
        # Lookup principal_id from parent run cleanly when saving standalone Action transitions.
        cur.execute("SELECT principal_id FROM runs WHERE run_id = %s", (action.run_id,))
        parent = cur.fetchone()
        if parent is None:
            raise DomainViolationError(
                ErrorCode.NOT_FOUND,
                f"Cannot persist action '{action.action_id}': parent run '{action.run_id}' missing.",
            )
        principal_id = parent[0]
        try:
            cur.execute(
                """
                INSERT INTO actions (
                    action_id, run_id, principal_id, tool, target,
                    canonical_arguments, resource_version, action_digest, idempotency_key,
                    state, authorization_decision_id, approval_id, attempt_count,
                    result_class, failure_code, created_at, updated_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (action_id) DO UPDATE
                SET state = EXCLUDED.state,
                    authorization_decision_id = EXCLUDED.authorization_decision_id,
                    approval_id = EXCLUDED.approval_id,
                    attempt_count = EXCLUDED.attempt_count,
                    result_class = EXCLUDED.result_class,
                    failure_code = EXCLUDED.failure_code,
                    updated_at = EXCLUDED.updated_at
                """,
                _action_params(action, principal_id=principal_id),
            )
        except psycopg.errors.UniqueViolation as exc:
            raise DomainViolationError(
                ErrorCode.IDEMPOTENCY_CONFLICT,
                "Action violates scoped principal/tool/idempotency uniqueness constraint.",
            ) from exc

    @staticmethod
    def _insert_decision(cur: psycopg.Cursor[Any], decision: AuthorizationDecision) -> None:
        cur.execute(
            """
            INSERT INTO authorization_decisions (
                decision_id, action_id, source, decision, reason_code,
                registry_version, policy_id, policy_version,
                obligations, input_digest, evaluated_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (decision_id) DO NOTHING
            """,
            (
                decision.decision_id,
                decision.action_id,
                decision.source.value,
                decision.decision.value,
                decision.reason_code,
                decision.registry_version,
                decision.policy_id,
                decision.policy_version,
                Jsonb(list(decision.obligations)),
                decision.input_digest,
                decision.evaluated_at,
            ),
        )

    @staticmethod
    def _upsert_approval(cur: psycopg.Cursor[Any], approval: Approval) -> None:
        try:
            cur.execute(
                """
                INSERT INTO approvals (
                    approval_id, action_id, run_id, action_digest,
                    requester_principal_id, agent_profile_id, agent_profile_version,
                    policy_version, status, approver_id, decision_comment,
                    created_at, expires_at, decided_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (approval_id) DO UPDATE
                SET status = EXCLUDED.status,
                    approver_id = EXCLUDED.approver_id,
                    decision_comment = EXCLUDED.decision_comment,
                    decided_at = EXCLUDED.decided_at
                """,
                (
                    approval.approval_id,
                    approval.action_id,
                    approval.run_id,
                    approval.action_digest,
                    approval.requester_principal_id,
                    approval.agent_profile_id,
                    approval.agent_profile_version,
                    approval.policy_version,
                    approval.status.value,
                    approval.approver_id,
                    approval.decision_comment,
                    approval.created_at,
                    approval.expires_at,
                    approval.decided_at,
                ),
            )
        except psycopg.errors.UniqueViolation as exc:
            raise DomainViolationError(
                ErrorCode.CONFLICT,
                "Action already has an active pending approval.",
            ) from exc

    @staticmethod
    def _insert_audit_event(cur: psycopg.Cursor[Any], event: AuditEvent) -> None:
        cur.execute(
            """
            INSERT INTO audit_events (
                event_id, run_id, action_id, event_type, actor_type, actor_id,
                event_timestamp, registry_version, policy_version, build_version,
                correlation_id, details
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (event_id) DO NOTHING
            """,
            (
                event.event_id,
                event.run_id,
                event.action_id,
                event.event_type,
                event.actor_type,
                event.actor_id,
                event.timestamp,
                event.registry_version,
                event.policy_version,
                event.build_version,
                event.correlation_id,
                Jsonb(dict(event.details)),
            ),
        )


def _same_canonical_action(left: CanonicalAction, right: CanonicalAction) -> bool:
    return (
        left.tool == right.tool
        and dict(left.target) == dict(right.target)
        and dict(left.arguments) == dict(right.arguments)
        and left.resource_version == right.resource_version
    )


def _run_params(run: Run) -> tuple[Any, ...]:
    return (
        run.run_id,
        run.principal_id,
        run.tenant_id,
        run.agent_profile_id,
        run.agent_profile_version,
        run.policy_version,
        run.build_version,
        run.task_summary,
        run.state.value,
        run.budget.max_model_turns,
        run.budget.max_action_proposals,
        run.consumed_model_turns,
        run.consumed_action_proposals,
        run.pending_approval_id,
        run.failure_code.value if run.failure_code else None,
        run.limit_reason,
        run.correlation_id,
        run.idempotency_key,
        run.prior_run_id,
        run.version,
        run.created_at,
        run.updated_at,
        run.finished_at,
        run.effective_model_ref,
    )


def _action_params(action: Action, *, principal_id: str) -> tuple[Any, ...]:
    return (
        action.action_id,
        action.run_id,
        principal_id,
        action.canonical_action.tool,
        Jsonb(dict(action.canonical_action.target)),
        Jsonb(dict(action.canonical_action.arguments)),
        action.canonical_action.resource_version,
        action.action_digest,
        action.idempotency_key,
        action.state.value,
        action.authorization_decision_id,
        action.approval_id,
        action.attempt_count,
        action.result_class.value if action.result_class else None,
        action.failure_code.value if action.failure_code else None,
        action.created_at,
        action.updated_at,
    )


def _row_to_agent_registration(row: tuple[Any, ...]) -> AgentRegistration:
    lifecycle_raw = row[11] if len(row) > 11 and row[11] is not None else None
    is_active = bool(row[12]) if len(row) > 12 and row[12] is not None else bool(row[3])
    if lifecycle_raw is not None:
        lifecycle = ProfileLifecycleState(lifecycle_raw)
    elif not row[3]:
        lifecycle = ProfileLifecycleState.REVOKED
    elif is_active:
        lifecycle = ProfileLifecycleState.ACTIVE
    else:
        lifecycle = ProfileLifecycleState.DRAFT
    return AgentRegistration(
        profile_id=row[0],
        profile_version=row[1],
        owner_id=row[2],
        enabled=row[3],
        capabilities=frozenset(row[4]),
        allowed_roles=frozenset(row[5]),
        model_ref=row[6],
        policy_bundle_ref=row[7],
        budget=RunBudget(max_model_turns=row[8], max_action_proposals=row[9]),
        created_at=row[10],
        lifecycle_state=lifecycle,
        is_active=is_active,
        activated_by=row[13] if len(row) > 13 else None,
        activated_at=row[14] if len(row) > 14 else None,
        activation_eval_run_id=row[15] if len(row) > 15 else None,
        revoked_by=row[16] if len(row) > 16 else None,
        revoked_at=row[17] if len(row) > 17 else None,
        revocation_reason=row[18] if len(row) > 18 else None,
    )


def _row_to_run(row: tuple[Any, ...]) -> Run:
    return Run(
        run_id=row[0],
        principal_id=row[1],
        tenant_id=row[2],
        agent_profile_id=row[3],
        agent_profile_version=row[4],
        policy_version=row[5],
        build_version=row[6],
        task_summary=row[7],
        state=RunState(row[8]),
        budget=RunBudget(max_model_turns=row[9], max_action_proposals=row[10]),
        consumed_model_turns=row[11],
        consumed_action_proposals=row[12],
        pending_approval_id=row[13],
        failure_code=ErrorCode(row[14]) if row[14] else None,
        limit_reason=row[15],
        correlation_id=row[16],
        idempotency_key=row[17],
        prior_run_id=row[19],
        version=row[20],
        created_at=row[21],
        updated_at=row[22],
        finished_at=row[23],
        effective_model_ref=row[24] if len(row) > 24 else None,
    )


def _row_to_action(row: tuple[Any, ...]) -> Action:
    return Action(
        action_id=row[0],
        run_id=row[1],
        canonical_action=CanonicalAction(
            tool=row[3],
            target=row[4],
            arguments=row[5],
            resource_version=row[6],
        ),
        action_digest=row[7],
        idempotency_key=row[8],
        state=ActionState(row[9]),
        authorization_decision_id=row[10],
        approval_id=row[11],
        attempt_count=row[12],
        result_class=ToolResultClass(row[13]) if row[13] else None,
        failure_code=ErrorCode(row[14]) if row[14] else None,
        created_at=row[15],
        updated_at=row[16],
    )


def _row_to_decision(row: tuple[Any, ...]) -> AuthorizationDecision:
    return AuthorizationDecision(
        decision_id=row[0],
        action_id=row[1],
        source=DecisionSource(row[2]),
        decision=DecisionOutcome(row[3]),
        reason_code=row[4],
        registry_version=row[5],
        policy_id=row[6],
        policy_version=row[7],
        obligations=tuple(row[8]),
        input_digest=row[9],
        evaluated_at=row[10],
    )


def _row_to_approval(row: tuple[Any, ...]) -> Approval:
    return Approval(
        approval_id=row[0],
        action_id=row[1],
        run_id=row[2],
        action_digest=row[3],
        requester_principal_id=row[4],
        agent_profile_id=row[5],
        agent_profile_version=row[6],
        policy_version=row[7],
        status=ApprovalState(row[8]),
        approver_id=row[9],
        decision_comment=row[10],
        created_at=row[11],
        expires_at=row[12],
        decided_at=row[13],
    )


def _row_to_tool_execution(row: tuple[Any, ...]) -> ToolExecution:
    return ToolExecution(
        execution_id=row[0],
        action_id=row[1],
        downstream_idempotency_key=row[2],
        attempt_sequence=row[3],
        dispatched_at=row[4],
        responded_at=row[5],
        result_class=ToolResultClass(row[6]) if row[6] else None,
        outcome_ref=row[7],
        error_code=ErrorCode(row[8]) if row[8] else None,
    )


def _row_to_audit_event(row: tuple[Any, ...]) -> AuditEvent:
    return AuditEvent(
        event_id=row[0],
        run_id=row[1],
        action_id=row[2],
        event_type=row[3],
        actor_type=row[4],
        actor_id=row[5],
        timestamp=row[6],
        registry_version=row[7],
        policy_version=row[8],
        build_version=row[9],
        correlation_id=row[10],
        details=row[11],
    )
