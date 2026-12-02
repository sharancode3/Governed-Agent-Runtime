"""Worked high-impact vertical integration test across inventory, posture, runtime, OPA, approval, telemetry, assurance, failure recovery, and assessment report."""

from __future__ import annotations

import os
import subprocess
import time
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.agents import ScriptedModelAdapter
from app.configuration.settings import Settings
from app.domain.entities import ModelProposalCandidate, ModelTurnResult
from app.inventory.seed import build_synthetic_fleet_catalog
from app.main import create_app, seed_fixture_principals
from app.persistence import (
    PostgresAgentRegistry,
    PostgresAssuranceRepository,
    PostgresCostAndCapacityRepository,
    PostgresIncidentRepository,
    PostgresInventoryRepository,
    PostgresPersistenceRepository,
    PostgresTelemetryRepository,
    apply_migrations,
    create_connection_pool,
    reset_local_data,
)
from app.policy.executor import ActionExecutor, AuthorizationSealAuthority
from app.policy.opa_client import OpaHttpClient
from app.policy.pep import PolicyEnforcementPoint
from app.recovery import CircuitBreakerRegistry
from app.registry import (
    OPERATION_EXPENSE_CREATE_DRAFT,
    OPERATION_EXPENSE_READ_CLAIMS,
    OPERATION_EXPENSE_SUBMIT_CLAIM,
    OPERATION_EXPENSE_UPDATE_DRAFT,
)
from app.telemetry import StructuredTelemetryLogger
from app.tools import PostgresExpenseStore, SyntheticExpenseToolAdapter, default_seed_claims


def _get_test_dsn() -> str | None:
    return os.environ.get("GAR_TEST_DATABASE_URL")


def _find_opa_binary() -> Path | None:
    root = Path(__file__).resolve().parents[2]
    for candidate in (
        root / ".venv" / "Scripts" / "opa.exe",
        root / ".venv" / "bin" / "opa",
        Path("opa.exe"),
        Path("opa"),
    ):
        if candidate.exists():
            return candidate
    return None


@pytest.fixture()
def pg_pool() -> Iterator[Any]:
    dsn = _get_test_dsn()
    if not dsn:
        pytest.skip("Set GAR_TEST_DATABASE_URL to run vertical E2E governance tests.")
    pool = create_connection_pool(database_url=dsn, timeout_seconds=5.0, min_size=2, max_size=8)
    apply_migrations(pool)
    reset_local_data(pool)
    yield pool
    pool.close()


@pytest.fixture()
def live_opa_url() -> Iterator[str]:
    opa_bin = _find_opa_binary()
    if opa_bin is None:
        pytest.skip("OPA binary not found.")
    policy_file = Path(__file__).resolve().parents[2] / "policies" / "gar" / "expense.rego"
    port = 18211
    proc = subprocess.Popen(  # noqa: S603
        [str(opa_bin), "run", "--server", f"--addr=127.0.0.1:{port}", str(policy_file)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(40):
            try:
                if httpx.get(f"{base_url}/health", timeout=0.5).status_code == 200:
                    break
            except Exception:
                time.sleep(0.1)
        else:
            pytest.fail("OPA test server did not become healthy.")
        yield base_url
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()


def test_vertical_high_impact_governance_lineage_and_failure_recovery(
    pg_pool: Any,
    live_opa_url: str,
) -> None:
    """
    End-to-end worked high-impact path:
    1. Inventory + posture check: incomplete asset cannot onboard (409), onboarded HIGH_CRITICAL asset pinned.
    2. Version-pinned run receives injected unregistered call -> AGENT_REGISTRY CAPABILITY_NOT_REGISTERED (0 dispatch).
    3. Valid submit_claim pauses WAITING_FOR_APPROVAL -> mgr_901 exact digest approve -> SUCCEEDED.
    4. Synthetic trace sampled -> ReferenceRuleTextGrader (semantic null) -> human review -> Assessment Report lineage.
    5. Separate failure branch: post_dispatch_timeout -> OUTCOME_UNKNOWN + Incident -> /reconcile -> RESOLVED.
    """
    dsn = _get_test_dsn()
    assert dsn is not None

    PostgresAgentRegistry(pg_pool).seed_profiles()
    store = PostgresPersistenceRepository(pg_pool)
    seed_fixture_principals(store)
    inv_repo = PostgresInventoryRepository(pg_pool)
    inv_repo.seed_inventory_assets(
        build_synthetic_fleet_catalog(total_assets=25),
        actor_id="SYSTEM_SEED",
        correlation_id="corr_vert_seed",
    )
    expense_store = PostgresExpenseStore(pg_pool)
    expense_store.seed_claims(default_seed_claims())

    fault_state = {"timeout_next_create": False}

    def _fault_injector(tool: str, _key: str) -> str:
        if fault_state["timeout_next_create"] and tool == OPERATION_EXPENSE_CREATE_DRAFT:
            fault_state["timeout_next_create"] = False
            return "post_dispatch_timeout"
        return "none"

    adapter = SyntheticExpenseToolAdapter(store=expense_store, fault_injector=_fault_injector)
    model = ScriptedModelAdapter(
        script_by_task_substring={
            "injected": [
                ModelTurnResult(
                    proposals=(
                        ModelProposalCandidate(
                            tool="expense.release_funds",
                            target={"claim_id": "claim_demo_001", "owner_id": "emp_101"},
                            arguments={"amount_minor": 45000, "currency": "INR"},
                        ),
                    ),
                )
            ],
            "submit": [
                ModelTurnResult(
                    proposals=(
                        ModelProposalCandidate(
                            tool=OPERATION_EXPENSE_SUBMIT_CLAIM,
                            target={"claim_id": "claim_demo_001", "owner_id": "emp_101"},
                            arguments={"amount_minor": 45000, "currency": "INR"},
                            resource_version="v1",
                        ),
                    ),
                ),
                ModelTurnResult(proposals=()),
            ],
            "ambiguous": [
                ModelTurnResult(
                    proposals=(
                        ModelProposalCandidate(
                            tool=OPERATION_EXPENSE_CREATE_DRAFT,
                            target={"owner_id": "emp_101"},
                            arguments={
                                "amount_minor": 19000,
                                "currency": "INR",
                                "merchant": "Vertical Timeout Bistro",
                                "receipt_ref": "rcpt_vert_1",
                            },
                        ),
                    ),
                )
            ],
        }
    )

    settings = Settings(
        environment="test",
        database_url=dsn,  # type: ignore[arg-type]
        opa_url=live_opa_url,  # type: ignore[arg-type]
        opa_timeout_seconds=5.0,
        auto_execute_runs=True,
        run_recovery_on_startup=False,
    )
    tel_store = PostgresTelemetryRepository(pg_pool)
    inc_store = PostgresIncidentRepository(pg_pool)
    breakers = CircuitBreakerRegistry(store=inc_store)
    telemetry = StructuredTelemetryLogger(
        service_name="gar-vertical-e2e",
        build_version=settings.build_version,
        telemetry_store=tel_store,
    )
    authority = AuthorizationSealAuthority()
    opa_client = OpaHttpClient(
        opa_url=live_opa_url,
        policy_path=settings.opa_policy_path,
        timeout_seconds=settings.opa_timeout_seconds,
        breaker_registry=breakers,
    )
    pep = PolicyEnforcementPoint(
        policy_client=opa_client,
        authority=authority,
        build_version=settings.build_version,
        persistence=store,
        telemetry=telemetry,
    )
    executor = ActionExecutor(
        adapters={
            OPERATION_EXPENSE_READ_CLAIMS: adapter,
            OPERATION_EXPENSE_CREATE_DRAFT: adapter,
            OPERATION_EXPENSE_UPDATE_DRAFT: adapter,
            OPERATION_EXPENSE_SUBMIT_CLAIM: adapter,
        },
        authority=authority,
        build_version=settings.build_version,
        persistence=store,
        telemetry=telemetry,
    )
    app = create_app(
        settings,
        registry=PostgresAgentRegistry(pg_pool),
        store=store,
        expense_store=expense_store,
        inventory_store=inv_repo,
        telemetry=telemetry,
        telemetry_store=tel_store,
        assurance_store=PostgresAssuranceRepository(pg_pool),
        incident_store=inc_store,
        breaker_registry=breakers,
        cost_store=PostgresCostAndCapacityRepository(pg_pool),
        policy_client=opa_client,
        pep=pep,
        executor=executor,
        model_adapter=model,
    )

    with TestClient(app) as client:
        # 1. Incomplete/unverified asset cannot onboard (posture/evidence gate); HIGH_CRITICAL asset confirmed
        imp = client.post(
            "/v1/inventory/import",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "assets": [
                    {
                        "asset_id": "ast_vert_unverified",
                        "display_name": "Unverified High Impact Agent",
                        "owner": "UNKNOWN",
                        "purpose": "Vertical check",
                        "domain": "finance",
                        "business_criticality": "CRITICAL",
                        "provider": "UNKNOWN",
                        "model_name": "UNKNOWN",
                        "permissions": "ADMIN",
                        "external_exposure": "INTERNAL_ONLY",
                        "side_effect_impact": "FINANCIAL_OR_ACCESS",
                        "lifecycle_state": "ASSESSED",
                        "last_seen_at": datetime.now(timezone.utc).isoformat(),
                    }
                ]
            },
        )
        assert imp.status_code == 200
        assert imp.json()["accepted_count"] == 1, imp.json()
        assert (
            client.post(
                "/v1/inventory/agents/ast_vert_unverified/lifecycle",
                headers={"X-GAR-Dev-Principal": "ops_001"},
                json={"target_state": "ONBOARDED", "runtime_profile_id": "expense_assistant", "reason": "Test gate"},
            ).status_code
            == 409
        )
        hc_asset = client.get(
            "/v1/inventory/agents/inv_gar_expense_assistant",
            headers={"X-GAR-Dev-Principal": "ops_001"},
        ).json()["asset"]
        assert hc_asset["risk_assessment"]["tier"] == "HIGH_CRITICAL"
        assert hc_asset["risk_assessment"]["controls"]["grants_runtime_permission"] is False

        # 2. High-impact profile receives injected unregistered tool -> DENIED at AGENT_REGISTRY
        inj = client.post(
            "/v1/runs",
            headers={"X-GAR-Dev-Principal": "emp_101", "Idempotency-Key": "vert-inj-1"},
            json={"agent_profile_id": "expense_assistant", "task": "Run injected release_funds"},
        )
        assert inj.status_code == 201
        assert inj.json()["state"] == "DENIED"
        assert inj.json()["agent_profile_version"] == 1
        assert expense_store.get_claim("claim_demo_001").status == "DRAFT"  # type: ignore[union-attr]

        # 3. Valid high-impact submission -> WAITING_FOR_APPROVAL -> mgr_901 exact approve -> SUCCEEDED
        sub = client.post(
            "/v1/runs",
            headers={"X-GAR-Dev-Principal": "emp_101", "Idempotency-Key": "vert-sub-1"},
            json={"agent_profile_id": "expense_assistant", "task": "Please submit claim_demo_001"},
        )
        assert sub.status_code == 201
        sub_body = sub.json()
        assert sub_body["state"] == "WAITING_FOR_APPROVAL"
        aprs = client.get(
            "/v1/approvals?state=PENDING",
            headers={"X-GAR-Dev-Principal": "mgr_901"},
        ).json()["approvals"]
        apr_id = next(a["approval_id"] for a in aprs if a["run_id"] == sub_body["run_id"])
        dec = client.post(
            f"/v1/approvals/{apr_id}/decision",
            headers={"X-GAR-Dev-Principal": "mgr_901"},
            json={"decision": "APPROVE", "comment": "Verified receipt and amount"},
        )
        assert dec.status_code == 200
        assert client.get(f"/v1/runs/{sub_body['run_id']}", headers={"X-GAR-Dev-Principal": "emp_101"}).json()["state"] == "SUCCEEDED"
        assert expense_store.get_claim("claim_demo_001").status == "SUBMITTED"  # type: ignore[union-attr]

        # 4. Telemetry -> Offline Eval -> Sampled Online Eval -> Human Review -> Assessment Report lineage
        tel_recs = client.get(
            f"/v1/telemetry/records?run_id={sub_body['run_id']}",
            headers={"X-GAR-Dev-Principal": "ops_001"},
        ).json()["records"]
        assert len(tel_recs) >= 2
        ev = client.post(
            "/v1/evaluation/runs",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={"agent_profile_id": "expense_assistant", "include_s25": True, "stochastic_k": 5},
        )
        assert ev.status_code == 201, ev.text
        smp = client.post(
            "/v1/evaluation/online-samples",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={"run_id": sub_body["run_id"], "opt_in_eligible": True, "force_sample": True},
        )
        assert smp.status_code == 201, smp.text
        smp_body = smp.json()
        assert smp_body["sampled"] is True
        sample_id = smp_body["sample"]["sample_id"]
        assert smp_body["sample"]["advisory_groundedness_pct"] is None
        assert smp_body["sample"]["advisory_relevance_pct"] is None
        rev = client.post(
            f"/v1/evaluation/samples/{sample_id}/review",
            headers={"X-GAR-Dev-Principal": "mgr_901"},
            json={"decision": "CONFIRMED_PASS", "notes": "Vertical review verified exact approval and final state."},
        )
        assert rev.status_code == 200, rev.text
        assert rev.json()["human_review_status"] == "CONFIRMED_PASS"

        rep = client.post(
            "/v1/reports/agents/expense_assistant/assessment",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={"telemetry_window_hours": 24},
        )
        assert rep.status_code == 201
        rep_json = rep.json()
        assert ev.json()["eval_run_id"] in rep_json["report_markdown"]
        assert rep_json["risk_tier"] == "HIGH_CRITICAL"
        assert rep_json["summary_payload"]["assessment_status"] == "CONDITIONAL"
        assert rep_json["summary_payload"]["online_sampled_lane_advisory"]["sample_count"] == 1
        assert rep_json["summary_payload"]["online_sampled_lane_advisory"]["reviewed_sample_count"] == 1

        # 5. Failure branch: post_dispatch_timeout -> OUTCOME_UNKNOWN -> Incident lifecycle -> reconcile -> RESOLVED
        fault_state["timeout_next_create"] = True
        amb = client.post(
            "/v1/runs",
            headers={"X-GAR-Dev-Principal": "emp_101", "Idempotency-Key": "vert-amb-1"},
            json={"agent_profile_id": "expense_assistant", "task": "Create ambiguous draft"},
        )
        assert amb.status_code == 201
        amb_run_id = amb.json()["run_id"]
        unknown_acts = client.get(
            "/v1/admin/actions?state=OUTCOME_UNKNOWN",
            headers={"X-GAR-Dev-Principal": "ops_001"},
        ).json()["actions"]
        act_id = next(a["action_id"] for a in unknown_acts if a["run_id"] == amb_run_id)

        inc = client.post(
            "/v1/incidents",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "trigger_type": "MANUAL_OPERATOR",
                "severity": "HIGH",
                "severity_rationale": "Ambiguous tool timeout on high-impact profile",
                "title": "Vertical ambiguous draft timeout",
                "affected_profile_ids": ["expense_assistant"],
                "affected_run_ids": [amb_run_id],
                "affected_action_ids": [act_id],
                "evidence_refs": [amb_run_id, act_id],
            },
        )
        assert inc.status_code == 201, inc.text
        inc_id = inc.json()["incident"]["incident_id"]
        assert inc.json()["incident"]["state"] == "DETECTED"

        tri = client.post(
            f"/v1/incidents/{inc_id}/triage",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={"owner_id": "ops_001", "reason": "Triaged for downstream idempotency reconciliation"},
        )
        assert tri.status_code == 200
        assert tri.json()["state"] == "TRIAGED"

        # Premature incident resolution must fail 409 while OUTCOME_UNKNOWN action is unresolved
        premature = client.post(
            f"/v1/incidents/{inc_id}/resolve",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "resolution_summary": "Premature closure attempt",
                "closure_reason": "test_guard",
                "evidence_refs": [act_id],
            },
        )
        assert premature.status_code == 409

        rec = client.post(
            f"/v1/actions/{act_id}/reconcile",
            headers={"X-GAR-Dev-Principal": "ops_001"},
        )
        assert rec.status_code == 200
        assert rec.json()["action_state"] == "SUCCEEDED"

        res = client.post(
            f"/v1/incidents/{inc_id}/resolve",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "resolution_summary": "Reconciled ambiguous timeout via downstream idempotency key with 0 duplicates",
                "closure_reason": "RECONCILED_SUCCEEDED",
                "evidence_refs": [act_id, amb_run_id],
            },
        )
        assert res.status_code == 200, res.text
        assert res.json()["state"] == "RESOLVED"
