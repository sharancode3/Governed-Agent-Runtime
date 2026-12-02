"""Phase 05 unit tests for usage provenance, pricing rules, budget limits, anomalies, and recs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic_settings import SettingsConfigDict

from app.agents import ScriptedModelAdapter
from app.api.auth import list_fixture_principals
from app.configuration.settings import Settings
from app.cost import InMemoryCostAndCapacityRepository
from app.domain.entities import (
    AgentRegistration,
    AuthorizationDecision,
    ModelProposalCandidate,
    ModelTurnResult,
    PolicyInput,
    Run,
    RunBudget,
)
from app.domain.states import (
    CostStatus,
    DecisionOutcome,
    DecisionSource,
    ProfileLifecycleState,
    RunState,
    UsageMeasurementSource,
)
from app.main import create_app
from app.registry import (
    OPERATION_EXPENSE_READ_CLAIMS,
    InMemoryAgentRegistry,
    build_temporary_seed_profiles,
)
from app.tools import InMemoryExpenseStore, default_seed_claims
from tests.unit.test_phase5_api_contracts import _InMemoryWorkflowStore


class _P05UnitSettings(Settings):
    model_config = SettingsConfigDict(env_prefix="GAR_", env_file=None, extra="ignore")


class _AllowAllPolicyPort:
    def evaluate(
        self,
        *,
        action_id: str,
        input_digest: str,
        policy_input: PolicyInput,
    ) -> AuthorizationDecision:
        return AuthorizationDecision(
            decision_id=f"dec_{uuid4().hex[:12]}",
            action_id=action_id,
            source=DecisionSource.OPA,
            decision=DecisionOutcome.ALLOW,
            reason_code="UNIT_ALLOW",
            input_digest=input_digest,
            evaluated_at=datetime.now(timezone.utc),
            policy_id="expense-policy",
            policy_version=policy_input.policy_bundle_ref,
            obligations=(),
        )


def test_usage_pricing_distinguishes_reported_estimated_and_unknown_never_zero() -> None:
    registry = InMemoryAgentRegistry(build_temporary_seed_profiles())
    workflow_store = _InMemoryWorkflowStore()
    for p in list_fixture_principals():
        workflow_store.upsert_principal(p)
    cost_store = InMemoryCostAndCapacityRepository()

    app = create_app(
        _P05UnitSettings(build_version="0.10.0-p05", auto_execute_runs=False, run_recovery_on_startup=False),
        registry=registry,
        store=workflow_store,
        policy_client=_AllowAllPolicyPort(),
        expense_store=InMemoryExpenseStore(default_seed_claims()),
        model_adapter=ScriptedModelAdapter(),
        cost_store=cost_store,
        readiness_checker=lambda: (True, True),
    )

    with TestClient(app) as client:
        # Requester is forbidden from operator cost endpoints
        assert client.get("/v1/cost/summary", headers={"X-GAR-Dev-Principal": "emp_101"}).status_code == 403
        assert client.get("/v1/cost/pricing", headers={"X-GAR-Dev-Principal": "emp_101"}).status_code == 403

        svc = app.state.runtime.cost_service
        assert svc is not None
        now = datetime.now(timezone.utc)

        # 1. Gemini provider-reported tokens with pinned synthetic rate card -> ESTIMATED_FROM_PRICE_CATALOG
        u_gem = svc.record_turn_usage(
            tenant_id="tenant_demo",
            run_id="run_gem_1",
            agent_profile_id="expense_assistant",
            agent_profile_version=1,
            turn_number=1,
            model_ref="gemini-2.5-pro",
            provider="gemini",
            measurement_source=UsageMeasurementSource.PROVIDER_REPORTED.value,
            input_tokens=1000,
            output_tokens=500,
            latency_ms=120,
            event_time=now,
        )
        assert u_gem.measurement_source == UsageMeasurementSource.PROVIDER_REPORTED.value
        assert u_gem.cost_status == CostStatus.ESTIMATED_FROM_PRICE_CATALOG.value
        assert u_gem.price_version == "price-ref-v1"
        assert u_gem.provider_reported_cost_usd is None
        # (1000/1M * 1.25) + (500/1M * 10.00) = 0.00125 + 0.005 = 0.00625
        assert u_gem.estimated_cost_usd == 0.00625

        # 2. Scripted model with no tokens & no pricing rule -> UNMEASURED + UNKNOWN (never 0!)
        u_script = svc.record_turn_usage(
            tenant_id="tenant_demo",
            run_id="run_scr_1",
            agent_profile_id="expense_reader",
            agent_profile_version=1,
            turn_number=1,
            model_ref="scripted-deterministic-v1",
            provider="scripted",
            latency_ms=4,
            event_time=now,
        )
        assert u_script.measurement_source == UsageMeasurementSource.UNMEASURED.value
        assert u_script.cost_status == CostStatus.UNKNOWN.value
        assert u_script.estimated_cost_usd is None
        assert u_script.cost_reason == "MISSING_TOKEN_USAGE"

        # 3. Scripted model with estimated tokens but still no pricing rule -> TOKEN_ESTIMATE + MISSING_PRICING_RULE
        u_est_unpriced = svc.record_turn_usage(
            tenant_id="tenant_demo",
            run_id="run_scr_2",
            agent_profile_id="expense_reader",
            agent_profile_version=1,
            turn_number=1,
            model_ref="scripted-deterministic-v1",
            provider="scripted",
            input_tokens=400,
            output_tokens=100,
            latency_ms=5,
            event_time=now,
        )
        assert u_est_unpriced.measurement_source == UsageMeasurementSource.TOKEN_ESTIMATE.value
        assert u_est_unpriced.cost_status == CostStatus.UNKNOWN.value
        assert u_est_unpriced.estimated_cost_usd is None
        assert u_est_unpriced.cost_reason == "MISSING_PRICING_RULE"

        # Verify summary separates reported vs estimated vs unknown
        sum_resp = client.get("/v1/cost/summary", headers={"X-GAR-Dev-Principal": "ops_001"})
        assert sum_resp.status_code == 200
        body = sum_resp.json()
        assert body["provider_reported_cost_usd"] is None
        assert body["estimated_cost_usd"] == 0.00625
        assert body["unknown_cost_calls"] == 2
        assert body["unmeasured_token_calls"] == 1
        assert any("null" in d.lower() for d in body["disclosures"])

        by_pid = {item["agent_profile_id"]: item for item in body["items"]}
        assert by_pid["expense_assistant"]["provider_reported_input_tokens"] == 1000
        assert by_pid["expense_reader"]["estimated_input_tokens"] == 400
        assert by_pid["expense_reader"]["estimated_cost_usd"] is None
        assert by_pid["expense_reader"]["unknown_cost_calls"] == 2

        # Operator adds custom versioned pricing entry
        pr = client.post(
            "/v1/cost/pricing",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "price_version": "custom-ops-v2",
                "provider": "openai",
                "model_ref": "gpt-4.1-mini",
                "currency": "USD",
                "unit": "PER_1M_TOKENS",
                "input_rate_per_1m_usd": 0.4,
                "output_rate_per_1m_usd": 1.6,
                "source": "synthetic_operator_catalog",
                "provenance": "Added for deterministic unit billing test.",
            },
        )
        assert pr.status_code == 201
        assert pr.json()["price_version"] == "custom-ops-v2"


def test_orchestrator_token_elapsed_cost_limits_and_refund_preserving_durability() -> None:
    now = datetime.now(timezone.utc)
    profiles = [
        AgentRegistration(
            profile_id="tight_token_gem",
            profile_version=1,
            owner_id="ops_001",
            enabled=True,
            capabilities=frozenset({OPERATION_EXPENSE_READ_CLAIMS}),
            model_ref="gemini-2.5-flash",
            policy_bundle_ref="demo-policy-1",
            budget=RunBudget(
                max_model_turns=5,
                max_action_proposals=5,
                max_total_tokens=100,
                max_elapsed_seconds=60,
                max_estimated_cost_usd=0.05,
            ),
            allowed_roles=frozenset({"requester", "operator"}),
            created_at=now,
            lifecycle_state=ProfileLifecycleState.ACTIVE,
            is_active=True,
        )
    ]
    registry = InMemoryAgentRegistry(profiles)
    workflow_store = _InMemoryWorkflowStore()
    for p in list_fixture_principals():
        workflow_store.upsert_principal(p)
    cost_store = InMemoryCostAndCapacityRepository()

    # Model adapter returns 120 tokens + 1 proposal on turn 1 -> post-measurement halt BEFORE action!
    over_adapter = ScriptedModelAdapter(
        model_ref="gemini-2.5-flash",
        provider="gemini",
        default_turns=[
            ModelTurnResult(
                proposals=(
                    ModelProposalCandidate(
                        tool=OPERATION_EXPENSE_READ_CLAIMS,
                        target={"owner_id": "emp_101"},
                        arguments={},
                    ),
                ),
                input_tokens=80,
                output_tokens=40,
                latency_ms=25,
                measurement_source=UsageMeasurementSource.PROVIDER_REPORTED.value,
            )
        ],
    )
    app = create_app(
        _P05UnitSettings(build_version="0.10.0-p05", auto_execute_runs=False, run_recovery_on_startup=False),
        registry=registry,
        store=workflow_store,
        policy_client=_AllowAllPolicyPort(),
        expense_store=InMemoryExpenseStore(default_seed_claims()),
        model_adapter=over_adapter,
        cost_store=cost_store,
        readiness_checker=lambda: (True, True),
    )

    with TestClient(app) as client:
        orch = app.state.runtime.orchestrator
        assert orch is not None
        principal = next(p for p in list_fixture_principals() if p.principal_id == "emp_101")

        run_tok = Run(
            run_id="run_tok_over",
            principal_id="emp_101",
            tenant_id="tenant_demo",
            agent_profile_id="tight_token_gem",
            agent_profile_version=1,
            policy_version="demo-policy-1",
            build_version="0.10.0-p05",
            task_summary="Over token budget test",
            budget=profiles[0].budget,
            created_at=now,
            updated_at=now,
            correlation_id="corr_tok_1",
            state=RunState.RUNNING,
        )
        workflow_store.save_run(run_tok)
        res = orch.execute_run(run_id="run_tok_over", principal=principal, now=now + timedelta(seconds=1))
        assert res.run.state == RunState.LIMIT_REACHED
        assert res.run.limit_reason == "POST_CALL_TOKEN_BUDGET_EXCEEDED"
        assert res.actions == ()  # proposal skipped after exceeding token limit
        # Durability preserved: UsageRecord + MODEL_TURN_COMPLETED + RUN_LIMIT_REACHED exist
        assert len(cost_store.usage) == 1
        assert cost_store.usage[0].total_tokens == 120
        ev_items, _ = workflow_store.list_audit_events_paginated("run_tok_over", limit=50, offset=0)
        ev_types = [e.event_type for e in ev_items]
        assert "MODEL_TURN_COMPLETED" in ev_types
        assert "RUN_LIMIT_REACHED" in ev_types
        assert client.get("/v1/cost/usage", headers={"X-GAR-Dev-Principal": "ops_001"}).status_code == 200

        # Pre-call elapsed timeout check fails closed before touching model adapter
        old_run = Run(
            run_id="run_elapsed_over",
            principal_id="emp_101",
            tenant_id="tenant_demo",
            agent_profile_id="tight_token_gem",
            agent_profile_version=1,
            policy_version="demo-policy-1",
            build_version="0.10.0-p05",
            task_summary="Elapsed timeout test",
            budget=profiles[0].budget,
            created_at=now - timedelta(seconds=120),
            updated_at=now - timedelta(seconds=120),
            correlation_id="corr_el_1",
            state=RunState.RUNNING,
        )
        workflow_store.save_run(old_run)
        res_el = orch.execute_run(run_id="run_elapsed_over", principal=principal, now=now)
        assert res_el.run.state == RunState.LIMIT_REACHED
        assert res_el.run.limit_reason == "ELAPSED_TIME_BUDGET_EXCEEDED"

        # Refund semantics on failed reservation leave 0 consumed
        svc = app.state.runtime.cost_service
        assert svc is not None
        pool = cost_store.upsert_budget_pool(
            pool_id="pool_refund_test",
            tenant_id="tenant_demo",
            scope_type="PROFILE",
            scope_id="tight_token_gem",
            max_tokens=200,
            max_estimated_cost_usd=0.01,
            now=now,
        )
        assert pool.consumed_tokens == 0
        _, rsv, ok, _ = svc.reserve_budget(
            pool_id="pool_refund_test",
            run_id="run_rsv",
            tokens_requested=150,
            cost_requested_usd=0.005,
            now=now,
        )
        assert ok is True and rsv is not None
        settled_pool, settled_res = svc.settle_or_refund_budget(
            reservation_id=rsv.reservation_id,
            actual_tokens=0,
            actual_cost_usd=0.0,
            refund=True,
            now=now,
        )
        assert settled_res.status == "REFUNDED"
        assert settled_pool.reserved_tokens == 0
        assert settled_pool.consumed_tokens == 0


def test_anomalies_and_human_approved_recommendations_never_auto_apply() -> None:
    registry = InMemoryAgentRegistry(build_temporary_seed_profiles())
    workflow_store = _InMemoryWorkflowStore()
    for p in list_fixture_principals():
        workflow_store.upsert_principal(p)
    cost_store = InMemoryCostAndCapacityRepository()

    app = create_app(
        _P05UnitSettings(build_version="0.10.0-p05", auto_execute_runs=False, run_recovery_on_startup=False),
        registry=registry,
        store=workflow_store,
        policy_client=_AllowAllPolicyPort(),
        expense_store=InMemoryExpenseStore(default_seed_claims()),
        model_adapter=ScriptedModelAdapter(),
        cost_store=cost_store,
        readiness_checker=lambda: (True, True),
    )

    with TestClient(app) as client:
        svc = app.state.runtime.cost_service
        assert svc is not None
        now = datetime.now(timezone.utc)
        for i in range(3):
            svc.record_turn_usage(
                tenant_id="tenant_demo",
                run_id=f"run_pro_{i}",
                agent_profile_id="expense_reader",
                agent_profile_version=1,
                turn_number=1,
                model_ref="gemini-2.5-pro",
                provider="gemini",
                measurement_source="PROVIDER_REPORTED",
                input_tokens=30000,
                output_tokens=20000,
                latency_ms=200,
                event_time=now,
            )

        anm_resp = client.post(
            "/v1/cost/anomalies/detect",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "window_minutes": 60,
                "token_spike_threshold": 10000,
                "cost_spike_threshold_usd": 0.1,
                "failed_call_threshold": 3,
            },
        )
        assert anm_resp.status_code == 200
        a_types = {item["anomaly_type"] for item in anm_resp.json()["items"]}
        assert "TOKEN_SPIKE" in a_types
        assert "COST_SPIKE" in a_types

        rec_resp = client.post(
            "/v1/cost/recommendations/generate",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={"agent_profile_id": "expense_reader"},
        )
        assert rec_resp.status_code == 200
        recs = rec_resp.json()["items"]
        assert len(recs) >= 2
        assert all(r["requires_human_approval"] is True and r["auto_applied"] is False for r in recs)

        first_rec_id = recs[0]["rec_id"]
        dec_resp = client.post(
            f"/v1/cost/recommendations/{first_rec_id}/decision",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={"approve": True, "reason": "Verified evidence; schedule manual draft review."},
        )
        assert dec_resp.status_code == 200
        assert dec_resp.json()["status"] == "APPROVED_FOR_MANUAL_CHANGE"
        assert dec_resp.json()["auto_applied"] is False
        # Active profile in agent_registry must remain unchanged!
        assert registry.get_profile("expense_reader").model_ref == "scripted-deterministic-v1"  # type: ignore[union-attr]
