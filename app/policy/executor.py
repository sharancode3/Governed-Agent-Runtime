"""Authorized Action Executor enforcing PEP-issued tokens and adapter allowlists."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from app.domain.entities import (
    Action,
    AuditEvent,
    ExecutionAuthorization,
    PrincipalContext,
    ToolExecution,
)
from app.domain.ports import PersistencePort, TelemetryPort, ToolAdapterPort
from app.domain.states import ActionState, DomainViolationError, ErrorCode, ToolResultClass


class AuthorizationSealAuthority:
    """Private cryptographic capability issuer/verifier shared solely between PEP and Executor."""

    def __init__(self, secret_key: bytes | None = None) -> None:
        self._key = secret_key or secrets.token_bytes(32)
        self._active_tokens: dict[str, str] = {}

    def issue(
        self,
        *,
        action: Action,
        decision_id: str,
        now: datetime,
        approval_id: str | None = None,
    ) -> ExecutionAuthorization:
        """Mint an unforgeable ExecutionAuthorization bound to exact action/digest/decision."""
        auth = ExecutionAuthorization(
            authorization_id=f"auth_{uuid4().hex[:16]}",
            action_id=action.action_id,
            run_id=action.run_id,
            action_digest=action.action_digest,
            decision_id=decision_id,
            authorized_at=now,
            approval_id=approval_id,
        )
        self._active_tokens[auth.authorization_id] = self._compute_mac(auth)
        return auth

    def verify_and_consume(self, auth: ExecutionAuthorization, action: Action) -> None:
        """Verify PEP seal authenticity, action binding, and consume one-time token."""
        expected_mac = self._active_tokens.get(auth.authorization_id)
        if expected_mac is None:
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "ExecutionAuthorization was not issued by an active PolicyEnforcementPoint.",
            )
        actual_mac = self._compute_mac(auth)
        if not hmac.compare_digest(expected_mac, actual_mac):
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "ExecutionAuthorization seal verification failed.",
            )
        if (
            auth.action_id != action.action_id
            or auth.run_id != action.run_id
            or auth.action_digest != action.action_digest
            or action.authorization_decision_id != auth.decision_id
        ):
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "ExecutionAuthorization binding mismatch against Action state.",
            )
        # Single-use token: consume before tool dispatch.
        del self._active_tokens[auth.authorization_id]

    def _compute_mac(self, auth: ExecutionAuthorization) -> str:
        msg = (
            f"{auth.authorization_id}|{auth.action_id}|{auth.run_id}|"
            f"{auth.action_digest}|{auth.decision_id}|{auth.approval_id or ''}"
        ).encode()
        return hmac.new(self._key, msg, hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class ExecutionResult:
    """Result returned by ActionExecutor after invoking an allowlisted ToolAdapterPort."""

    action: Action
    execution: ToolExecution


class ActionExecutor:
    """Sole component permitted to invoke allowlisted ToolAdapterPort instances."""

    def __init__(
        self,
        *,
        adapters: Mapping[str, ToolAdapterPort],
        authority: AuthorizationSealAuthority,
        build_version: str,
        persistence: PersistencePort | None = None,
        telemetry: TelemetryPort | None = None,
    ) -> None:
        self._adapters = dict(adapters)
        self._authority = authority
        self._build_version = build_version
        self._persistence = persistence
        self._telemetry = telemetry

    @property
    def adapters(self) -> Mapping[str, ToolAdapterPort]:
        """Return read-only view of registered tool adapters for recovery lookup."""
        return self._adapters

    def execute(
        self,
        *,
        action: Action,
        authorization: ExecutionAuthorization,
        principal: PrincipalContext,
        correlation_id: str,
        policy_version: str,
        downstream_idempotency_key: str | None = None,
        now: datetime | None = None,
    ) -> ExecutionResult:
        """Verify PEP authorization token, transition EXECUTING, and invoke allowlisted adapter."""
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)

        if action.state != ActionState.AUTHORIZED:
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                f"Executor requires Action in AUTHORIZED state, got {action.state.value}.",
            )

        self._authority.verify_and_consume(authorization, action)

        tool_name = action.canonical_action.tool
        adapter = self._adapters.get(tool_name)
        if adapter is None:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                f"No allowlisted tool adapter registered for operation '{tool_name}'.",
            )

        action.begin_execution(authorization, now=utc_now)
        stable_key = downstream_idempotency_key or f"{action.action_id}:{action.idempotency_key}"
        pending_execution = ToolExecution(
            execution_id=f"exec_{uuid4().hex[:16]}",
            action_id=action.action_id,
            downstream_idempotency_key=stable_key,
            attempt_sequence=action.attempt_count,
            dispatched_at=utc_now,
            responded_at=None,
            result_class=None,
            outcome_ref=None,
            error_code=None,
        )
        if self._persistence is not None:
            self._persistence.save_action(action)
            self._persistence.save_tool_execution(pending_execution)

        execution = adapter.execute(
            authorization=authorization,
            action=action.canonical_action,
            principal=principal,
            downstream_idempotency_key=stable_key,
            attempt_sequence=action.attempt_count,
        )

        result_ts = execution.responded_at or datetime.now(timezone.utc)
        if execution.result_class is None:
            # No definitive class returned -> preserve OUTCOME_UNKNOWN cleanly.
            result_class = ToolResultClass.AMBIGUOUS_TIMEOUT
        else:
            result_class = execution.result_class

        recorded_execution = ToolExecution(
            execution_id=pending_execution.execution_id,
            action_id=action.action_id,
            downstream_idempotency_key=stable_key,
            attempt_sequence=action.attempt_count,
            dispatched_at=pending_execution.dispatched_at,
            responded_at=execution.responded_at,
            result_class=result_class,
            outcome_ref=execution.outcome_ref,
            error_code=execution.error_code,
        )

        action.record_execution_result(
            result_class=result_class,
            now=result_ts,
            error_code=execution.error_code,
        )
        if self._persistence is not None:
            self._persistence.save_tool_execution(recorded_execution)
            self._persistence.save_action(action)

        event = AuditEvent(
            event_id=f"evt_{uuid4().hex[:16]}",
            run_id=action.run_id,
            action_id=action.action_id,
            event_type="ACTION_EXECUTION_RECORDED",
            actor_type="system",
            actor_id="EXECUTOR",
            timestamp=result_ts,
            correlation_id=correlation_id,
            build_version=self._build_version,
            policy_version=policy_version,
            details={
                "execution_id": execution.execution_id,
                "tool": tool_name,
                "action_state": action.state.value,
                "result_class": result_class.value,
                "downstream_idempotency_key": execution.downstream_idempotency_key,
            },
        )
        if self._persistence is not None:
            self._persistence.append_audit_event(event)
        if self._telemetry is not None:
            self._telemetry.record_event(event)

        return ExecutionResult(action=action, execution=execution)
