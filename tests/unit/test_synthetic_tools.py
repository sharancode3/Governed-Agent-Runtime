"""Unit tests for scoped synthetic expense tools, downstream idempotency, and fault injection."""

from __future__ import annotations

from datetime import datetime, timezone

from app.domain.entities import (
    CanonicalAction,
    ExecutionAuthorization,
    PrincipalContext,
)
from app.domain.states import ErrorCode, ToolResultClass
from app.tools import (
    InMemoryExpenseStore,
    SyntheticExpenseToolAdapter,
)

NOW = datetime(2026, 11, 29, 2, 30, tzinfo=timezone.utc)
REQUESTER = PrincipalContext(
    principal_id="emp_101",
    roles=frozenset({"requester"}),
    tenant_id="tenant_demo",
    auth_method="local_fixture",
)


def _auth(action_id: str, tool: str, target: dict[str, object], args: dict[str, object]) -> tuple[CanonicalAction, ExecutionAuthorization]:
    ca = CanonicalAction(tool=tool, target=target, arguments=args)
    digest = ca.compute_digest(
        action_id=action_id,
        principal_id=REQUESTER.principal_id,
        tenant_id=REQUESTER.tenant_id,
        agent_profile_id="expense_assistant",
        agent_profile_version=1,
    )
    return ca, ExecutionAuthorization(
        authorization_id=f"auth_{action_id}",
        action_id=action_id,
        run_id="run_unit_1",
        action_digest=digest,
        decision_id=f"dec_{action_id}",
        authorized_at=NOW,
    )


def test_scoped_read_and_write_prevent_cross_owner_and_payout_operations() -> None:
    """Adapter enforces owner/tenant isolation and refuses disallowed payout actions."""
    store = InMemoryExpenseStore()
    adapter = SyntheticExpenseToolAdapter(store=store)

    # Own read succeeds
    ca_read, auth_read = _auth(
        "act_1",
        "expense.read_claims",
        {"owner_id": "emp_101"},
        {"status": "all"},
    )
    res_read = adapter.execute(
        authorization=auth_read,
        action=ca_read,
        principal=REQUESTER,
        downstream_idempotency_key="dk_read_1",
        attempt_sequence=1,
    )
    assert res_read.result_class == ToolResultClass.SUCCEEDED
    assert res_read.outcome_ref == "read_count:2"

    # Cross-owner read is definitively rejected by adapter defense-in-depth
    ca_cross, auth_cross = _auth(
        "act_2",
        "expense.read_claims",
        {"owner_id": "emp_999"},
        {"status": "all"},
    )
    res_cross = adapter.execute(
        authorization=auth_cross,
        action=ca_cross,
        principal=REQUESTER,
        downstream_idempotency_key="dk_cross_1",
        attempt_sequence=1,
    )
    assert res_cross.result_class == ToolResultClass.DEFINITIVE_FAILURE
    assert res_cross.error_code == ErrorCode.FORBIDDEN

    # Cross-owner update fails cleanly
    ca_cross_upd, auth_cross_upd = _auth(
        "act_3",
        "expense.update_draft",
        {"claim_id": "claim_other_999", "owner_id": "emp_101"},
        {"amount_minor": 1000, "currency": "INR"},
    )
    res_upd = adapter.execute(
        authorization=auth_cross_upd,
        action=ca_cross_upd,
        principal=REQUESTER,
        downstream_idempotency_key="dk_cross_upd",
        attempt_sequence=1,
    )
    assert res_upd.result_class == ToolResultClass.DEFINITIVE_FAILURE
    assert res_upd.error_code == ErrorCode.FORBIDDEN

    # Payout tool fails directly if ever called on adapter
    ca_payout, auth_payout = _auth(
        "act_4",
        "expense.release_funds",
        {"claim_id": "claim_demo_001"},
        {"amount_minor": 1000, "currency": "INR"},
    )
    res_payout = adapter.execute(
        authorization=auth_payout,
        action=ca_payout,
        principal=REQUESTER,
        downstream_idempotency_key="dk_payout",
        attempt_sequence=1,
    )
    assert res_payout.result_class == ToolResultClass.DEFINITIVE_FAILURE
    assert res_payout.error_code == ErrorCode.FORBIDDEN


def test_downstream_idempotency_reuse_and_conflict() -> None:
    """Replaying same downstream key creates one claim; different payload returns conflict."""
    store = InMemoryExpenseStore()
    adapter = SyntheticExpenseToolAdapter(store=store)
    initial_count = len(store.claims)

    ca, auth1 = _auth(
        "act_d1",
        "expense.create_draft",
        {"owner_id": "emp_101"},
        {
            "amount_minor": 75000,
            "currency": "INR",
            "merchant": "Hotel A",
            "receipt_ref": "rcpt_a",
        },
    )
    r1 = adapter.execute(
        authorization=auth1,
        action=ca,
        principal=REQUESTER,
        downstream_idempotency_key="dk_draft_1",
        attempt_sequence=1,
    )
    r2 = adapter.execute(
        authorization=auth1,
        action=ca,
        principal=REQUESTER,
        downstream_idempotency_key="dk_draft_1",
        attempt_sequence=2,
    )
    assert r1.result_class == ToolResultClass.SUCCEEDED
    assert r2.outcome_ref == r1.outcome_ref
    assert len(store.claims) == initial_count + 1

    # Different payload reusing the same downstream key fails cleanly
    ca_diff, auth2 = _auth(
        "act_d2",
        "expense.create_draft",
        {"owner_id": "emp_101"},
        {
            "amount_minor": 88000,
            "currency": "INR",
            "merchant": "Hotel B",
            "receipt_ref": "rcpt_b",
        },
    )
    r_conflict = adapter.execute(
        authorization=auth2,
        action=ca_diff,
        principal=REQUESTER,
        downstream_idempotency_key="dk_draft_1",
        attempt_sequence=1,
    )
    assert r_conflict.result_class == ToolResultClass.DEFINITIVE_FAILURE
    assert r_conflict.error_code == ErrorCode.IDEMPOTENCY_CONFLICT
    assert len(store.claims) == initial_count + 1


def test_post_dispatch_timeout_returns_ambiguous_and_reconciles_by_key() -> None:
    """Injected post-dispatch timeout leaves OUTCOME_UNKNOWN until reconciled by stable key."""
    store = InMemoryExpenseStore()
    adapter = SyntheticExpenseToolAdapter(
        store=store,
        fault_injector=lambda tool, key: (
            "post_dispatch_timeout" if key == "dk_timeout_1" else "none"
        ),
    )

    ca, auth = _auth(
        "act_sub_1",
        "expense.submit_claim",
        {"claim_id": "claim_demo_001", "owner_id": "emp_101"},
        {"amount_minor": 45000, "currency": "INR"},
    )
    exec_rec = adapter.execute(
        authorization=auth,
        action=ca,
        principal=REQUESTER,
        downstream_idempotency_key="dk_timeout_1",
        attempt_sequence=1,
    )
    assert exec_rec.result_class == ToolResultClass.AMBIGUOUS_TIMEOUT
    assert exec_rec.error_code == ErrorCode.OUTCOME_UNKNOWN
    assert store.claims["claim_demo_001"].status == "SUBMITTED"

    reconciled = adapter.reconcile(
        action_id="act_sub_1",
        downstream_idempotency_key="dk_timeout_1",
    )
    assert reconciled is not None
    assert reconciled.result_class == ToolResultClass.SUCCEEDED
    assert reconciled.outcome_ref == "reconciled:claim_demo_001"

    ca_cross, auth_cross = _auth(
        "act_x",
        "expense.read_claims",
        {"owner_id": "emp_101"},
        {"status": "all"},
    )
    cross_result = adapter.execute(
        authorization=auth_cross,
        action=ca_cross,
        principal=PrincipalContext(
            principal_id="other_user",
            roles=frozenset({"requester"}),
            tenant_id="tenant_demo",
            auth_method="fixture",
        ),
        downstream_idempotency_key="dk_x",
        attempt_sequence=1,
    )
    assert cross_result.result_class == ToolResultClass.DEFINITIVE_FAILURE
    assert cross_result.error_code == ErrorCode.FORBIDDEN
