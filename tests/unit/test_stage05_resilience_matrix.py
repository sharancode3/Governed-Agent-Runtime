"""Stage 05 unit fault-injection matrix tests for OPA/model breakers, fallback exhaustion, and telemetry degradation."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import httpx
import pytest

from app.agents import ModelCallError, RunOrchestrator, ScriptedModelAdapter
from app.domain.entities import (
    AgentRegistration,
    AuthorizationDecision,
    CanonicalAction,
    ModelProposalCandidate,
    ModelTurnResult,
    PolicyInput,
    PrincipalContext,
    Run,
    RunBudget,
)
from app.domain.states import (
    ActionState,
    BreakerState,
    DecisionOutcome,
    DecisionSource,
    DomainViolationError,
    ErrorCode,
    RiskTier,
    RunState,
    TelemetryOutcomeCategory,
)
from app.policy.executor import ActionExecutor, AuthorizationSealAuthority
from app.policy.opa_client import OpaHttpClient
from app.policy.pep import PolicyEnforcementPoint
from app.recovery.resilience import (
    CircuitBreakerRegistry,
    select_compatible_fallback,
)
from app.registry import (
    OPERATION_EXPENSE_READ_CLAIMS,
    OPERATION_EXPENSE_SUBMIT_CLAIM,
    InMemoryAgentRegistry,
)
from app.telemetry import (
    BoundedTelemetryDispatcher,
    InMemoryTelemetryExporter,
    InMemoryTelemetryRepository,
    StructuredTelemetryLogger,
)
from app.tools import InMemoryExpenseStore, SyntheticExpenseToolAdapter
from tests.unit.test_phase5_api_contracts import _InMemoryWorkflowStore

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
REQUESTER = PrincipalContext(
    principal_id="emp_101",
    roles=frozenset({"requester"}),
    tenant_id="tenant_demo",
    auth_method="synthetic_demo_fixture",
)


def _sample_policy_input(action_id: str) -> PolicyInput:
    action = CanonicalAction(
        tool=OPERATION_EXPENSE_READ_CLAIMS,
        target={"owner_id": "emp_101"},
        arguments={"status": "all"},
    )
    return PolicyInput(
        principal_id="emp_101",
        roles=frozenset({"requester"}),
        tenant_id="tenant_demo",
        agent_profile_id="expense_reader",
        agent_profile_version=1,
        policy_bundle_ref="demo-policy-1",
        action_id=action_id,
        canonical_action=action,
        action_digest=action.compute_digest(
            action_id=action_id,
            principal_id="emp_101",
            tenant_id="tenant_demo",
            agent_profile_id="expense_reader",
            agent_profile_version=1,
        ),
    )


def test_opa_client_breaker_lifecycle_and_unrelated_dependency_isolation() -> None:
    """OPA ConnectError/Timeout/5xx opens opa_pdp, blocks short-circuit, probes HALF_OPEN, and recovers CLOSED."""
    breakers = CircuitBreakerRegistry(defaults={"opa_pdp": (3, 30), "model_primary": (3, 30)})
    http_calls = 0
    mode = "connect_error"

    def _handler(_request: httpx.Request) -> httpx.Response:
        nonlocal http_calls
        http_calls += 1
        if mode == "connect_error":
            raise httpx.ConnectError("simulated OPA connection refused")
        if mode == "timeout":
            raise httpx.ReadTimeout("simulated OPA slow timeout")
        if mode == "http_503":
            return httpx.Response(503, json={"error": "overloaded"})
        if mode == "undefined":
            return httpx.Response(200, json={})
        return httpx.Response(
            200,
            json={
                "result": {
                    "decision": "ALLOW",
                    "reason_code": "REQUESTER_READ_OWNED_CLAIMS",
                    "policy_id": "expense-policy",
                    "policy_version": "demo-policy-1",
                    "obligations": [],
                }
            },
        )

    client = OpaHttpClient(
        opa_url="http://127.0.0.1:8181",
        breaker_registry=breakers,
        client=httpx.Client(transport=httpx.MockTransport(_handler)),
    )

    # 3 consecutive failures (connect_error -> timeout -> http_503) trip opa_pdp OPEN
    for next_mode in ("connect_error", "timeout", "http_503"):
        mode = next_mode
        with pytest.raises(DomainViolationError) as exc:
            client.evaluate(
                action_id="act_opa_1",
                input_digest="dig_1",
                policy_input=_sample_policy_input("act_opa_1"),
            )
        assert exc.value.code == ErrorCode.POLICY_UNAVAILABLE

    assert http_calls == 3
    assert breakers.get_status("opa_pdp").state == BreakerState.OPEN
    # Unrelated dependencies remain completely healthy & CLOSED
    assert breakers.get_status("model_primary").state == BreakerState.CLOSED
    assert breakers.get_status("expense_tool_adapter").state == BreakerState.CLOSED

    # 4th call while OPEN fails closed locally without issuing HTTP traffic
    mode = "healthy"
    with pytest.raises(DomainViolationError) as exc_open:
        client.evaluate(
            action_id="act_opa_open",
            input_digest="dig_open",
            policy_input=_sample_policy_input("act_opa_open"),
        )
    assert exc_open.value.code == ErrorCode.POLICY_UNAVAILABLE
    assert http_calls == 3

    # Cooldown elapses -> PROBE / HALF_OPEN -> failed probe re-opens OPEN
    breakers.operator_control(dependency_name="opa_pdp", action="PROBE", reason="cooldown_elapsed")
    mode = "undefined"
    with pytest.raises(DomainViolationError) as exc_undef:
        client.evaluate(
            action_id="act_opa_undef",
            input_digest="dig_undef",
            policy_input=_sample_policy_input("act_opa_undef"),
        )
    assert exc_undef.value.code == ErrorCode.POLICY_UNDEFINED
    assert breakers.get_status("opa_pdp").state == BreakerState.OPEN
    assert http_calls == 4

    # Next HALF_OPEN probe succeeds -> closes opa_pdp to CLOSED with failure_count=0
    breakers.operator_control(dependency_name="opa_pdp", action="PROBE", reason="retry_probe")
    mode = "healthy"
    dec = client.evaluate(
        action_id="act_opa_ok",
        input_digest="dig_ok",
        policy_input=_sample_policy_input("act_opa_ok"),
    )
    assert dec.decision == DecisionOutcome.ALLOW
    final_status = breakers.get_status("opa_pdp")
    assert final_status.state == BreakerState.CLOSED
    assert final_status.failure_count == 0
    assert http_calls == 5


def test_pep_unsupported_obligations_fail_closed_on_allow_and_require_approval() -> None:
    """OPA decisions carrying unknown obligations never authorize tool execution."""

    class _ObligationPolicy:
        def __init__(self, outcome: DecisionOutcome) -> None:
            self._outcome = outcome

        def evaluate(
            self,
            *,
            action_id: str,
            input_digest: str,
            policy_input: PolicyInput,
        ) -> AuthorizationDecision:
            _ = policy_input
            return AuthorizationDecision(
                decision_id=f"dec_{uuid4().hex[:12]}",
                action_id=action_id,
                source=DecisionSource.OPA,
                decision=self._outcome,
                reason_code="TEST_UNSUPPORTED_OBLIGATION",
                input_digest=input_digest,
                evaluated_at=NOW,
                policy_id="expense-policy",
                policy_version="demo-policy-1",
                obligations=("UNKNOWN_OBLIGATION_X",),
            )

    for outcome_kind in (DecisionOutcome.ALLOW, DecisionOutcome.REQUIRE_APPROVAL):
        store = _InMemoryWorkflowStore()
        pep = PolicyEnforcementPoint(
            policy_client=_ObligationPolicy(outcome_kind),
            authority=AuthorizationSealAuthority(),
            build_version="0.10.0-test",
            persistence=store,
        )
        reg = AgentRegistration(
            profile_id="expense_assistant",
            profile_version=1,
            owner_id="system",
            enabled=True,
            capabilities=frozenset({OPERATION_EXPENSE_READ_CLAIMS, OPERATION_EXPENSE_SUBMIT_CLAIM}),
            model_ref="scripted-deterministic-v1",
            policy_bundle_ref="demo-policy-1",
            budget=RunBudget(max_model_turns=3, max_action_proposals=3),
            allowed_roles=frozenset({"requester"}),
            created_at=NOW,
        )
        run = Run(
            run_id=f"run_obl_{uuid4().hex[:8]}",
            principal_id=REQUESTER.principal_id,
            tenant_id=REQUESTER.tenant_id,
            agent_profile_id=reg.profile_id,
            agent_profile_version=1,
            policy_version="demo-policy-1",
            build_version="0.10.0-test",
            task_summary="Read claims",
            budget=reg.budget,
            created_at=NOW,
            updated_at=NOW,
            correlation_id="corr_obl",
            state=RunState.RUNNING,
        )
        res = pep.evaluate_proposal(
            run=run,
            principal=REQUESTER,
            registration=reg,
            candidate=ModelProposalCandidate(
                tool=OPERATION_EXPENSE_READ_CLAIMS,
                target={"owner_id": REQUESTER.principal_id},
                arguments={"status": "all"},
            ),
            idempotency_key=f"idem-{outcome_kind.value}",
            now=NOW,
        )
        assert res.authorization is None
        assert res.approval is None
        assert res.error_code == ErrorCode.POLICY_UNDEFINED
        assert res.action.state == ActionState.FAILED
        assert run.state == RunState.FAILED


def test_fallback_exhaustion_and_capability_scope_invariance() -> None:
    """Dual-region or missing-adapter exhaustion stops safely; permitted fallback preserves exact capabilities."""
    breakers = CircuitBreakerRegistry()
    breakers.operator_control(dependency_name="region_primary", action="TRIP", reason="sim_outage_p")
    breakers.operator_control(dependency_name="region_secondary", action="TRIP", reason="sim_outage_s")

    both_down = select_compatible_fallback(
        primary_model_ref="gemini-2.5-pro",
        risk_tier=RiskTier.LOW,
        approved_downgrade=True,
        breaker_registry=breakers,
    )
    assert both_down.allowed is False
    assert both_down.requires_human_takeover is True
    assert both_down.degrade_mode == "SAFE_STOP_HUMAN_TAKEOVER"

    # Restore secondary only, exhaust available_adapters for Ollama fallback
    breakers.operator_control(dependency_name="region_secondary", action="RESET", reason="restored")
    exhausted = select_compatible_fallback(
        primary_model_ref="qwen3:4b-instruct-2507-q4_K_M",
        risk_tier=RiskTier.MEDIUM,
        breaker_registry=breakers,
        available_adapters=("qwen3:4b-instruct-2507-q4_K_M",),
    )
    assert exhausted.allowed is False
    assert exhausted.degrade_mode == "SAFE_STOP_HUMAN_TAKEOVER"

    # Permitted fallback on MEDIUM selects qwen2.5-coder:3b without expanding reader capabilities
    permitted = select_compatible_fallback(
        primary_model_ref="qwen3:4b-instruct-2507-q4_K_M",
        risk_tier=RiskTier.MEDIUM,
        breaker_registry=breakers,
        available_adapters=("qwen2.5-coder:3b",),
    )
    assert permitted.allowed is True
    assert permitted.selected_model_ref == "qwen2.5-coder:3b"
    assert permitted.selected_route == "region_secondary"

    # Run executed under fallback model on expense_reader STILL blocks expense.submit_claim before OPA
    store = _InMemoryWorkflowStore()
    expense_store = InMemoryExpenseStore()
    reader_fallback = AgentRegistration(
        profile_id="expense_reader_fallback",
        profile_version=1,
        owner_id="system",
        enabled=True,
        capabilities=frozenset({OPERATION_EXPENSE_READ_CLAIMS}),
        model_ref="qwen2.5-coder:3b",
        policy_bundle_ref="demo-policy-1",
        budget=RunBudget(max_model_turns=3, max_action_proposals=2),
        allowed_roles=frozenset({"requester"}),
        created_at=NOW,
    )
    registry = InMemoryAgentRegistry([reader_fallback])
    opa_calls = 0

    class _SpyPolicy:
        def evaluate(self, **_kwargs):  # type: ignore[no-untyped-def]
            nonlocal opa_calls
            opa_calls += 1
            raise AssertionError("OPA must never run on unregistered capability")

    authority = AuthorizationSealAuthority()
    pep = PolicyEnforcementPoint(
        policy_client=_SpyPolicy(),  # type: ignore[arg-type]
        authority=authority,
        build_version="0.10.0-test",
        persistence=store,
    )
    executor = ActionExecutor(
        adapters={OPERATION_EXPENSE_READ_CLAIMS: SyntheticExpenseToolAdapter(store=expense_store)},
        authority=authority,
        build_version="0.10.0-test",
        persistence=store,
    )
    run = Run(
        run_id="run_fb_cap",
        principal_id=REQUESTER.principal_id,
        tenant_id=REQUESTER.tenant_id,
        agent_profile_id=reader_fallback.profile_id,
        agent_profile_version=1,
        policy_version="demo-policy-1",
        build_version="0.10.0-test",
        task_summary="Attempt write via fallback model",
        budget=reader_fallback.budget,
        created_at=NOW,
        updated_at=NOW,
        correlation_id="corr_fb_cap",
        state=RunState.RUNNING,
    )
    store.save_run(run)
    orch = RunOrchestrator(
        registry=registry,
        store=store,
        model_adapter=ScriptedModelAdapter(
            model_ref="qwen2.5-coder:3b",
            default_turns=[
                ModelTurnResult(
                    proposals=(
                        ModelProposalCandidate(
                            tool=OPERATION_EXPENSE_SUBMIT_CLAIM,
                            target={"claim_id": "claim_demo_001", "owner_id": "emp_101"},
                            arguments={"amount_minor": 45000, "currency": "INR"},
                        ),
                    )
                )
            ],
        ),
        pep=pep,
        executor=executor,
        build_version="0.10.0-test",
        max_model_retries=0,
        retry_backoff_seconds=0.0,
    )
    res = orch.execute_run(run_id=run.run_id, principal=REQUESTER, now=NOW)
    assert res.run.state == RunState.DENIED
    assert res.actions[0].state == ActionState.DENIED
    assert opa_calls == 0
    assert len(store.executions) == 0


def test_model_breaker_recovery_and_telemetry_saturation_redaction() -> None:
    """Model 429/overload trips model_primary and recovers on HALF_OPEN; telemetry queue saturation drops FIFO exports without leaking secrets or changing auth."""
    breakers = CircuitBreakerRegistry(defaults={"model_primary": (2, 30), "opa_pdp": (3, 30)})
    store_tel = InMemoryTelemetryRepository()
    exporter = InMemoryTelemetryExporter(always_fail=True)
    dispatcher = BoundedTelemetryDispatcher(store=store_tel, exporter=exporter, max_queue_size=2)
    telemetry = StructuredTelemetryLogger(
        service_name="gar-stage05-test",
        build_version="0.10.0-test",
        logger=logging.getLogger("gar.stage05.telemetry"),
        dispatcher=dispatcher,
    )

    store = _InMemoryWorkflowStore()
    expense_store = InMemoryExpenseStore()
    reg = AgentRegistration(
        profile_id="expense_reader",
        profile_version=1,
        owner_id="system",
        enabled=True,
        capabilities=frozenset({OPERATION_EXPENSE_READ_CLAIMS}),
        model_ref="scripted-deterministic-v1",
        policy_bundle_ref="demo-policy-1",
        budget=RunBudget(max_model_turns=3, max_action_proposals=2),
        allowed_roles=frozenset({"requester"}),
        created_at=NOW,
    )
    registry = InMemoryAgentRegistry([reg])

    class _AllowReadPolicy:
        def evaluate(
            self,
            *,
            action_id: str,
            input_digest: str,
            policy_input: PolicyInput,
        ) -> AuthorizationDecision:
            _ = policy_input
            return AuthorizationDecision(
                decision_id=f"dec_{uuid4().hex[:12]}",
                action_id=action_id,
                source=DecisionSource.OPA,
                decision=DecisionOutcome.ALLOW,
                reason_code="REQUESTER_READ_OWNED_CLAIMS",
                input_digest=input_digest,
                evaluated_at=NOW,
                policy_id="expense-policy",
                policy_version="demo-policy-1",
            )

    authority = AuthorizationSealAuthority()
    pep = PolicyEnforcementPoint(
        policy_client=_AllowReadPolicy(),
        authority=authority,
        build_version="0.10.0-test",
        persistence=store,
        telemetry=telemetry,
    )
    executor = ActionExecutor(
        adapters={OPERATION_EXPENSE_READ_CLAIMS: SyntheticExpenseToolAdapter(store=expense_store)},
        authority=authority,
        build_version="0.10.0-test",
        persistence=store,
        telemetry=telemetry,
    )

    # First run: rate limit (429 retryable) + overload (503 retryable) trip model_primary OPEN
    r1 = Run(
        run_id="run_mfail_1",
        principal_id=REQUESTER.principal_id,
        tenant_id=REQUESTER.tenant_id,
        agent_profile_id="expense_reader",
        agent_profile_version=1,
        policy_version="demo-policy-1",
        build_version="0.10.0-test",
        task_summary="Bearer super_secret_token_xyz postgresql://gar:pw@localhost/db",
        budget=reg.budget,
        created_at=NOW,
        updated_at=NOW,
        correlation_id="corr_mfail_1",
        state=RunState.RUNNING,
    )
    store.save_run(r1)
    failing_orch = RunOrchestrator(
        registry=registry,
        store=store,
        model_adapter=ScriptedModelAdapter(
            default_turns=[
                ModelCallError("Model rate limited (HTTP 429)", retryable=True),
                ModelCallError("Model overloaded (HTTP 503)", retryable=True),
            ]
        ),
        pep=pep,
        executor=executor,
        build_version="0.10.0-test",
        max_model_retries=1,
        retry_backoff_seconds=0.0,
        telemetry=telemetry,
        breaker_registry=breakers,
    )
    res_fail = failing_orch.execute_run(run_id=r1.run_id, principal=REQUESTER, now=NOW)
    assert res_fail.run.state == RunState.FAILED
    assert breakers.get_status("model_primary").state == BreakerState.OPEN
    # opa_pdp remains untouched
    assert breakers.get_status("opa_pdp").state == BreakerState.CLOSED

    # Probe HALF_OPEN & healthy model call recovers model_primary -> CLOSED cleanly,
    # even while telemetry exporter stays failing & saturated (max_queue_size=2).
    breakers.operator_control(dependency_name="model_primary", action="PROBE", reason="cooldown_ok")
    r2 = Run(
        run_id="run_mrec_2",
        principal_id=REQUESTER.principal_id,
        tenant_id=REQUESTER.tenant_id,
        agent_profile_id="expense_reader",
        agent_profile_version=1,
        policy_version="demo-policy-1",
        build_version="0.10.0-test",
        task_summary="Read claims Bearer another_secret_999",
        budget=reg.budget,
        created_at=NOW + timedelta(seconds=10),
        updated_at=NOW + timedelta(seconds=10),
        correlation_id="corr_mrec_2",
        state=RunState.RUNNING,
    )
    store.save_run(r2)
    healthy_orch = RunOrchestrator(
        registry=registry,
        store=store,
        model_adapter=ScriptedModelAdapter(
            default_turns=[
                ModelTurnResult(
                    proposals=(
                        ModelProposalCandidate(
                            tool=OPERATION_EXPENSE_READ_CLAIMS,
                            target={"owner_id": "emp_101"},
                            arguments={"status": "all"},
                        ),
                    )
                ),
                ModelTurnResult(proposals=()),
            ]
        ),
        pep=pep,
        executor=executor,
        build_version="0.10.0-test",
        max_model_retries=0,
        retry_backoff_seconds=0.0,
        telemetry=telemetry,
        breaker_registry=breakers,
    )
    res_ok = healthy_orch.execute_run(run_id=r2.run_id, principal=REQUESTER, now=NOW)
    assert res_ok.run.state == RunState.SUCCEEDED
    assert breakers.get_status("model_primary").state == BreakerState.CLOSED

    # Verify telemetry saturation dropped older buffered exports while store retained all records redacted
    snap = dispatcher.health_snapshot()
    assert snap.status == "degraded"
    assert snap.buffered_count == 2
    assert snap.dropped_count >= 1
    assert snap.failure_count >= 3
    assert len(exporter.exported_records) == 0

    stored_rows, stored_total = store_tel.list_telemetry_records(tenant_id="tenant_demo", limit=50)
    assert stored_total >= 4
    serialized = str(stored_rows)
    assert "super_secret_token_xyz" not in serialized
    assert "another_secret_999" not in serialized
    assert TelemetryOutcomeCategory.DEPENDENCY_ERROR in {r.outcome_category for r in stored_rows}

    # Exporter recovers -> remaining 2 buffered items flush cleanly
    exporter.set_always_fail(False)
    assert dispatcher.flush() == 2
    assert dispatcher.health_snapshot().status == "healthy"

    # Store failure during dispatch degrades telemetry without blocking callers
    class _BrokenTelStore:
        def save_telemetry_record(self, _rec):  # type: ignore[no-untyped-def]
            raise RuntimeError("SIMULATED_TELEMETRY_DB_DOWN")

    broken_disp = BoundedTelemetryDispatcher(
        store=_BrokenTelStore(),  # type: ignore[arg-type]
        exporter=exporter,
        max_queue_size=2,
    )
    broken_tel = StructuredTelemetryLogger(
        service_name="gar-stage05-broken-store",
        build_version="0.10.0-test",
        dispatcher=broken_disp,
    )
    broken_tel.record_telemetry_event(
        event_type="HTTP_REQUEST_COMPLETED",
        actor_type="system",
        actor_id="TEST",
        correlation_id="corr_broken_tel",
        details={"path": "/v1/runs", "status_code": 200},
    )
    broken_snap = broken_disp.health_snapshot()
    assert broken_snap.status == "degraded"
    assert broken_snap.failure_count == 1
    assert broken_snap.buffered_count == 1
