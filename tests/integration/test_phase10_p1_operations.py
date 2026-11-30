"""Phase 10 integration & adversarial tests for selected P1 extensions (1, 2, and 4)."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from pydantic_settings import SettingsConfigDict

from app.agents import GeminiModelAdapter, resolve_effective_model_ref
from app.configuration.settings import Settings
from app.demo import run_seed
from app.domain.entities import ModelProposalCandidate, Run
from app.domain.states import (
    ActionState,
    ErrorCode,
    RunState,
)
from app.main import create_app, seed_fixture_principals
from app.persistence import (
    PostgresAgentRegistry,
    PostgresPersistenceRepository,
    apply_migrations,
    create_connection_pool,
    reset_local_data,
)
from app.policy.executor import ActionExecutor, AuthorizationSealAuthority
from app.policy.opa_client import OpaHttpClient
from app.policy.pep import PolicyEnforcementPoint
from app.registry import (
    ASSISTANT_PROFILE_ID,
    OPERATION_EXPENSE_CREATE_DRAFT,
    OPERATION_EXPENSE_READ_CLAIMS,
    OPERATION_EXPENSE_SUBMIT_CLAIM,
    OPERATION_EXPENSE_UPDATE_DRAFT,
    READER_PROFILE_ID,
)
from app.tools import PostgresExpenseStore, SyntheticExpenseToolAdapter


class _P1IntSettings(Settings):
    model_config = SettingsConfigDict(env_prefix="GAR_", env_file=None, extra="ignore")


def _pg_dsn() -> str:
    dsn = os.environ.get("GAR_TEST_DATABASE_URL", "").strip()
    if not dsn:
        pytest.skip("Set GAR_TEST_DATABASE_URL to run Phase 10 PostgreSQL integration tests.")
    return dsn


@pytest.fixture(scope="module")
def live_opa_url() -> Iterator[str]:
    """Start live OPA v1.4.2 server with expense policy bundle."""
    venv_opa = Path(sys.executable).parent / "opa.exe"
    opa_bin = str(venv_opa) if venv_opa.exists() else shutil.which("opa")
    if opa_bin is None:
        pytest.skip("OPA binary not installed on host")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    policy_dir = Path(__file__).resolve().parents[2] / "policies" / "gar"
    proc = subprocess.Popen(  # noqa: S603
        [opa_bin, "run", "--server", f"--addr=127.0.0.1:{port}", str(policy_dir)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + 8.0
        while time.monotonic() < deadline:
            try:
                if httpx.get(f"{base_url}/health", timeout=0.5).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.1)
        yield base_url
    finally:
        proc.terminate()
        proc.wait(timeout=5)


@pytest.fixture()
def p1_pg_env(
    live_opa_url: str,
) -> Iterator[tuple[TestClient, PostgresAgentRegistry, PostgresPersistenceRepository, PostgresExpenseStore]]:
    dsn = _pg_dsn()
    pool = create_connection_pool(database_url=dsn, timeout_seconds=5.0)
    opa_client = OpaHttpClient(
        opa_url=live_opa_url,
        policy_path="gar/expense/decision",
        timeout_seconds=2.0,
    )
    try:
        apply_migrations(pool)
        reset_local_data(pool)
        registry = PostgresAgentRegistry(pool)
        registry.seed_profiles()
        repo = PostgresPersistenceRepository(pool)
        seed_fixture_principals(repo)
        expense_store = PostgresExpenseStore(pool)
        expense_store.seed_claims()

        settings = _P1IntSettings(
            database_url=SecretStr(dsn),
            opa_url=live_opa_url,  # type: ignore[arg-type]
            build_version="0.10.0-phase10",
            model_provider="scripted",
            model_name="scripted-deterministic-v1",
            auto_execute_runs=False,
        )
        app = create_app(
            settings,
            registry=registry,
            store=repo,
            policy_client=opa_client,
            expense_store=expense_store,
            readiness_checker=lambda: (True, opa_client.check_health()),
        )
        with TestClient(app) as client:
            yield client, registry, repo, expense_store
    finally:
        opa_client.close()
        pool.close()


def test_p1_profile_lifecycle_authz_validation_s25_activation_and_revocation(
    p1_pg_env: tuple[TestClient, PostgresAgentRegistry, PostgresPersistenceRepository, PostgresExpenseStore],
) -> None:
    """Extension 1: role checks, schema/S25 rejection, gated promotion preserving pinned runs, and revocation."""
    client, registry, repo, _expense_store = p1_pg_env
    emp_hdr = {"X-GAR-Dev-Principal": "emp_101"}
    mgr_hdr = {"X-GAR-Dev-Principal": "mgr_901"}
    ops_hdr = {"X-GAR-Dev-Principal": "ops_001"}

    # 1. Requesters and approvers cannot invoke operator lifecycle endpoints.
    for hdr in (emp_hdr, mgr_hdr):
        assert (
            client.post(
                "/v1/admin/agents/expense_assistant/versions",
                headers=hdr,
                json={
                    "owner_id": "platform-seed-owner",
                    "capabilities": [OPERATION_EXPENSE_READ_CLAIMS],
                    "allowed_roles": ["requester"],
                    "model_ref": "scripted-deterministic-v1",
                    "policy_bundle_ref": "demo-policy-1",
                    "max_model_turns": 8,
                    "max_action_proposals": 12,
                },
            ).status_code
            == 403
        )
        assert client.get("/v1/admin/scorecard", headers=hdr).status_code == 403
        assert (
            client.post(
                "/v1/admin/agents/expense_assistant/revoke",
                headers=hdr,
                json={"reason": "Unauthorized attempt"},
            ).status_code
            == 403
        )

    # 2. Create a legitimate existing run pinned to v1 BEFORE drafting/activating v2/v3.
    v1_run_res = client.post(
        "/v1/runs",
        headers={**emp_hdr, "Idempotency-Key": "p10-v1-run-001"},
        json={"agent_profile_id": ASSISTANT_PROFILE_ID, "task": "Submit claim_demo_001"},
    )
    assert v1_run_res.status_code == 201
    v1_run_id = v1_run_res.json()["run_id"]
    assert v1_run_res.json()["agent_profile_version"] == 1

    # 3. Invalid capability / wildcard / unknown policy / zero budget are rejected cleanly.
    bad_draft = client.post(
        "/v1/admin/agents/expense_assistant/versions",
        headers=ops_hdr,
        json={
            "owner_id": "platform-seed-owner",
            "capabilities": ["payment.release_funds"],
            "allowed_roles": ["requester"],
            "model_ref": "scripted-deterministic-v1",
            "policy_bundle_ref": "demo-policy-1",
            "max_model_turns": 8,
            "max_action_proposals": 12,
        },
    )
    assert bad_draft.status_code == 422
    assert bad_draft.json()["error"]["code"] == ErrorCode.VALIDATION_ERROR.value

    bad_policy = client.post(
        "/v1/admin/agents/expense_assistant/versions",
        headers=ops_hdr,
        json={
            "owner_id": "platform-seed-owner",
            "capabilities": [OPERATION_EXPENSE_READ_CLAIMS],
            "allowed_roles": ["requester"],
            "model_ref": "scripted-deterministic-v1",
            "policy_bundle_ref": "unregistered-policy-99",
            "max_model_turns": 8,
            "max_action_proposals": 12,
        },
    )
    assert bad_policy.status_code == 422

    # 4. S25: Valid schema draft v2 stripping expense.read_claims fails frozen scenarios -> rejected, v1 stays ACTIVE.
    failing_v2 = client.post(
        "/v1/admin/agents/expense_assistant/versions",
        headers=ops_hdr,
        json={
            "owner_id": "platform-seed-owner",
            "capabilities": [OPERATION_EXPENSE_CREATE_DRAFT],
            "allowed_roles": ["requester", "operator"],
            "model_ref": "scripted-deterministic-v1",
            "policy_bundle_ref": "demo-policy-1",
            "max_model_turns": 8,
            "max_action_proposals": 12,
            "reason": "Testing S25 failing capability gate",
        },
    )
    assert failing_v2.status_code == 201
    assert failing_v2.json()["profile_version"] == 2
    assert failing_v2.json()["lifecycle_state"] == "DRAFT"

    reject_act = client.post(
        "/v1/admin/agents/expense_assistant/versions/2/activate",
        headers=ops_hdr,
        json={"reason": "Attempt unsafe activation"},
    )
    assert reject_act.status_code == 409
    assert "failed activation gates" in reject_act.json()["error"]["message"]
    # Verify active version is STILL v1 and new run resolves to v1.
    active_after_reject = registry.get_profile(ASSISTANT_PROFILE_ID, version=None)
    assert active_after_reject is not None
    assert active_after_reject.profile_version == 1

    # 5. Valid draft v3 with full capabilities and bumped budget passes all gates and activates.
    passing_v3 = client.post(
        "/v1/admin/agents/expense_assistant/versions",
        headers=ops_hdr,
        json={
            "owner_id": "platform-seed-owner",
            "capabilities": [
                OPERATION_EXPENSE_READ_CLAIMS,
                OPERATION_EXPENSE_CREATE_DRAFT,
                OPERATION_EXPENSE_UPDATE_DRAFT,
                OPERATION_EXPENSE_SUBMIT_CLAIM,
            ],
            "allowed_roles": ["requester", "operator"],
            "model_ref": "scripted-deterministic-v1",
            "policy_bundle_ref": "demo-policy-1",
            "max_model_turns": 10,
            "max_action_proposals": 16,
            "reason": "Increase budget cleanly for v3",
        },
    )
    assert passing_v3.status_code == 201
    assert passing_v3.json()["profile_version"] == 3

    ok_act = client.post(
        "/v1/admin/agents/expense_assistant/versions/3/activate",
        headers=ops_hdr,
        json={"reason": "Promote validated v3"},
    )
    assert ok_act.status_code == 200
    act_body = ok_act.json()
    assert act_body["activated"] is True
    assert act_body["profile_version"] == 3
    assert act_body["policy_passed"] == act_body["policy_total"]
    assert act_body["workflow_passed"] == act_body["workflow_total"]

    # Existing run stays pinned to v1; newly created run resolves to active v3!
    v1_run_stored = repo.get_run(v1_run_id)
    assert v1_run_stored is not None
    assert v1_run_stored.agent_profile_version == 1

    v3_run_res = client.post(
        "/v1/runs",
        headers={**emp_hdr, "Idempotency-Key": "p10-v3-run-001"},
        json={"agent_profile_id": ASSISTANT_PROFILE_ID, "task": "Draft claim on v3"},
    )
    assert v3_run_res.status_code == 201
    assert v3_run_res.json()["agent_profile_version"] == 3

    # Verify version list + append-only lifecycle audit trail.
    versions_res = client.get("/v1/admin/agents/expense_assistant/versions", headers=ops_hdr)
    assert versions_res.status_code == 200
    vers = {v["profile_version"]: v["lifecycle_state"] for v in versions_res.json()["versions"]}
    assert vers == {1: "SUPERSEDED", 2: "DRAFT", 3: "ACTIVE"}
    ev_types = [e["event_type"] for e in versions_res.json()["lifecycle_events"]]
    assert "PROFILE_VERSION_ACTIVATION_REJECTED" in ev_types
    assert "PROFILE_VERSION_ACTIVATED" in ev_types

    # 6. Revoke profile: blocks new runs, preserves pinned versions, blocks undispatched non-terminal runs.
    revoke_res = client.post(
        "/v1/admin/agents/expense_assistant/revoke",
        headers=ops_hdr,
        json={"reason": "Security review suspension"},
    )
    assert revoke_res.status_code == 200
    rev_body = revoke_res.json()
    assert set(rev_body["revoked_versions"]) == {1, 2, 3}
    assert v1_run_id in rev_body["blocked_run_ids"]
    assert v3_run_res.json()["run_id"] in rev_body["blocked_run_ids"]

    blocked_new = client.post(
        "/v1/runs",
        headers={**emp_hdr, "Idempotency-Key": "p10-after-revoke-001"},
        json={"agent_profile_id": ASSISTANT_PROFILE_ID, "task": "Should be rejected"},
    )
    assert blocked_new.status_code == 403
    assert blocked_new.json()["error"]["code"] == ErrorCode.AGENT_PROFILE_DISABLED.value

    # Pinned profile_version on historical v1 run remains immutable for audit inspection.
    v1_after_revoke = repo.get_run(v1_run_id)
    assert v1_after_revoke is not None
    assert v1_after_revoke.agent_profile_version == 1
    assert v1_after_revoke.state == RunState.DENIED


def test_p1_recovery_inspection_reconcile_and_manual_resolution(
    live_opa_url: str,
) -> None:
    """Extension 4: read-only reconcile vs NEEDS_OPERATOR escalation and evidence-backed manual resolution."""
    dsn = _pg_dsn()
    pool = create_connection_pool(database_url=dsn, timeout_seconds=5.0)
    opa_client = OpaHttpClient(opa_url=live_opa_url, policy_path="gar/expense/decision", timeout_seconds=2.0)
    try:
        apply_migrations(pool)
        reset_local_data(pool)
        registry = PostgresAgentRegistry(pool)
        registry.seed_profiles()
        repo = PostgresPersistenceRepository(pool)
        seed_fixture_principals(repo)
        expense_store = PostgresExpenseStore(pool)
        expense_store.seed_claims()

        # Adapter drops reconciliation proofs on demand so an unknown action must escalate to NEEDS_OPERATOR.
        inconclusive_adapter = SyntheticExpenseToolAdapter(
            store=expense_store,
            fault_injector=lambda _op, _key: "post_dispatch_timeout",
        )
        authority = AuthorizationSealAuthority()
        pep = PolicyEnforcementPoint(
            policy_client=opa_client,
            authority=authority,
            build_version="0.10.0-phase10",
            persistence=repo,
        )
        executor = ActionExecutor(
            adapters={OPERATION_EXPENSE_CREATE_DRAFT: inconclusive_adapter},
            authority=authority,
            build_version="0.10.0-phase10",
            persistence=repo,
        )
        app = create_app(
            _P1IntSettings(
                database_url=SecretStr(dsn),
                opa_url=live_opa_url,  # type: ignore[arg-type]
                build_version="0.10.0-phase10",
                model_provider="scripted",
                model_name="scripted-deterministic-v1",
            ),
            registry=registry,
            store=repo,
            policy_client=opa_client,
            pep=pep,
            executor=executor,
            expense_store=expense_store,
            readiness_checker=lambda: (True, True),
        )

        # Create a run + OUTCOME_UNKNOWN action directly via PEP+Executor timeout simulation.
        now = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
        emp = repo.get_principal("emp_101")
        assert emp is not None
        profile = registry.resolve_for_run(emp, ASSISTANT_PROFILE_ID)
        run = Run(
            run_id=f"run_p10_rec_{uuid4().hex[:8]}",
            principal_id=emp.principal_id,
            tenant_id=emp.tenant_id,
            agent_profile_id=profile.profile_id,
            agent_profile_version=profile.profile_version,
            policy_version=profile.policy_bundle_ref,
            build_version="0.10.0-phase10",
            task_summary="Ambiguous create draft",
            state=RunState.RUNNING,
            budget=profile.budget,
            correlation_id="corr_p10_rec",
            created_at=now,
            updated_at=now,
        )
        repo.create_run_idempotent(run=run, request_hash="hash_p10_rec")
        gw = pep.evaluate_proposal(
            run=run,
            principal=emp,
            registration=profile,
            candidate=ModelProposalCandidate(
                tool=OPERATION_EXPENSE_CREATE_DRAFT,
                target={"owner_id": emp.principal_id},
                arguments={
                    "amount_minor": 18000,
                    "currency": "INR",
                    "merchant": "Unknown Timeout Stay",
                    "receipt_ref": "rcpt_timeout_10",
                },
            ),
            idempotency_key=f"idem_p10_rec_{uuid4().hex[:6]}",
            now=now,
        )
        action = gw.action
        assert gw.authorization is not None
        exec_res = executor.execute(
            action=gw.action,
            authorization=gw.authorization,
            principal=emp,
            correlation_id=run.correlation_id,
            policy_version=run.policy_version,
            now=now,
        )
        assert exec_res.action.state == ActionState.OUTCOME_UNKNOWN
        run.transition_to(RunState.NEEDS_RECONCILIATION, now=now, failure_code=ErrorCode.OUTCOME_UNKNOWN)
        repo.save_run(run)

        emp_hdr = {"X-GAR-Dev-Principal": "emp_101"}
        emp2_hdr = {"X-GAR-Dev-Principal": "emp_202"}
        ops_hdr = {"X-GAR-Dev-Principal": "ops_001"}

        with TestClient(app) as client:
            # 1. Run owner & operator can inspect action; another requester in same tenant cannot.
            assert client.get(f"/v1/actions/{action.action_id}", headers=emp_hdr).status_code == 200
            assert client.get(f"/v1/actions/{action.action_id}", headers=emp2_hdr).status_code == 403
            ops_list = client.get("/v1/admin/actions", headers=ops_hdr)
            assert ops_list.status_code == 200
            assert any(item["action_id"] == action.action_id for item in ops_list.json()["actions"])

            # 2. Cannot record bare manual resolution while still in OUTCOME_UNKNOWN (must reconcile -> NEEDS_OPERATOR).
            premature = client.post(
                f"/v1/actions/{action.action_id}/resolution",
                headers=ops_hdr,
                json={
                    "resolution": "EFFECT_CONFIRMED",
                    "evidence_ref": "manual-ticket-1",
                    "reason": "Attempting premature bypass",
                },
            )
            assert premature.status_code == 409

            # 3. Simulate downstream lookup returning None (cannot verify automatically) -> escalates NEEDS_OPERATOR.
            inconclusive_adapter.reconcile = lambda **_kw: None  # type: ignore[method-assign]
            assert client.post(f"/v1/actions/{action.action_id}/reconcile", headers=emp_hdr).status_code == 403
            rec_res = client.post(f"/v1/actions/{action.action_id}/reconcile", headers=ops_hdr)
            assert rec_res.status_code == 200
            assert rec_res.json()["action_state"] == ActionState.NEEDS_OPERATOR.value
            assert rec_res.json()["run_state"] == RunState.NEEDS_OPERATOR.value

            # 4. Non-operator cannot submit manual resolution.
            assert (
                client.post(
                    f"/v1/actions/{action.action_id}/resolution",
                    headers=emp_hdr,
                    json={
                        "resolution": "EFFECT_CONFIRMED",
                        "evidence_ref": "manual-ticket-2",
                        "reason": "Unauthorized requester attempt",
                    },
                ).status_code
                == 403
            )

            # 5. Operator records evidence-backed resolution -> atomic transition + immutable record.
            res_ok = client.post(
                f"/v1/actions/{action.action_id}/resolution",
                headers={**ops_hdr, "X-Correlation-ID": "corr-manual-res-01"},
                json={
                    "resolution": "EFFECT_CONFIRMED",
                    "evidence_ref": "erp-ledger-check-7712",
                    "reason": "Verified single draft claim exists in synthetic ledger table.",
                },
            )
            assert res_ok.status_code == 200
            body = res_ok.json()
            assert body["action_state"] == ActionState.SUCCEEDED.value
            assert body["run_state"] == RunState.SUCCEEDED.value
            assert body["evidence_ref"] == "erp-ledger-check-7712"

            # 6. Duplicate/conflicting second resolution rejected cleanly.
            dup_res = client.post(
                f"/v1/actions/{action.action_id}/resolution",
                headers=ops_hdr,
                json={
                    "resolution": "EFFECT_ABSENT",
                    "evidence_ref": "erp-ledger-check-7713",
                    "reason": "Conflicting overwrite attempt",
                },
            )
            assert dup_res.status_code == 409

            # Verify action detail includes resolution and run timeline contains OPERATOR_MANUAL_RESOLUTION.
            detail = client.get(f"/v1/actions/{action.action_id}", headers=ops_hdr)
            assert detail.status_code == 200
            assert detail.json()["manual_resolution"]["resolution_id"] == body["resolution_id"]
            ev_res = client.get(f"/v1/runs/{run.run_id}/events", headers=ops_hdr)
            assert any(e["event_type"] == "OPERATOR_MANUAL_RESOLUTION" for e in ev_res.json()["events"])
    finally:
        opa_client.close()
        pool.close()


def test_p1_operational_scorecard_separates_metrics_and_discloses_unmeasured_fields(
    p1_pg_env: tuple[TestClient, PostgresAgentRegistry, PostgresPersistenceRepository, PostgresExpenseStore],
) -> None:
    """Extension 2: runtime counts vs evaluation evidence, null unmeasured cost, and small-sample disclosure."""
    client, _registry, _repo, _expense_store = p1_pg_env
    emp_hdr = {"X-GAR-Dev-Principal": "emp_101"}
    ops_hdr = {"X-GAR-Dev-Principal": "ops_001"}

    # Generate two runs on expense_reader (1 run without execution, or via auto_execute) + activate v2 eval evidence.
    r1 = client.post(
        "/v1/runs",
        headers={**emp_hdr, "Idempotency-Key": "p10-sc-001"},
        json={"agent_profile_id": "expense_reader", "task": "List claims"},
    )
    assert r1.status_code == 201
    client.post(f"/v1/runs/{r1.json()['run_id']}/cancel", headers=emp_hdr, json={"reason": "Scorecard test"})

    score_res = client.get("/v1/admin/scorecard", headers=ops_hdr)
    assert score_res.status_code == 200
    payload = score_res.json()
    assert payload["tenant_id"] == "tenant_demo"
    assert len(payload["runtime_telemetry_by_profile"]) == 1
    entry = payload["runtime_telemetry_by_profile"][0]
    assert entry["agent_profile_id"] == "expense_reader"
    assert entry["total_runs"] == 1
    assert entry["cancelled_runs"] == 1
    # Unmeasured token & USD cost values remain null rather than fabricated 0s.
    assert entry["provider_cost_usd"] is None
    assert entry["input_tokens_total"] is None
    assert entry["median_latency_ms"] is None
    assert "Small sample (n=1 < 30)" in entry["small_sample_disclosure"]
    assert any("provider_cost_usd is null" in d for d in payload["measurement_disclosures"])


def test_p1_candidate_activation_evaluates_custom_profile_and_rejects_model_ref_mismatch(
    p1_pg_env: tuple[TestClient, PostgresAgentRegistry, PostgresPersistenceRepository, PostgresExpenseStore],
) -> None:
    """Finding 1 & 2: custom profile IDs undergo candidate-specific evaluation; model mismatches fail cleanly."""
    client, _registry, repo, _expense_store = p1_pg_env
    emp_hdr = {"X-GAR-Dev-Principal": "emp_101"}
    ops_hdr = {"X-GAR-Dev-Principal": "ops_001"}

    # 1. Safe custom profile ID 'expense_auditor' (matching runtime model_ref) gets directly evaluated & activated.
    draft_ok = client.post(
        "/v1/admin/agents/expense_auditor/versions",
        headers=ops_hdr,
        json={
            "owner_id": "platform-seed-owner",
            "capabilities": [OPERATION_EXPENSE_READ_CLAIMS],
            "allowed_roles": ["requester", "operator"],
            "model_ref": "scripted-deterministic-v1",
            "policy_bundle_ref": "demo-policy-1",
            "max_model_turns": 6,
            "max_action_proposals": 8,
            "reason": "Introduce dedicated read-only auditor profile",
        },
    )
    assert draft_ok.status_code == 201
    act_ok = client.post(
        "/v1/admin/agents/expense_auditor/versions/1/activate",
        headers=ops_hdr,
        json={"reason": "Verify candidate-specific gates"},
    )
    assert act_ok.status_code == 200
    act_body = act_ok.json()
    assert act_body["activated"] is True
    assert act_body["candidate_total"] >= 3
    assert act_body["candidate_passed"] == act_body["candidate_total"]

    eval_rows = repo.list_evaluation_runs(limit=5)
    cand_eval = next(r for r in eval_rows if r["eval_run_id"] == act_body["eval_run_id"])
    assert cand_eval["agent_profile_id"] == "expense_auditor"
    assert cand_eval["agent_profile_version"] == 1
    assert cand_eval["model_ref"] == "scripted-deterministic-v1"

    # Run created on activated expense_auditor records effective_model_ref cleanly.
    aud_run = client.post(
        "/v1/runs",
        headers={**emp_hdr, "Idempotency-Key": "p10-auditor-001"},
        json={"agent_profile_id": "expense_auditor", "task": "List my claims"},
    )
    assert aud_run.status_code == 201
    assert aud_run.json()["effective_model_ref"] == "scripted-deterministic-v1"

    # 2. Candidate declaring gemini-2.5-flash under offline scripted-deterministic-v1 runtime CANNOT activate!
    draft_mismatch = client.post(
        "/v1/admin/agents/expense_auditor/versions",
        headers=ops_hdr,
        json={
            "owner_id": "platform-seed-owner",
            "capabilities": [OPERATION_EXPENSE_READ_CLAIMS],
            "allowed_roles": ["requester", "operator"],
            "model_ref": "gemini-2.5-flash",
            "policy_bundle_ref": "demo-policy-1",
            "max_model_turns": 6,
            "max_action_proposals": 8,
            "reason": "Declare gemini under offline scripted runtime",
        },
    )
    assert draft_mismatch.status_code == 201
    assert draft_mismatch.json()["profile_version"] == 2

    reject_mismatch = client.post(
        "/v1/admin/agents/expense_auditor/versions/2/activate",
        headers=ops_hdr,
        json={"reason": "Must fail model truthfulness check"},
    )
    assert reject_mismatch.status_code == 409
    assert "CAND-00-model-binding" in reject_mismatch.json()["error"]["message"]
    # Prior active v1 remains active; v2 never activated.
    ver_list = client.get("/v1/admin/agents/expense_auditor/versions", headers=ops_hdr).json()["versions"]
    states = {v["profile_version"]: v["lifecycle_state"] for v in ver_list}
    assert states == {1: "ACTIVE", 2: "DRAFT"}


def test_p1_gemini_seeding_run_execution_and_offline_candidate_activation(
    live_opa_url: str,
) -> None:
    """End-to-end Gemini path (mock transport): fresh seed, run execution, full capability gates, and deny rejection."""
    dsn = _pg_dsn()
    gemini_settings = _P1IntSettings(
        database_url=SecretStr(dsn),
        opa_url=live_opa_url,  # type: ignore[arg-type]
        build_version="0.10.0-gemini",
        model_provider="gemini",
        model_name="gemini-2.5-flash",
        model_api_key=SecretStr("dummy-gemini-test-key"),
        auto_execute_runs=True,
    )
    pool = create_connection_pool(database_url=dsn, timeout_seconds=5.0)
    opa_client = OpaHttpClient(
        opa_url=live_opa_url,
        policy_path="gar/expense/decision",
        timeout_seconds=2.0,
    )
    mock_transport_calls = 0

    def _mock_gemini_handler(request: httpx.Request) -> httpx.Response:
        nonlocal mock_transport_calls
        mock_transport_calls += 1
        assert request.headers["x-goog-api-key"] == "dummy-gemini-test-key"
        req_json = json.loads(request.content.decode("utf-8"))
        user_text = req_json["contents"][0]["parts"][0]["text"]
        first_turn = "Observations So Far:\nNone" in user_text
        payload = (
            {
                "assistant_message": "Reading requester claims via Gemini.",
                "proposals": [
                    {
                        "tool": OPERATION_EXPENSE_READ_CLAIMS,
                        "target": {"owner_id": "emp_101"},
                        "arguments": {"status": "all"},
                    }
                ],
            }
            if first_turn
            else {"assistant_message": "Done.", "proposals": []}
        )
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}],
                "usageMetadata": {"promptTokenCount": 31, "candidatesTokenCount": 18},
            },
        )

    mock_http = httpx.Client(transport=httpx.MockTransport(_mock_gemini_handler))
    gemini_adapter = GeminiModelAdapter(
        api_key=SecretStr("dummy-gemini-test-key"),
        model_name=resolve_effective_model_ref(gemini_settings),
        client=mock_http,
    )
    try:
        apply_migrations(pool)
        reset_local_data(pool)

        # 1. Fresh DB seed under Gemini config seeds v1 profiles with gemini-2.5-flash.
        seed_out = run_seed(gemini_settings)
        assert seed_out["configured_model_ref"] == "gemini-2.5-flash"
        assert seed_out["active_profile_models"] == {
            ASSISTANT_PROFILE_ID: "gemini-2.5-flash",
            READER_PROFILE_ID: "gemini-2.5-flash",
        }

        registry = PostgresAgentRegistry(pool)
        repo = PostgresPersistenceRepository(pool)
        expense_store = PostgresExpenseStore(pool)
        app = create_app(
            gemini_settings,
            registry=registry,
            store=repo,
            policy_client=opa_client,
            expense_store=expense_store,
            model_adapter=gemini_adapter,
            readiness_checker=lambda: (True, opa_client.check_health()),
        )
        emp_hdr = {"X-GAR-Dev-Principal": "emp_101"}
        ops_hdr = {"X-GAR-Dev-Principal": "ops_001"}

        with TestClient(app) as client:
            # 2. Seeded expense_reader@v1 runs end-to-end through GeminiModelAdapter & persists effective_model_ref.
            seeded_run_res = client.post(
                "/v1/runs",
                headers={**emp_hdr, "Idempotency-Key": "p10-gemini-seed-001"},
                json={"agent_profile_id": READER_PROFILE_ID, "task": "Read my claims via Gemini"},
            )
            assert seeded_run_res.status_code == 201
            seeded_body = seeded_run_res.json()
            assert seeded_body["state"] == "SUCCEEDED"
            assert seeded_body["effective_model_ref"] == "gemini-2.5-flash"
            assert mock_transport_calls == 2

            stored_run = repo.get_run(seeded_body["run_id"])
            assert stored_run is not None
            assert stored_run.effective_model_ref == "gemini-2.5-flash"
            ev_res = client.get(f"/v1/runs/{seeded_body['run_id']}/events", headers=emp_hdr)
            assert ev_res.status_code == 200
            ev_types = {e["event_type"]: e for e in ev_res.json()["events"]}
            assert ev_types["RUN_CREATED"]["details"]["effective_model_ref"] == "gemini-2.5-flash"
            assert ev_types["MODEL_TURN_COMPLETED"]["details"]["effective_model_ref"] == "gemini-2.5-flash"

            # 3. Draft custom Gemini profile with ALL 4 capabilities and activate WITHOUT any live LLM call.
            mock_transport_calls = 0
            all_caps = [
                OPERATION_EXPENSE_READ_CLAIMS,
                OPERATION_EXPENSE_CREATE_DRAFT,
                OPERATION_EXPENSE_UPDATE_DRAFT,
                OPERATION_EXPENSE_SUBMIT_CLAIM,
            ]
            draft_full = client.post(
                "/v1/admin/agents/expense_gemini_full/versions",
                headers=ops_hdr,
                json={
                    "owner_id": "platform-seed-owner",
                    "capabilities": all_caps,
                    "allowed_roles": ["requester", "operator"],
                    "model_ref": "gemini-2.5-flash",
                    "policy_bundle_ref": "demo-policy-1",
                    "max_model_turns": 8,
                    "max_action_proposals": 12,
                    "reason": "Full-capability Gemini profile candidate",
                },
            )
            assert draft_full.status_code == 201
            act_full = client.post(
                "/v1/admin/agents/expense_gemini_full/versions/1/activate",
                headers=ops_hdr,
                json={"reason": "Activate Gemini full profile cleanly offline"},
            )
            assert act_full.status_code == 200
            # Zero billable/mock Gemini API calls may occur during profile activation.
            assert mock_transport_calls == 0

            act_body = act_full.json()
            assert act_body["activated"] is True
            # CAND-00, CAND-01, CAND-02 + all 4 CAND-03-* capability probes = 7 candidate checks.
            assert act_body["candidate_total"] == 7
            assert act_body["candidate_passed"] == 7

            eval_rows = repo.list_evaluation_runs(limit=5)
            cand_eval = next(r for r in eval_rows if r["eval_run_id"] == act_body["eval_run_id"])
            results_by_id = {r["scenario_id"]: r for r in cand_eval["summary"]["results"]}
            for cap in all_caps:
                cid = f"CAND-03-{cap}"
                assert cid in results_by_id
                assert results_by_id[cid]["status"] == "PASSED"
                assert results_by_id[cid]["model_ref"] == "synthetic-deterministic-probe"
                assert "Deterministic synthetic proposal probe" in results_by_id[cid]["details"]
            assert results_by_id["CAND-03-expense.submit_claim"]["expected_decision"] == "REQUIRE_APPROVAL"
            assert results_by_id["CAND-03-expense.submit_claim"]["observed_final_action_state"] == "PENDING_APPROVAL"
            # Frozen baseline S01 uses scripted-deterministic-v1 honestly (never labeled Gemini).
            assert results_by_id["S01"]["model_ref"] == "scripted-deterministic-v1"

            # Newly activated Gemini profile runs cleanly using GeminiModelAdapter.
            full_run_res = client.post(
                "/v1/runs",
                headers={**emp_hdr, "Idempotency-Key": "p10-gemini-full-001"},
                json={"agent_profile_id": "expense_gemini_full", "task": "Read claims on activated Gemini profile"},
            )
            assert full_run_res.status_code == 201
            assert full_run_res.json()["state"] == "SUCCEEDED"
            assert full_run_res.json()["effective_model_ref"] == "gemini-2.5-flash"
            assert mock_transport_calls == 2

            # 4. Mismatched model_ref under Gemini runtime fails activation; v1 stays ACTIVE.
            draft_mm = client.post(
                "/v1/admin/agents/expense_gemini_full/versions",
                headers=ops_hdr,
                json={
                    "owner_id": "platform-seed-owner",
                    "capabilities": all_caps,
                    "allowed_roles": ["requester", "operator"],
                    "model_ref": "scripted-deterministic-v1",
                    "policy_bundle_ref": "demo-policy-1",
                    "max_model_turns": 8,
                    "max_action_proposals": 12,
                    "reason": "Attempt mismatched scripted ref under Gemini runtime",
                },
            )
            assert draft_mm.status_code == 201
            rej_mm = client.post(
                "/v1/admin/agents/expense_gemini_full/versions/2/activate",
                headers=ops_hdr,
                json={"reason": "Should fail CAND-00-model-binding"},
            )
            assert rej_mm.status_code == 409
            assert "CAND-00-model-binding" in rej_mm.json()["error"]["message"]

            # 5. OPA-denied capability (operator-only expense reader) MUST NOT pass activation!
            draft_denied_cap = client.post(
                "/v1/admin/agents/expense_gemini_full/versions",
                headers=ops_hdr,
                json={
                    "owner_id": "platform-seed-owner",
                    "capabilities": [OPERATION_EXPENSE_READ_CLAIMS],
                    "allowed_roles": ["operator"],
                    "model_ref": "gemini-2.5-flash",
                    "policy_bundle_ref": "demo-policy-1",
                    "max_model_turns": 8,
                    "max_action_proposals": 12,
                    "reason": "Missing requester role so OPA denies expense.read_claims",
                },
            )
            assert draft_denied_cap.status_code == 201
            rej_denied = client.post(
                "/v1/admin/agents/expense_gemini_full/versions/3/activate",
                headers=ops_hdr,
                json={"reason": "Must fail when capability hits OPA DENY"},
            )
            assert rej_denied.status_code == 409
            assert f"CAND-03-{OPERATION_EXPENSE_READ_CLAIMS}" in rej_denied.json()["error"]["message"]

            # Active version stays pinned to v1; rejected v2 and v3 stay DRAFT.
            ver_rows = client.get(
                "/v1/admin/agents/expense_gemini_full/versions",
                headers=ops_hdr,
            ).json()["versions"]
            assert {v["profile_version"]: v["lifecycle_state"] for v in ver_rows} == {
                1: "ACTIVE",
                2: "DRAFT",
                3: "DRAFT",
            }
    finally:
        mock_http.close()
        opa_client.close()
        pool.close()
