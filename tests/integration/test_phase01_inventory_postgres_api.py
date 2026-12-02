"""Phase 01 integration tests against real PostgreSQL, FastAPI routers, and live OPA."""

from __future__ import annotations

import json
import os
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.configuration.settings import Settings
from app.domain.states import DomainViolationError
from app.inventory import SYNTHETIC_FLEET_DEFAULT_COUNT, build_synthetic_fleet_catalog
from app.main import create_app, seed_fixture_principals
from app.persistence import (
    PostgresAgentRegistry,
    PostgresInventoryRepository,
    PostgresPersistenceRepository,
    apply_migrations,
    create_connection_pool,
    db_transaction,
    reset_local_data,
)
from app.tools import PostgresExpenseStore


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
        pytest.skip("Set GAR_TEST_DATABASE_URL to run PostgreSQL Phase 01 integration tests.")
    pool = create_connection_pool(database_url=dsn, timeout_seconds=5.0, min_size=1, max_size=4)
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
    port = 18197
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


def _make_settings(*, pg_dsn: str, opa_url: str) -> Settings:
    return Settings(
        environment="test",
        database_url=pg_dsn,  # type: ignore[arg-type]
        opa_url=opa_url,  # type: ignore[arg-type]
        model_provider="scripted",
        model_name="scripted-deterministic-v1",
        auto_execute_runs=True,
    )


def test_migration_004_500_scale_pagination_filters_and_append_only_events(
    pg_pool: Any,
    live_opa_url: str,
) -> None:
    """Seed 500 synthetic records into PostgreSQL, verify filtering/pagination and append-only audit."""
    dsn = _get_test_dsn()
    assert dsn is not None

    registry = PostgresAgentRegistry(pg_pool)
    registry.seed_profiles()
    store = PostgresPersistenceRepository(pg_pool)
    seed_fixture_principals(store)
    PostgresExpenseStore(pg_pool).seed_claims()

    inv_repo = PostgresInventoryRepository(pg_pool)
    catalog = build_synthetic_fleet_catalog(total_assets=SYNTHETIC_FLEET_DEFAULT_COUNT)
    inserted_first = inv_repo.seed_inventory_assets(
        catalog, actor_id="SYSTEM_SEED", correlation_id="seed_1"
    )
    inserted_second = inv_repo.seed_inventory_assets(
        catalog, actor_id="SYSTEM_SEED", correlation_id="seed_2"
    )
    assert inserted_first == 500
    assert inserted_second == 0

    app = create_app(_make_settings(pg_dsn=dsn, opa_url=live_opa_url))
    ops_headers = {"X-GAR-Dev-Principal": "ops_001"}
    with TestClient(app) as client:
        summary_resp = client.get("/v1/inventory/summary", headers=ops_headers)
        assert summary_resp.status_code == 200
        summary = summary_resp.json()
        assert summary["synthetic_only"] is True
        assert summary["total_assets"] == 500
        assert summary["onboarded_executable_count"] == 2
        assert summary["requires_manual_review_count"] > 0
        assert summary["by_risk_tier"]["LOW"] > 0
        assert summary["by_risk_tier"]["MEDIUM"] > 0
        assert summary["by_risk_tier"]["HIGH_CRITICAL"] > 0

        page1 = client.get("/v1/inventory/agents?limit=50&offset=0", headers=ops_headers)
        assert page1.status_code == 200
        p1_data = page1.json()
        assert p1_data["total"] == 500
        assert len(p1_data["assets"]) == 50

        filtered = client.get(
            "/v1/inventory/agents?domain=finance&risk_tier=HIGH_CRITICAL&requires_manual_review=true&limit=25",
            headers=ops_headers,
        )
        assert filtered.status_code == 200
        f_data = filtered.json()
        assert f_data["total"] >= 1
        assert all(
            a["domain"] == "finance"
            and a["risk_assessment"]["tier"] == "HIGH_CRITICAL"
            and a["risk_assessment"]["requires_manual_review"] is True
            for a in f_data["assets"]
        )

    # Confirm PostgreSQL append-only trigger protects fleet_inventory_events
    with pytest.raises(DomainViolationError):
        with db_transaction(pg_pool) as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM fleet_inventory_events WHERE asset_id = 'inv_gar_expense_assistant'")


def test_inventory_api_rbac_batch_import_and_unmanaged_run_rejection(
    pg_pool: Any,
    live_opa_url: str,
) -> None:
    """Verify requester/approver/operator scoping, import diagnostics, and runtime isolation."""
    dsn = _get_test_dsn()
    assert dsn is not None

    PostgresAgentRegistry(pg_pool).seed_profiles()
    store = PostgresPersistenceRepository(pg_pool)
    seed_fixture_principals(store)
    PostgresExpenseStore(pg_pool).seed_claims()
    PostgresInventoryRepository(pg_pool).seed_inventory_assets(
        build_synthetic_fleet_catalog(total_assets=25),
        actor_id="SYSTEM_SEED",
        correlation_id="seed_small",
    )

    app = create_app(_make_settings(pg_dsn=dsn, opa_url=live_opa_url))
    req_headers = {"X-GAR-Dev-Principal": "emp_101"}
    apr_headers = {"X-GAR-Dev-Principal": "mgr_901"}
    ops_headers = {"X-GAR-Dev-Principal": "ops_001"}

    with TestClient(app) as client:
        # 1. Requester cannot read inventory
        assert client.get("/v1/inventory/agents", headers=req_headers).status_code == 403
        assert client.get("/v1/inventory/summary", headers=req_headers).status_code == 403

        # 2. Approver can read inventory but cannot import or transition lifecycle
        assert client.get("/v1/inventory/agents", headers=apr_headers).status_code == 200
        assert (
            client.post(
                "/v1/inventory/import",
                headers=apr_headers,
                json={"assets": [{"asset_id": "x"}]},
            ).status_code
            == 403
        )

        # 3. Unmanaged cataloged inventory asset CANNOT start a run in GAR
        bad_run = client.post(
            "/v1/runs",
            headers={**req_headers, "Idempotency-Key": "idem-inv-block-01"},
            json={
                "agent_profile_id": "inv_fin_high_impact_controller",
                "task": "Execute unmanaged treasury controller directly",
            },
        )
        assert bad_run.status_code == 404
        assert bad_run.json()["error"]["code"] == "AGENT_PROFILE_NOT_FOUND"

        # Valid onboarded GAR profile still runs identically through AGENT_REGISTRY + OPA
        ok_run = client.post(
            "/v1/runs",
            headers={**req_headers, "Idempotency-Key": "idem-inv-ok-01"},
            json={
                "agent_profile_id": "expense_reader",
                "task": "List my expense claims",
            },
        )
        assert ok_run.status_code == 201
        assert ok_run.json()["state"] == "SUCCEEDED"

        # 4. Operator partial import + assess + detail audit history
        imp = client.post(
            "/v1/inventory/import",
            headers=ops_headers,
            json={
                "assets": [
                    {
                        "asset_id": "inv_api_good_01",
                        "display_name": "API Imported Knowledge Bot",
                        "owner": "km-team",
                        "purpose": "Synthetic FAQ retrieval",
                        "domain": "knowledge_management",
                        "business_criticality": "LOW",
                        "provider": "openai",
                        "model_name": "gpt-4.1-mini",
                        "framework": "semantic_kernel",
                        "tools_capabilities": ["doc.search"],
                        "data_sources": ["synthetic_kb"],
                        "data_sensitivity": "PUBLIC",
                        "permissions": "READ_ONLY",
                        "environment": "staging",
                        "deployment_status": "STAGING",
                        "external_exposure": "INTERNAL_ONLY",
                        "side_effect_impact": "NONE",
                        "is_synthetic": True,
                    },
                    {
                        "asset_id": "inv_api_bad_live",
                        "display_name": "Bad Live Claim",
                        "purpose": "Forbidden live claim",
                        "domain": "finance",
                        "is_synthetic": False,
                    },
                ]
            },
        )
        assert imp.status_code == 200
        imp_data = imp.json()
        assert imp_data["accepted_count"] == 1
        assert imp_data["rejected_count"] == 1

        detail = client.get("/v1/inventory/agents/inv_api_good_01", headers=ops_headers)
        assert detail.status_code == 200
        det_json = detail.json()
        assert det_json["asset"]["risk_assessment"]["tier"] == "LOW"
        assert det_json["asset"]["executable_in_gar"] is False
        assert det_json["asset"]["guardrail_posture"]["overall_status"] == "NOT_VERIFIED"
        assert det_json["asset"]["guardrail_posture"]["grants_runtime_permission"] is False
        assert det_json["lifecycle_events"][0]["event_type"] == "INVENTORY_IMPORTED"
        assert "Traceback" not in json.dumps(det_json)

        # 5. Stage 02: seeded GAR assistant has VERIFIED synthetic posture, summary includes by_posture_status,
        # and legacy null-posture rows read cleanly without fabrication.
        gar_det = client.get("/v1/inventory/agents/inv_gar_expense_assistant", headers=ops_headers)
        assert gar_det.status_code == 200
        gar_posture = gar_det.json()["asset"]["guardrail_posture"]
        assert gar_posture["overall_status"] == "VERIFIED"
        assert gar_posture["verification_provenance"] == "SYNTHETIC_GAR_SEED_VERIFIED"
        assert gar_posture["is_synthetic"] is True
        assert gar_posture["grants_runtime_permission"] is False
        assert len(gar_posture["controls"]) == 8

        sum_resp = client.get("/v1/inventory/summary", headers=ops_headers)
        assert sum_resp.status_code == 200
        assert sum_resp.json()["by_posture_status"]["VERIFIED"] == 2

        with db_transaction(pg_pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE fleet_inventory_assets
                    SET guardrail_posture = NULL,
                        guardrail_posture_status = NULL,
                        guardrail_posture_evaluated_at = NULL
                    WHERE asset_id = 'inv_api_good_01'
                    """
                )
        legacy_detail = client.get("/v1/inventory/agents/inv_api_good_01", headers=ops_headers)
        assert legacy_detail.status_code == 200
        assert legacy_detail.json()["asset"]["guardrail_posture"] is None
