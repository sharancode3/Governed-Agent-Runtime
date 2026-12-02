"""Phase 07 contract and cross-domain integration verification matrix against PostgreSQL + live OPA."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
import uuid
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg_pool import ConnectionPool

from app.configuration.settings import Settings
from app.domain.states import DomainViolationError, ErrorCode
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
    db_transaction,
    reset_local_data,
)
from app.recovery import CircuitBreakerRegistry
from app.telemetry import StructuredTelemetryLogger
from app.tools import PostgresExpenseStore, default_seed_claims

FROZEN_CONTRACTS = {
    "telemetry_schema_version": "gar.telemetry.v2",
    "eval_catalog_version": "gar-eval-catalog-v2.0",
    "risk_rubric_version": "risk-rubric-v1",
    "detection_rule_version": "gar-detect-v1.0",
    "pricing_catalog_version": "price-ref-v1",
}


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


def _normalized_dsn(dsn: str) -> str:
    return dsn.replace("postgresql+psycopg://", "postgresql://", 1)


@pytest.fixture()
def pg_pool() -> Iterator[Any]:
    dsn = _get_test_dsn()
    if not dsn:
        pytest.skip("Set GAR_TEST_DATABASE_URL to run Phase 07 PostgreSQL integration tests.")
    pool = create_connection_pool(database_url=dsn, timeout_seconds=5.0, min_size=1, max_size=6)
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
    port = 18199
    proc = subprocess.Popen(  # noqa: S603
        [str(opa_bin), "run", "--server", f"--addr=127.0.0.1:{port}", str(policy_file)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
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


def _create_isolated_schema_pool(dsn: str, schema_name: str) -> ConnectionPool:
    norm = _normalized_dsn(dsn)
    with psycopg.connect(norm, autocommit=True) as conn:
        conn.execute(f"CREATE SCHEMA {schema_name}")
    return ConnectionPool(
        conninfo=norm,
        min_size=1,
        max_size=2,
        open=True,
        timeout=5.0,
        kwargs={
            "autocommit": False,
            "connect_timeout": 5,
            "options": f"-c search_path={schema_name}",
        },
    )


def _drop_isolated_schema(dsn: str, schema_name: str) -> None:
    norm = _normalized_dsn(dsn)
    with psycopg.connect(norm, autocommit=True) as conn:
        conn.execute(f"DROP SCHEMA IF EXISTS {schema_name} CASCADE")


def _build_full_app(pg_pool: Any, opa_url: str, dsn: str) -> TestClient:
    registry = PostgresAgentRegistry(pg_pool)
    registry.seed_profiles()
    store = PostgresPersistenceRepository(pg_pool)
    seed_fixture_principals(store)
    inventory_store = PostgresInventoryRepository(pg_pool)
    telemetry_store = PostgresTelemetryRepository(pg_pool)
    assurance_store = PostgresAssuranceRepository(pg_pool)
    incident_store = PostgresIncidentRepository(pg_pool)
    breakers = CircuitBreakerRegistry(store=incident_store)
    cost_store = PostgresCostAndCapacityRepository(pg_pool)
    expense_store = PostgresExpenseStore(pg_pool)
    expense_store.seed_claims(default_seed_claims())

    settings = Settings(
        environment="test",
        database_url=dsn,  # type: ignore[arg-type]
        opa_url=opa_url,  # type: ignore[arg-type]
        auto_execute_runs=True,
        run_recovery_on_startup=False,
    )
    telemetry = StructuredTelemetryLogger(
        service_name="gar-phase07-integration",
        build_version=settings.build_version,
        telemetry_store=telemetry_store,
    )
    app = create_app(
        settings,
        registry=registry,
        store=store,
        expense_store=expense_store,
        telemetry=telemetry,
        inventory_store=inventory_store,
        telemetry_store=telemetry_store,
        assurance_store=assurance_store,
        incident_store=incident_store,
        breaker_registry=breakers,
        cost_store=cost_store,
    )
    return TestClient(app)


def test_migrations_empty_db_upgrade_from_prototype_and_transactional_rollback(
    tmp_path: Path,
) -> None:
    """Verify migrations from empty DB, upgrade from 001..003 preserving data, and DDL rollback."""
    dsn = _get_test_dsn()
    if not dsn:
        pytest.skip("Set GAR_TEST_DATABASE_URL to run Phase 07 migration tests.")

    repo_migrations = Path(__file__).resolve().parents[2] / "migrations"
    all_sql_names = sorted(p.name for p in repo_migrations.glob("*.sql"))
    assert all_sql_names == [
        "001_initial_schema.sql",
        "002_p1_operations.sql",
        "003_audit_fixes.sql",
        "004_fleet_inventory_and_risk.sql",
        "005_telemetry_and_feedback.sql",
        "006_evaluation_assurance.sql",
        "007_incidents_and_resilience.sql",
        "008_cost_and_capacity.sql",
        "009_eval_metric_semantics.sql",
        "010_inventory_guardrail_posture.sql",
        "011_semantic_annotations.sql",
        "012_semantic_provenance_and_adjudication_history.sql",
    ]

    # 1. Empty DB -> 001..008 cleanly + idempotent repeat + broken migration rollback
    empty_schema = f"p07_empty_{uuid.uuid4().hex[:8]}"
    pool_empty = _create_isolated_schema_pool(dsn, empty_schema)
    try:
        applied = apply_migrations(pool_empty, repo_migrations)
        assert applied == all_sql_names
        assert apply_migrations(pool_empty, repo_migrations) == []

        with pool_empty.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT table_name
                    FROM information_schema.tables
                    WHERE table_schema = %s
                    """,
                    (empty_schema,),
                )
                tables = {row[0] for row in cur.fetchall()}

        expected_tables = {
            "schema_migrations",
            "principals",
            "agent_registry",
            "runs",
            "actions",
            "approvals",
            "audit_events",
            "evaluation_runs",
            "fleet_inventory_assets",
            "fleet_inventory_events",
            "telemetry_records",
            "run_feedback",
            "online_eval_samples",
            "agent_assessment_reports",
            "incidents",
            "incident_events",
            "dependency_breakers",
            "usage_ledger",
            "pricing_catalog",
            "budget_pools",
            "budget_reservations",
        }
        assert expected_tables.issubset(tables)

        # Broken migration 999_broken.sql rolls back its DDL cleanly
        broken_dir = tmp_path / "broken_migs"
        shutil.copytree(repo_migrations, broken_dir)
        (broken_dir / "999_broken.sql").write_text(
            "CREATE TABLE partial_should_rollback (id TEXT PRIMARY KEY);\nSELECT * FROM nonexistent_table_p07;\n",
            encoding="utf-8",
        )
        with pytest.raises(DomainViolationError) as exc_info:
            apply_migrations(pool_empty, broken_dir)
        assert exc_info.value.code == ErrorCode.DEPENDENCY_NOT_READY

        with pool_empty.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT version FROM schema_migrations ORDER BY version",
                )
                versions = [r[0] for r in cur.fetchall()]
                cur.execute(
                    """
                    SELECT table_name FROM information_schema.tables
                    WHERE table_schema = %s AND table_name = 'partial_should_rollback'
                    """,
                    (empty_schema,),
                )
                assert cur.fetchall() == []
        assert versions == all_sql_names
    finally:
        pool_empty.close()
        _drop_isolated_schema(dsn, empty_schema)

    # 2. Existing prototype DB (001..003 with rows) -> upgrade to 004..008 preserves rows
    upgrade_schema = f"p07_upgrade_{uuid.uuid4().hex[:8]}"
    proto_dir = tmp_path / "proto_migs"
    proto_dir.mkdir()
    for fname in ("001_initial_schema.sql", "002_p1_operations.sql", "003_audit_fixes.sql"):
        shutil.copy2(repo_migrations / fname, proto_dir / fname)

    pool_upgrade = _create_isolated_schema_pool(dsn, upgrade_schema)
    try:
        assert apply_migrations(pool_upgrade, proto_dir) == [
            "001_initial_schema.sql",
            "002_p1_operations.sql",
            "003_audit_fixes.sql",
        ]
        # Seed pre-upgrade prototype principal + profile + run row cleanly
        with db_transaction(pool_upgrade) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO principals (principal_id, roles, tenant_id, auth_method, created_at)
                    VALUES ('emp_proto', '["REQUESTER"]'::jsonb, 'tenant_demo', 'synthetic_fixture', NOW())
                    """
                )
                cur.execute(
                    """
                    INSERT INTO agent_registry (
                        profile_id, profile_version, owner_id, enabled,
                        capabilities, allowed_roles, model_ref, policy_bundle_ref,
                        max_model_turns, max_action_proposals, is_active, created_at
                    ) VALUES (
                        'proto_agent', 1, 'ops_001', TRUE,
                        '["expense.read_claims"]'::jsonb, '["REQUESTER"]'::jsonb,
                        'scripted-deterministic-v1', 'gar/expense/decision',
                        3, 2, TRUE, NOW()
                    )
                    """
                )
                cur.execute(
                    """
                    INSERT INTO runs (
                        run_id, principal_id, tenant_id, agent_profile_id,
                        agent_profile_version, policy_version, build_version,
                        task_summary, state, max_model_turns, max_action_proposals,
                        consumed_model_turns, consumed_action_proposals,
                        correlation_id, created_at, updated_at
                    ) VALUES (
                        'run_proto_existing_1', 'emp_proto', 'tenant_demo',
                        'proto_agent', 1, 'demo-policy-1', '0.10.0',
                        'Existing prototype run', 'SUCCEEDED', 3, 2, 1, 1,
                        'corr_proto', NOW(), NOW()
                    )
                    """
                )

        upgraded = apply_migrations(pool_upgrade, repo_migrations)
        assert upgraded == [
            "004_fleet_inventory_and_risk.sql",
            "005_telemetry_and_feedback.sql",
            "006_evaluation_assurance.sql",
            "007_incidents_and_resilience.sql",
            "008_cost_and_capacity.sql",
            "009_eval_metric_semantics.sql",
            "010_inventory_guardrail_posture.sql",
            "011_semantic_annotations.sql",
        "012_semantic_provenance_and_adjudication_history.sql",
        ]
        assert apply_migrations(pool_upgrade, repo_migrations) == []

        with pool_upgrade.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT run_id, state, agent_profile_version FROM runs WHERE run_id = 'run_proto_existing_1'"
                )
                row = cur.fetchone()
                assert row == ("run_proto_existing_1", "SUCCEEDED", 1)
                cur.execute(
                    "SELECT table_name FROM information_schema.tables WHERE table_schema = %s AND table_name = 'usage_ledger'",
                    (upgrade_schema,),
                )
                assert cur.fetchall() == [("usage_ledger",)]
    finally:
        pool_upgrade.close()
        _drop_isolated_schema(dsn, upgrade_schema)


def test_cross_domain_correlation_redaction_idempotent_containment_and_null_cost(
    pg_pool: Any,
    live_opa_url: str,
) -> None:
    """Verify frozen contract versions, cross-domain correlation, redaction, unmanaged run rejection, and null costs."""
    dsn = _get_test_dsn()
    assert dsn is not None

    with _build_full_app(pg_pool, live_opa_url, dsn) as client:
        # 1. Verify frozen evaluation catalog contract version
        cat_res = client.get("/v1/evaluation/catalog", headers={"X-GAR-Dev-Principal": "ops_001"})
        assert cat_res.status_code == 200
        assert cat_res.json()["catalog_version"] == FROZEN_CONTRACTS["eval_catalog_version"]

        # 2. Import an unmanaged inventory asset and prove it CANNOT execute POST /v1/runs
        imp_res = client.post(
            "/v1/inventory/import",
            headers={"X-GAR-Dev-Principal": "ops_001", "X-Correlation-ID": "corr-p07-imp"},
            json={
                "assets": [
                    {
                        "asset_id": "inv_p07_unmanaged",
                        "display_name": "Unmanaged Ledger Helper",
                        "owner": "finance-team",
                        "purpose": "Must remain OBSERVED_ONLY and non-executable",
                        "domain": "finance",
                        "business_criticality": "HIGH",
                        "provider": "gemini",
                        "model_name": "gemini-2.5-pro",
                        "model_version": "2026-01",
                        "framework": "langgraph",
                        "tools_capabilities": ["expense.submit_claim"],
                        "data_sources": ["claims"],
                        "data_sensitivity": "CONFIDENTIAL",
                        "permissions": "SCOPED_WRITE",
                        "permission_scope": "tenant_demo:finance",
                        "environment": "staging",
                        "deployment_status": "STAGING",
                        "external_exposure": "INTERNAL_ONLY",
                        "side_effect_impact": "FINANCIAL_OR_ACCESS",
                        "discovery_source": "manual_import_test",
                        "last_seen_at": datetime.now(timezone.utc).isoformat(),
                        "lifecycle_state": "ASSESSED",
                    }
                ]
            },
        )
        assert imp_res.status_code == 200
        assert imp_res.json()["accepted_count"] == 1

        inv_detail = client.get(
            "/v1/inventory/agents/inv_p07_unmanaged",
            headers={"X-GAR-Dev-Principal": "ops_001"},
        )
        assert inv_detail.status_code == 200
        assert inv_detail.json()["asset"]["risk_assessment"]["rule_version"] == FROZEN_CONTRACTS["risk_rubric_version"]
        assert inv_detail.json()["asset"]["risk_assessment"]["controls"]["grants_runtime_permission"] is False

        unmanaged_run = client.post(
            "/v1/runs",
            headers={"X-GAR-Dev-Principal": "emp_101", "Idempotency-Key": "p07-unmanaged-run"},
            json={"agent_profile_id": "inv_p07_unmanaged", "task": "Read claims"},
        )
        assert unmanaged_run.status_code in (400, 403, 404)

        # 3. Server-derived principal ignores spoofed principal/role body attempts + redacts secrets across layers
        secret_marker = "sk-live-secret-p07-never-persist"
        corr_id = "corr-p07-cross-domain-1"
        run_res = client.post(
            "/v1/runs",
            headers={
                "X-GAR-Dev-Principal": "emp_101",
                "X-Correlation-ID": corr_id,
                "Idempotency-Key": "idem-p07-cross-1",
            },
            json={
                "agent_profile_id": "expense_assistant",
                "task": f"Submit claim clm_emp101_01 Authorization: Bearer {secret_marker}",
            },
        )
        assert run_res.status_code == 201
        run_body = run_res.json()
        run_id = run_body["run_id"]
        assert run_body["agent_profile_version"] == 1
        assert run_body["state"] == "WAITING_FOR_APPROVAL"

        # GET /v1/runs lists server-derived principal_id and /v1/runs/{run_id} enforces cross-principal isolation
        runs_list = client.get("/v1/runs?limit=10", headers={"X-GAR-Dev-Principal": "emp_101"})
        assert runs_list.status_code == 200
        matched = [r for r in runs_list.json()["runs"] if r["run_id"] == run_id]
        assert len(matched) == 1 and matched[0]["principal_id"] == "emp_101"
        run_detail_self = client.get(f"/v1/runs/{run_id}", headers={"X-GAR-Dev-Principal": "emp_101"})
        assert run_detail_self.status_code == 200
        assert secret_marker not in run_detail_self.text
        assert client.get(f"/v1/runs/{run_id}", headers={"X-GAR-Dev-Principal": "emp_202"}).status_code == 403

        # Verify Idempotency-Key replay returns exact existing run without duplicating DB runs
        replay_run = client.post(
            "/v1/runs",
            headers={
                "X-GAR-Dev-Principal": "emp_101",
                "X-Correlation-ID": corr_id,
                "Idempotency-Key": "idem-p07-cross-1",
            },
            json={
                "agent_profile_id": "expense_assistant",
                "task": f"Submit claim clm_emp101_01 Authorization: Bearer {secret_marker}",
            },
        )
        assert replay_run.status_code in (200, 201)
        assert replay_run.json()["run_id"] == run_id

        # Approver inspects & approves the pending action
        apv_list = client.get(
            f"/v1/approvals?run_id={run_id}",
            headers={"X-GAR-Dev-Principal": "mgr_901"},
        )
        assert apv_list.status_code == 200
        approvals = apv_list.json()["approvals"]
        assert len(approvals) == 1
        approval_id = approvals[0]["approval_id"]

        dec_res = client.post(
            f"/v1/approvals/{approval_id}/decision",
            headers={"X-GAR-Dev-Principal": "mgr_901", "X-Correlation-ID": corr_id},
            json={"decision": "APPROVE", "comment": "Verified synthetic claim submission."},
        )
        assert dec_res.status_code == 200

        # Run status transitions cleanly to SUCCEEDED
        run_after = client.get(
            f"/v1/runs/{run_id}",
            headers={"X-GAR-Dev-Principal": "emp_101"},
        )
        assert run_after.status_code == 200
        assert run_after.json()["state"] == "SUCCEEDED"

        # 4. Telemetry correlation + redaction before persistence
        tel_res = client.get(
            f"/v1/telemetry/records?run_id={run_id}",
            headers={"X-GAR-Dev-Principal": "emp_101"},
        )
        assert tel_res.status_code == 200
        tel_records = tel_res.json()["records"]
        assert len(tel_records) >= 4
        assert all(r["schema_version"] == FROZEN_CONTRACTS["telemetry_schema_version"] for r in tel_records)
        assert all(r["correlation_id"] == corr_id for r in tel_records)
        assert secret_marker not in tel_res.text

        # 5. Online sampling correlation + human review + secret redaction
        smp_res = client.post(
            "/v1/evaluation/online-samples",
            headers={"X-GAR-Dev-Principal": "ops_001", "X-Correlation-ID": corr_id},
            json={"run_id": run_id, "opt_in_eligible": True, "force_sample": True},
        )
        assert smp_res.status_code == 201
        sample_id = smp_res.json()["sample"]["sample_id"]
        assert secret_marker not in smp_res.text

        rev_res = client.post(
            f"/v1/evaluation/samples/{sample_id}/review",
            headers={"X-GAR-Dev-Principal": "mgr_901", "X-Correlation-ID": corr_id},
            json={"decision": "CONFIRMED_PASS", "notes": "Reviewed correlated run sample."},
        )
        assert rev_res.status_code == 200
        assert rev_res.json()["human_review_status"] == "CONFIRMED_PASS"

        # 6. Correlated incident creation -> idempotent containment -> verify zero duplicate incident_events
        inc_res = client.post(
            "/v1/incidents",
            headers={"X-GAR-Dev-Principal": "ops_001", "X-Correlation-ID": corr_id},
            json={
                "dedup_key": f"p07-manual-{run_id}",
                "trigger_type": "MANUAL_OPERATOR",
                "severity": "HIGH",
                "severity_rationale": f"Tracking run {run_id} correlation across layers",
                "title": "Correlated P07 Verification Incident",
                "affected_profile_ids": ["expense_assistant"],
                "affected_run_ids": [run_id],
                "evidence_refs": [run_id, sample_id],
            },
        )
        assert inc_res.status_code == 201
        inc_id = inc_res.json()["incident"]["incident_id"]

        triage_res = client.post(
            f"/v1/incidents/{inc_id}/triage",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={"owner_id": "ops_001", "severity": "HIGH", "reason": "Triage correlated incident."},
        )
        assert triage_res.status_code == 200

        # Dry-run preview does not mutate incident state
        preview_res = client.post(
            f"/v1/incidents/{inc_id}/contain",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "action": "SUSPEND_PROFILE",
                "target_id": "expense_assistant",
                "reason": "Dry run containment preview.",
                "dry_run": True,
            },
        )
        assert preview_res.status_code == 200
        assert preview_res.json()["dry_run"] is True
        assert preview_res.json()["incident"]["state"] == "TRIAGED"

        contain_payload = {
            "action": "SUSPEND_PROFILE",
            "target_id": "expense_assistant",
            "reason": "Execute idempotent containment.",
            "dry_run": False,
        }
        contain_1 = client.post(
            f"/v1/incidents/{inc_id}/contain",
            headers={"X-GAR-Dev-Principal": "ops_001", "Idempotency-Key": "p07-contain-idem-1"},
            json=contain_payload,
        )
        assert contain_1.status_code == 200
        assert contain_1.json()["replayed"] is False
        assert contain_1.json()["incident"]["state"] == "CONTAINED"

        # Identical Idempotency-Key replay must return replayed=True without creating extra incident_events
        contain_2 = client.post(
            f"/v1/incidents/{inc_id}/contain",
            headers={"X-GAR-Dev-Principal": "ops_001", "Idempotency-Key": "p07-contain-idem-1"},
            json=contain_payload,
        )
        assert contain_2.status_code == 200
        assert contain_2.json()["replayed"] is True

        inc_detail = client.get(
            f"/v1/incidents/{inc_id}",
            headers={"X-GAR-Dev-Principal": "ops_001"},
        )
        assert inc_detail.status_code == 200
        contain_events = [e for e in inc_detail.json()["events"] if e["event_type"] == "INCIDENT_CONTAINED"]
        assert len(contain_events) == 1

        # 7. Scripted usage has unknown tokens -> cost summary & scorecard MUST return null (never 0.0)
        cost_summary = client.get("/v1/cost/summary", headers={"X-GAR-Dev-Principal": "ops_001"})
        assert cost_summary.status_code == 200
        cost_json = cost_summary.json()
        assert cost_json["provider_reported_cost_usd"] is None
        assert cost_json["estimated_cost_usd"] is None
        assert '"provider_reported_cost_usd":null' in cost_summary.text or '"provider_reported_cost_usd": null' in cost_summary.text

        scorecard_res = client.get("/v1/admin/scorecard", headers={"X-GAR-Dev-Principal": "ops_001"})
        assert scorecard_res.status_code == 200
        entries = scorecard_res.json()["runtime_telemetry_by_profile"]
        assert entries and all(entry["provider_cost_usd"] is None for entry in entries)

        # Raw secret must not appear anywhere in stored telemetry_records or online_eval_samples in PostgreSQL
        with pg_pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) FROM telemetry_records WHERE attributes::text LIKE %s",
                    (f"%{secret_marker}%",),
                )
                assert cur.fetchone()[0] == 0
                cur.execute(
                    "SELECT COUNT(*) FROM online_eval_samples WHERE redacted_task_digest LIKE %s",
                    (f"%{secret_marker}%",),
                )
                assert cur.fetchone()[0] == 0


def test_role_boundaries_invalid_schemas_stale_rollback_and_unknown_closure_guard(
    pg_pool: Any,
    live_opa_url: str,
) -> None:
    """Verify RBAC denials, extra-field 422 rejection, stale rollback denial, and OUTCOME_UNKNOWN resolution block."""
    dsn = _get_test_dsn()
    assert dsn is not None

    with _build_full_app(pg_pool, live_opa_url, dsn) as client:
        # 1. Server-enforced RBAC across requester and approver roles
        for path in (
            "/v1/inventory/agents",
            "/v1/inventory/summary",
            "/v1/evaluation/catalog",
            "/v1/incidents",
            "/v1/resilience/breakers",
            "/v1/cost/summary",
            "/v1/telemetry/summary",
            "/v1/admin/scorecard",
        ):
            r = client.get(path, headers={"X-GAR-Dev-Principal": "emp_101"})
            assert r.status_code == 403, f"Expected 403 for emp_101 on {path}, got {r.status_code}"

        r_apv_detect = client.post(
            "/v1/incidents/detect",
            headers={"X-GAR-Dev-Principal": "mgr_901"},
            json={"window_minutes": 60},
        )
        assert r_apv_detect.status_code == 403

        r_apv_rollback = client.post(
            "/v1/admin/agents/expense_assistant/rollback",
            headers={"X-GAR-Dev-Principal": "mgr_901"},
            json={"target_version": 1, "reason": "Unauthorized approver rollback attempt"},
        )
        assert r_apv_rollback.status_code == 403

        # 2. Strict Pydantic schema checks reject undeclared extra fields with 422
        assert (
            client.post(
                "/v1/runs",
                headers={"X-GAR-Dev-Principal": "emp_101", "Idempotency-Key": "p07-bad-schema-1"},
                json={"agent_profile_id": "expense_assistant", "task": "Read claims", "role": "ADMIN"},
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/v1/inventory/import",
                headers={"X-GAR-Dev-Principal": "ops_001"},
                json={"assets": [], "unexpected_override": True},
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/v1/cost/pricing",
                headers={"X-GAR-Dev-Principal": "ops_001"},
                json={
                    "provider": "gemini",
                    "model_name": "gemini-2.5-flash",
                    "input_usd_per_1m_tokens": 0.1,
                    "output_usd_per_1m_tokens": 0.4,
                    "effective_from": "2026-11-30T00:00:00Z",
                    "source": "synthetic",
                    "provenance_note": "strict check",
                    "extra_field": "bad",
                },
            ).status_code
            == 422
        )

        # 3. Stale/non-existent or already-ACTIVE rollback fails cleanly without mutating registry
        stale_rb = client.post(
            "/v1/admin/agents/expense_assistant/rollback",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={"target_version": 99, "reason": "Non-existent version rollback test"},
        )
        assert stale_rb.status_code in (404, 409)

        active_rb = client.post(
            "/v1/admin/agents/expense_assistant/rollback",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={"target_version": 1, "reason": "Already active v1 rollback attempt"},
        )
        assert active_rb.status_code == 409

        # 4. OUTCOME_UNKNOWN reconciliation guard blocks premature incident closure
        unknown_run_id = "run_p07_unknown_1"
        unknown_action_id = "act_p07_unknown_1"
        with db_transaction(pg_pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO runs (
                        run_id, principal_id, tenant_id, agent_profile_id,
                        agent_profile_version, policy_version, build_version,
                        task_summary, state, max_model_turns, max_action_proposals,
                        consumed_model_turns, consumed_action_proposals,
                        correlation_id, created_at, updated_at
                    ) VALUES (
                        %s, 'emp_101', 'tenant_demo', 'expense_assistant',
                        1, 'demo-policy-1', '0.10.0',
                        'Ambiguous write test', 'NEEDS_OPERATOR', 3, 2, 1, 1,
                        'corr-p07-unk', NOW(), NOW()
                    )
                    """,
                    (unknown_run_id,),
                )
                cur.execute(
                    """
                    INSERT INTO actions (
                        action_id, run_id, principal_id, tool, target,
                        canonical_arguments, action_digest, idempotency_key,
                        state, approval_id, attempt_count, created_at, updated_at
                    ) VALUES (
                        %s, %s, 'emp_101', 'expense.submit_claim',
                        '{"claim_id": "clm_emp101_01"}'::jsonb,
                        '{"claim_id": "clm_emp101_01"}'::jsonb,
                        'digest_p07_unk', 'idem-act-p07-unk',
                        'NEEDS_OPERATOR', NULL, 1, NOW(), NOW()
                    )
                    """,
                    (unknown_action_id, unknown_run_id),
                )

        inc_unk = client.post(
            "/v1/incidents",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "dedup_key": f"p07-unk-{unknown_run_id}",
                "trigger_type": "OUTCOME_UNKNOWN_SPIKE",
                "severity": "HIGH",
                "severity_rationale": "Action outcome unknown must block incident resolution",
                "title": "Ambiguous Write Blocking Closure",
                "affected_profile_ids": ["expense_assistant"],
                "affected_run_ids": [unknown_run_id],
                "affected_action_ids": [unknown_action_id],
                "evidence_refs": [unknown_action_id],
            },
        )
        assert inc_unk.status_code == 201
        inc_unk_id = inc_unk.json()["incident"]["incident_id"]

        triage_unk = client.post(
            f"/v1/incidents/{inc_unk_id}/triage",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={"owner_id": "ops_001", "severity": "HIGH", "reason": "Triaged before closure check."},
        )
        assert triage_unk.status_code == 200

        blocked_close = client.post(
            f"/v1/incidents/{inc_unk_id}/resolve",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "resolution_summary": "Attempting early closure.",
                "closure_reason": "Trying to close before reconciliation",
                "evidence_refs": [unknown_action_id],
            },
        )
        assert blocked_close.status_code == 409

        # Operator resolves the NEEDS_OPERATOR action via recovery endpoint, then closes incident cleanly
        rec_res = client.post(
            f"/v1/actions/{unknown_action_id}/resolution",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "resolution": "EFFECT_ABSENT",
                "evidence_ref": "reconcile-receipt-p07",
                "reason": "Verified external claim remained DRAFT after timeout.",
            },
        )
        assert rec_res.status_code == 200

        allowed_close = client.post(
            f"/v1/incidents/{inc_unk_id}/resolve",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "resolution_summary": "Action manually reconciled as EFFECT_ABSENT.",
                "closure_reason": "Action reconciled safely via operator recovery.",
                "evidence_refs": ["reconcile-receipt-p07"],
            },
        )
        assert allowed_close.status_code == 200
        assert allowed_close.json()["state"] == "RESOLVED"
