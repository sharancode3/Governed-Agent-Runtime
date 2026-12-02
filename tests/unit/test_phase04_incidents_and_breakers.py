"""Phase 04 unit tests for circuit breakers, detection dedup, containment, fallback, and RBAC."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic_settings import SettingsConfigDict

from app.agents import ModelCallError, ScriptedModelAdapter
from app.api.auth import list_fixture_principals
from app.application.incident_service import InMemoryIncidentAndResilienceRepository
from app.configuration.settings import Settings
from app.domain.entities import (
    Action,
    ActionResolution,
    AuditEvent,
    AuthorizationDecision,
    CanonicalAction,
    ModelTurnResult,
    PolicyInput,
    Run,
)
from app.domain.states import (
    TERMINAL_RUN_STATES,
    ActionState,
    BreakerState,
    DecisionOutcome,
    DecisionSource,
    DomainViolationError,
    ErrorCode,
    IncidentState,
    ManualResolutionOutcome,
    RiskTier,
    RunState,
)
from app.main import create_app
from app.policy.opa_client import OpaHttpClient
from app.recovery import (
    CircuitBreakerRegistry,
    evaluate_detection_rules,
    select_compatible_fallback,
)
from app.registry import InMemoryAgentRegistry, build_temporary_seed_profiles
from app.telemetry import InMemoryTelemetryRepository, StructuredTelemetryLogger
from app.tools import InMemoryExpenseStore, default_seed_claims
from tests.unit.test_phase5_api_contracts import _InMemoryWorkflowStore


class _UnitSettings(Settings):
    model_config = SettingsConfigDict(env_prefix="GAR_", env_file=None, extra="ignore")


class _P04WorkflowStore(_InMemoryWorkflowStore):
    """In-memory workflow store implementing P1/Phase 04 ActionResolutionStorePort methods."""

    def __init__(self) -> None:
        super().__init__()
        self.resolutions: dict[str, ActionResolution] = {}

    def list_non_terminal_runs_for_profile(self, profile_id: str) -> list[Run]:
        return [
            r
            for r in self.runs.values()
            if r.agent_profile_id == profile_id and r.state not in TERMINAL_RUN_STATES
        ]

    def list_actions_by_states(
        self,
        *,
        tenant_id: str,
        states: tuple[ActionState, ...],
        limit: int = 50,
    ) -> list[tuple[Action, Run]]:
        items: list[tuple[Action, Run]] = []
        for act in self.actions.values():
            run = self.runs.get(act.run_id)
            if run is not None and run.tenant_id == tenant_id and act.state in states:
                items.append((act, run))
        return items[:limit]

    def get_action_resolution(self, action_id: str) -> ActionResolution | None:
        return self.resolutions.get(action_id)

    def record_manual_resolution_atomically(
        self,
        *,
        resolution: ActionResolution,
        action: Action,
        run: Run,
        event: AuditEvent,
    ) -> None:
        with self._lock:
            self.resolutions[resolution.action_id] = resolution
            self.actions[action.action_id] = action
            self.runs[run.run_id] = run
            self.events.append(event)

    def build_operational_scorecard_rows(
        self,
        *,
        tenant_id: str,
        agent_profile_id: str | None = None,
    ) -> list[dict[str, object]]:
        return []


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


def test_breaker_concurrency_single_half_open_probe_and_recovery() -> None:
    store = InMemoryIncidentAndResilienceRepository()
    reg = CircuitBreakerRegistry(store=store, defaults={"model_primary": (2, 30)})
    t0 = datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc)

    assert reg.before_call("model_primary", now=t0)[0] is True
    s1 = reg.record_failure("model_primary", error_code="TIMEOUT", now=t0)
    assert s1.state == BreakerState.CLOSED
    s2 = reg.record_failure("model_primary", error_code="TIMEOUT", now=t0 + timedelta(seconds=1))
    assert s2.state == BreakerState.OPEN

    # Before cooldown expires, calls are rejected cleanly
    assert reg.before_call("model_primary", now=t0 + timedelta(seconds=10))[0] is False

    # After cooldown expires, 8 concurrent callers contend for HALF_OPEN -> ONLY 1 probe wins
    probe_ts = t0 + timedelta(seconds=35)
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [
            pool.submit(reg.before_call, "model_primary", now=probe_ts)
            for _ in range(8)
        ]
        results = [f.result() for f in futures]
    permitted = [r for r in results if r[0]]
    assert len(permitted) == 1
    assert permitted[0][1] is True
    assert reg.get_status("model_primary").state == BreakerState.HALF_OPEN

    # Probe failure re-opens; probe after another cooldown + success closes cleanly
    reopened = reg.record_failure("model_primary", error_code="STILL_DOWN", now=probe_ts)
    assert reopened.state == BreakerState.OPEN
    assert reopened.half_open_probe_in_flight is False

    probe_ts2 = probe_ts + timedelta(seconds=35)
    ok2, is_probe2, _ = reg.before_call("model_primary", now=probe_ts2)
    assert ok2 and is_probe2
    closed = reg.record_success("model_primary", now=probe_ts2)
    assert closed.state == BreakerState.CLOSED
    assert closed.failure_count == 0


def test_opa_breaker_fails_closed_and_fallback_respects_risk_tier() -> None:
    reg = CircuitBreakerRegistry(defaults={"opa_pdp": (2, 60), "region_primary": (1, 60), "region_secondary": (2, 60)})

    def _always_fail_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "opa down"})

    client = httpx.Client(transport=httpx.MockTransport(_always_fail_handler))
    opa = OpaHttpClient(opa_url="http://127.0.0.1:18181", client=client, breaker_registry=reg)
    pi = PolicyInput(
        principal_id="emp_101",
        roles=frozenset({"requester"}),
        tenant_id="tenant_demo",
        agent_profile_id="expense_assistant",
        agent_profile_version=1,
        policy_bundle_ref="demo-policy-1",
        action_id="act_1",
        canonical_action=CanonicalAction(tool="expense.read_claims", target={"owner_id": "emp_101"}, arguments={}),
        action_digest="a" * 64,
    )
    for _ in range(2):
        with pytest.raises(DomainViolationError) as err:
            opa.evaluate(action_id="act_1", input_digest="a" * 64, policy_input=pi)
        assert err.value.code == ErrorCode.POLICY_UNAVAILABLE

    assert reg.get_status("opa_pdp").state == BreakerState.OPEN
    with pytest.raises(DomainViolationError) as err2:
        opa.evaluate(action_id="act_2", input_digest="a" * 64, policy_input=pi)
    assert err2.value.code == ErrorCode.POLICY_UNAVAILABLE
    assert "breaker is OPEN" in str(err2.value)

    # Synthetic regional outage + tier-aware fallback
    reg.operator_control(dependency_name="region_primary", action="TRIP", reason="Simulated outage")
    tier3_blocked = select_compatible_fallback(
        primary_model_ref="gemini-2.5-pro",
        risk_tier=RiskTier.HIGH_CRITICAL,
        approved_downgrade=False,
        breaker_registry=reg,
    )
    assert tier3_blocked.allowed is False
    assert tier3_blocked.requires_human_takeover is True
    assert tier3_blocked.degrade_mode == "SAFE_STOP_HUMAN_TAKEOVER"

    tier2_allowed = select_compatible_fallback(
        primary_model_ref="gemini-2.5-pro",
        risk_tier=RiskTier.MEDIUM,
        breaker_registry=reg,
    )
    assert tier2_allowed.allowed is True
    assert tier2_allowed.selected_route == "region_secondary"
    assert tier2_allowed.selected_model_ref == "gemini-2.5-flash"


def test_orchestrator_halts_when_model_breaker_opens() -> None:
    registry = InMemoryAgentRegistry(build_temporary_seed_profiles())
    workflow_store = _InMemoryWorkflowStore()
    for p in list_fixture_principals():
        workflow_store.upsert_principal(p)
    incident_store = InMemoryIncidentAndResilienceRepository()
    breakers = CircuitBreakerRegistry(store=incident_store, defaults={"model_primary": (2, 60)})

    class _DownAdapter:
        model_ref = "scripted-deterministic-v1"
        provider = "scripted"

        def propose_next(self, **_kwargs: object) -> ModelTurnResult:
            raise ModelCallError("Simulated model outage", retryable=False)

    app = create_app(
        _UnitSettings(build_version="0.10.0-p04", auto_execute_runs=True, run_recovery_on_startup=False),
        registry=registry,
        store=workflow_store,
        policy_client=_AllowAllPolicyPort(),
        expense_store=InMemoryExpenseStore(default_seed_claims()),
        model_adapter=_DownAdapter(),
        readiness_checker=lambda: (True, True),
        incident_store=incident_store,
        breaker_registry=breakers,
        telemetry=StructuredTelemetryLogger(
            service_name="gar-p04-unit",
            build_version="0.10.0-p04",
            logger=logging.getLogger("gar.unit.p04"),
        ),
    )

    with TestClient(app) as client:
        r1 = client.post(
            "/v1/runs",
            headers={"X-GAR-Dev-Principal": "emp_101", "Idempotency-Key": "p04-m1"},
            json={"agent_profile_id": "expense_reader", "task": "Read claims"},
        )
        assert r1.status_code == 201
        assert r1.json()["state"] == "FAILED"

        r2 = client.post(
            "/v1/runs",
            headers={"X-GAR-Dev-Principal": "emp_101", "Idempotency-Key": "p04-m2"},
            json={"agent_profile_id": "expense_reader", "task": "Read claims 2"},
        )
        assert r2.status_code == 201
        assert breakers.get_status("model_primary").state == BreakerState.OPEN

        r3 = client.post(
            "/v1/runs",
            headers={"X-GAR-Dev-Principal": "emp_101", "Idempotency-Key": "p04-m3"},
            json={"agent_profile_id": "expense_reader", "task": "Blocked by open breaker"},
        )
        assert r3.status_code == 201
        assert r3.json()["state"] == "FAILED"
        events = client.get(
            f"/v1/runs/{r3.json()['run_id']}/events",
            headers={"X-GAR-Dev-Principal": "emp_101"},
        ).json()["events"]
        assert any(e["event_type"] == "MODEL_BREAKER_OPEN_HALTED" for e in events)


def test_incident_dedup_dry_run_suspension_idempotency_and_unknown_closure_guard() -> None:
    registry = InMemoryAgentRegistry(build_temporary_seed_profiles())
    workflow_store = _P04WorkflowStore()
    for p in list_fixture_principals():
        workflow_store.upsert_principal(p)
    incident_store = InMemoryIncidentAndResilienceRepository()
    breakers = CircuitBreakerRegistry(store=incident_store)
    telemetry_store = InMemoryTelemetryRepository()
    app = create_app(
        _UnitSettings(build_version="0.10.0-p04", auto_execute_runs=True, run_recovery_on_startup=False),
        registry=registry,
        store=workflow_store,
        policy_client=_AllowAllPolicyPort(),
        expense_store=InMemoryExpenseStore(default_seed_claims()),
        model_adapter=ScriptedModelAdapter(),
        readiness_checker=lambda: (True, True),
        incident_store=incident_store,
        breaker_registry=breakers,
        telemetry_store=telemetry_store,
    )

    now = datetime.now(timezone.utc)
    # Seed one OUTCOME_UNKNOWN action linked to a run to test closure protection
    run_unk = Run(
        run_id="run_p04_unk",
        principal_id="emp_101",
        tenant_id="tenant_demo",
        agent_profile_id="expense_assistant",
        agent_profile_version=1,
        policy_version="demo-policy-1",
        build_version="0.10.0-p04",
        task_summary="Ambiguous timeout test",
        budget=registry.get_profile("expense_assistant", version=1).budget,  # type: ignore[union-attr]
        created_at=now,
        updated_at=now,
        correlation_id="corr_p04_unk",
        state=RunState.RUNNING,
    )
    workflow_store.save_run(run_unk)
    act_unk = Action(
        action_id="act_p04_unk",
        run_id="run_p04_unk",
        canonical_action=CanonicalAction(
            tool="expense.create_draft",
            target={"owner_id": "emp_101"},
            arguments={"amount_minor": 1000, "currency": "INR", "merchant": "Test", "receipt_ref": "r1"},
        ),
        action_digest="b" * 64,
        idempotency_key="idem_act_unk",
        created_at=now,
        updated_at=now,
        state=ActionState.OUTCOME_UNKNOWN,
        attempt_count=1,
    )
    workflow_store.save_action(act_unk)

    with TestClient(app) as client:
        # Requester is forbidden from incident and resilience endpoints
        assert client.get("/v1/incidents", headers={"X-GAR-Dev-Principal": "emp_101"}).status_code == 403
        assert client.get("/v1/resilience/breakers", headers={"X-GAR-Dev-Principal": "emp_101"}).status_code == 403

        # Duplicate dedup_key correlates into 1 incident with signal_count=2
        c1 = client.post(
            "/v1/incidents",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "trigger_type": "OUTCOME_UNKNOWN_SPIKE",
                "title": "Ambiguous draft creation write",
                "severity": "HIGH",
                "severity_rationale": "Write timed out leaving OUTCOME_UNKNOWN state.",
                "dedup_key": "unk-spike-01",
                "affected_profile_ids": ["expense_assistant"],
                "affected_run_ids": ["run_p04_unk"],
                "affected_action_ids": ["act_p04_unk"],
                "evidence_refs": ["action:act_p04_unk"],
            },
        )
        assert c1.status_code == 201
        assert c1.json()["created"] is True
        inc_id = c1.json()["incident"]["incident_id"]

        c2 = client.post(
            "/v1/incidents",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "trigger_type": "OUTCOME_UNKNOWN_SPIKE",
                "title": "Ambiguous draft creation write",
                "severity": "CRITICAL",
                "severity_rationale": "Repeated timeout signal.",
                "dedup_key": "unk-spike-01",
                "evidence_refs": ["audit:evt_2"],
            },
        )
        assert c2.status_code == 201
        assert c2.json()["created"] is False
        assert c2.json()["incident"]["incident_id"] == inc_id
        assert c2.json()["incident"]["signal_count"] == 2
        assert c2.json()["incident"]["severity"] == "CRITICAL"

        # Dry-run containment leaves state DETECTED
        dry = client.post(
            f"/v1/incidents/{inc_id}/contain",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "action": "SUSPEND_PROFILE",
                "target_id": "expense_assistant",
                "reason": "Preview suspension",
                "dry_run": True,
            },
        )
        assert dry.status_code == 200
        assert dry.json()["dry_run"] is True
        assert dry.json()["applied"] is False
        assert dry.json()["incident"]["state"] == IncidentState.DETECTED.value

        # Idempotent real containment suspends expense_assistant cleanly
        con1 = client.post(
            f"/v1/incidents/{inc_id}/contain",
            headers={"X-GAR-Dev-Principal": "ops_001", "Idempotency-Key": "contain-key-1"},
            json={
                "action": "SUSPEND_PROFILE",
                "target_id": "expense_assistant",
                "reason": "Pause new runs during ambiguous write investigation",
                "dry_run": False,
            },
        )
        assert con1.status_code == 200
        assert con1.json()["applied"] is True
        assert con1.json()["incident"]["state"] == "CONTAINED"

        con_replay = client.post(
            f"/v1/incidents/{inc_id}/contain",
            headers={"X-GAR-Dev-Principal": "ops_001", "Idempotency-Key": "contain-key-1"},
            json={
                "action": "SUSPEND_PROFILE",
                "target_id": "expense_assistant",
                "reason": "Pause new runs during ambiguous write investigation",
                "dry_run": False,
            },
        )
        assert con_replay.status_code == 200
        assert con_replay.json()["replayed"] is True

        # New run for suspended profile fails closed (AGENT_PROFILE_DISABLED)
        blocked_run = client.post(
            "/v1/runs",
            headers={"X-GAR-Dev-Principal": "emp_101", "Idempotency-Key": "idem-susp-1"},
            json={"agent_profile_id": "expense_assistant", "task": "Attempt run while suspended"},
        )
        assert blocked_run.status_code == 403

        # Cannot resolve incident while linked action remains OUTCOME_UNKNOWN without resolution evidence
        res_blocked = client.post(
            f"/v1/incidents/{inc_id}/resolve",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "resolution_summary": "Trying to close prematurely.",
                "closure_reason": "Ignoring ambiguous action.",
                "evidence_refs": ["action:act_p04_unk"],
            },
        )
        assert res_blocked.status_code == 409

        # Once manual ActionResolution is recorded, incident closes cleanly with evidence
        workflow_store.record_manual_resolution_atomically(
            resolution=ActionResolution(
                resolution_id="res_p04_1",
                action_id="act_p04_unk",
                run_id="run_p04_unk",
                operator_id="ops_001",
                resolution=ManualResolutionOutcome.EFFECT_ABSENT,
                evidence_ref="manual-ledger-check-1",
                reason="Confirmed claim draft absent.",
                resolved_at=now,
                correlation_id="corr_p04_res",
            ),
            action=Action(
                action_id=act_unk.action_id,
                run_id=act_unk.run_id,
                canonical_action=act_unk.canonical_action,
                action_digest=act_unk.action_digest,
                idempotency_key=act_unk.idempotency_key,
                created_at=act_unk.created_at,
                updated_at=now,
                state=ActionState.FAILED,
                attempt_count=1,
            ),
            run=run_unk,
            event=AuditEvent(
                event_id="evt_res_p04",
                run_id="run_p04_unk",
                action_id="act_p04_unk",
                event_type="MANUAL_RESOLUTION",
                actor_type="principal",
                actor_id="ops_001",
                timestamp=now,
                correlation_id="corr_p04_res",
                build_version="0.10.0-p04",
                registry_version=1,
                policy_version="demo-policy-1",
                details={},
            ),
        )
        res_ok = client.post(
            f"/v1/incidents/{inc_id}/resolve",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "resolution_summary": "Verified draft absent via downstream ledger.",
                "closure_reason": "Manual resolution recorded cleanly.",
                "evidence_refs": ["resolution:res_p04_1"],
            },
        )
        assert res_ok.status_code == 200
        assert res_ok.json()["state"] == "RESOLVED"

    # Detection rules unit sanity check
    cands = evaluate_detection_rules(
        breakers=breakers.list_statuses(),
        telemetry_summary={"latency_sample_count": 6, "p95_latency_ms": 2500, "outcome_counts": {"LIMIT_REACHED": 3}},
        latest_eval_run=None,
        online_samples=[],
        inconclusive_actions=[],
    )
    triggers = {c.trigger_type.value for c in cands}
    assert "LATENCY_RELIABILITY_DEGRADATION" in triggers
    assert "COST_BUDGET_BREACH" in triggers
