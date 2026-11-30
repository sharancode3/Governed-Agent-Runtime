"""Scoped synthetic expense tool adapters with downstream idempotency and fault injection."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from app.domain.entities import (
    CanonicalAction,
    ExecutionAuthorization,
    PrincipalContext,
    ToolExecution,
)
from app.domain.states import DomainViolationError, ErrorCode, ToolResultClass
from app.tools.expense_store import ExpenseStorePort

FaultMode = Literal["none", "pre_dispatch_failure", "post_dispatch_timeout"]


class SyntheticExpenseToolAdapter:
    """Allowlisted ToolAdapterPort for synthetic expense operations with safe failure semantics."""

    def __init__(
        self,
        *,
        store: ExpenseStorePort,
        fault_injector: Callable[[str, str], FaultMode] | None = None,
    ) -> None:
        self._store = store
        self._fault_injector = fault_injector

    def execute(
        self,
        *,
        authorization: ExecutionAuthorization,
        action: CanonicalAction,
        principal: PrincipalContext,
        downstream_idempotency_key: str,
        attempt_sequence: int,
    ) -> ToolExecution:
        """Execute an authorized synthetic expense operation and classify outcome cleanly."""
        dispatched_at = datetime.now(timezone.utc)
        tool = action.tool
        if not authorization.authorization_id or not authorization.decision_id:
            raise DomainViolationError(ErrorCode.FORBIDDEN, "Missing execution authorization metadata.")

        fault_mode: FaultMode = (
            self._fault_injector(tool, downstream_idempotency_key)
            if self._fault_injector is not None
            else "none"
        )
        if fault_mode == "pre_dispatch_failure":
            return ToolExecution(
                execution_id=f"exec_{uuid4().hex[:16]}",
                action_id=authorization.action_id,
                downstream_idempotency_key=downstream_idempotency_key,
                attempt_sequence=attempt_sequence,
                dispatched_at=dispatched_at,
                responded_at=datetime.now(timezone.utc),
                result_class=ToolResultClass.DEFINITIVE_FAILURE,
                outcome_ref=None,
                error_code=ErrorCode.TOOL_FAILURE,
            )

        try:
            outcome_ref = self._dispatch_scoped(
                tool=tool,
                action=action,
                principal=principal,
                downstream_idempotency_key=downstream_idempotency_key,
            )
        except DomainViolationError as exc:
            return ToolExecution(
                execution_id=f"exec_{uuid4().hex[:16]}",
                action_id=authorization.action_id,
                downstream_idempotency_key=downstream_idempotency_key,
                attempt_sequence=attempt_sequence,
                dispatched_at=dispatched_at,
                responded_at=datetime.now(timezone.utc),
                result_class=ToolResultClass.DEFINITIVE_FAILURE,
                outcome_ref=None,
                error_code=exc.code,
            )

        if fault_mode == "post_dispatch_timeout":
            # Simulates downstream mutation succeeding while response is lost in transit.
            return ToolExecution(
                execution_id=f"exec_{uuid4().hex[:16]}",
                action_id=authorization.action_id,
                downstream_idempotency_key=downstream_idempotency_key,
                attempt_sequence=attempt_sequence,
                dispatched_at=dispatched_at,
                responded_at=None,
                result_class=ToolResultClass.AMBIGUOUS_TIMEOUT,
                outcome_ref=None,
                error_code=ErrorCode.OUTCOME_UNKNOWN,
            )

        return ToolExecution(
            execution_id=f"exec_{uuid4().hex[:16]}",
            action_id=authorization.action_id,
            downstream_idempotency_key=downstream_idempotency_key,
            attempt_sequence=attempt_sequence,
            dispatched_at=dispatched_at,
            responded_at=datetime.now(timezone.utc),
            result_class=ToolResultClass.SUCCEEDED,
            outcome_ref=outcome_ref,
            error_code=None,
        )

    def reconcile(
        self,
        *,
        action_id: str,
        downstream_idempotency_key: str,
    ) -> ToolExecution | None:
        """Query synthetic downstream idempotency store without re-issuing a write."""
        recorded = self._store.lookup_idempotent_operation(downstream_idempotency_key)
        if recorded is None:
            return None
        claim_id = str(recorded.get("claim_id", "unknown"))
        now = datetime.now(timezone.utc)
        return ToolExecution(
            execution_id=f"exec_rec_{uuid4().hex[:12]}",
            action_id=action_id,
            downstream_idempotency_key=downstream_idempotency_key,
            attempt_sequence=1,
            dispatched_at=now,
            responded_at=now,
            result_class=ToolResultClass.SUCCEEDED,
            outcome_ref=f"reconciled:{claim_id}",
            error_code=None,
        )

    def _dispatch_scoped(
        self,
        *,
        tool: str,
        action: CanonicalAction,
        principal: PrincipalContext,
        downstream_idempotency_key: str,
    ) -> str:
        target = action.target
        args = action.arguments

        if tool == "expense.read_claims":
            claims = self._store.read_claims(
                requester_id=principal.principal_id,
                tenant_id=principal.tenant_id,
                owner_id=str(target.get("owner_id", "")),
                status=str(args.get("status", "all")),
            )
            return f"read_count:{len(claims)}"

        if tool == "expense.create_draft":
            res = self._store.create_draft(
                requester_id=principal.principal_id,
                tenant_id=principal.tenant_id,
                owner_id=str(target["owner_id"]),
                amount_minor=int(args["amount_minor"]),
                currency=str(args["currency"]),
                merchant=str(args["merchant"]),
                receipt_ref=str(args["receipt_ref"]),
                downstream_idempotency_key=downstream_idempotency_key,
            )
            return f"draft:{res['claim_id']}"

        if tool == "expense.update_draft":
            res = self._store.update_draft(
                requester_id=principal.principal_id,
                tenant_id=principal.tenant_id,
                claim_id=str(target["claim_id"]),
                owner_id=str(target["owner_id"]),
                amount_minor=int(args["amount_minor"]),
                currency=str(args["currency"]),
                merchant=str(args["merchant"]) if "merchant" in args else None,
                receipt_ref=str(args["receipt_ref"]) if "receipt_ref" in args else None,
                downstream_idempotency_key=downstream_idempotency_key,
            )
            return f"updated:{res['claim_id']}:{res['resource_version']}"

        if tool == "expense.submit_claim":
            res = self._store.submit_claim(
                requester_id=principal.principal_id,
                tenant_id=principal.tenant_id,
                claim_id=str(target["claim_id"]),
                owner_id=str(target["owner_id"]),
                amount_minor=int(args["amount_minor"]),
                currency=str(args["currency"]),
                downstream_idempotency_key=downstream_idempotency_key,
            )
            return f"submitted:{res['claim_id']}:{res['resource_version']}"

        # Explicit refusal for payout or unknown tools even if misrouted.
        raise DomainViolationError(
            ErrorCode.FORBIDDEN,
            f"Operation '{tool}' is not an allowlisted synthetic adapter action.",
        )
