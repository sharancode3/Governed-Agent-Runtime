"""Phase 02 integration tests against real PostgreSQL, FastAPI routers, and live OPA."""

from __future__ import annotations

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
from app.main import create_app, seed_fixture_principals
from app.persistence import (
    PostgresAgentRegistry,
    PostgresPersistenceRepository,
    PostgresTelemetryRepository,
    apply_migrations,
    create_connection_pool,
    db_transaction,
    reset_local_data,
)
from app.telemetry import StructuredTelemetryLogger
from app.tools import PostgresExpenseStore, default_seed_claims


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
        pytest.skip("Set GAR_TEST_DATABASE_URL to run PostgreSQL Phase 02 integration tests.")
    pool = create_connection_pool(database_url=dsn, timeout_seconds=5.0, min_size=1, max_size=4)
    apply_migrations(pool)
    reset_local_data(pool)
    yield pool
    pool.close()


@pytest.fixture()
def live_opa_url() -> Iterator[str]:
    opa_bin = _find_opa_binary()
    if opa_bin is None:
        pytest.skip("OPA binary not found for Phase 02 PostgreSQL + OPA integration test.")

    policy_dir = Path(__file__).resolve().parents[2] / "policies" / "gar"
    proc = subprocess.Popen(  # noqa: S603
        [str(opa_bin), "run", "--server", "--addr=127.0.0.1:18184", str(policy_dir)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    url = "http://127.0.0.1:18184"
    try:
        for _ in range(30):
            try:
                res = httpx.get(f"{url}/health", timeout=0.5)
                if res.status_code == 200:
                    break
            except Exception:
                time.sleep(0.1)
        yield url
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def test_postgres_telemetry_correlation_append_only_summary_and_feedback(
    pg_pool: Any,
    live_opa_url: str,
) -> None:
    store = PostgresPersistenceRepository(pg_pool)
    registry = PostgresAgentRegistry(pg_pool)
    registry.seed_profiles()
    telemetry_store = PostgresTelemetryRepository(pg_pool)
    expense_store = PostgresExpenseStore(pg_pool)
    expense_store.seed_claims(default_seed_claims())
    seed_fixture_principals(store)

    settings = Settings(
        environment="test",
        database_url=_get_test_dsn(),  # type: ignore[arg-type]
        opa_url=live_opa_url,  # type: ignore[arg-type]
        auto_execute_runs=True,
        run_recovery_on_startup=False,
    )
    telemetry = StructuredTelemetryLogger(
        service_name="gar-pg-p02-test",
        build_version=settings.build_version,
        telemetry_store=telemetry_store,
    )
    app = create_app(
        settings,
        registry=registry,
        store=store,
        expense_store=expense_store,
        telemetry=telemetry,
        telemetry_store=telemetry_store,
    )

    with TestClient(app) as client:
        run_res = client.post(
            "/v1/runs",
            headers={
                "X-GAR-Dev-Principal": "emp_101",
                "X-Correlation-ID": "corr-p02-pg-001",
                "Idempotency-Key": "idem-p02-pg-001",
            },
            json={
                "agent_profile_id": "expense_assistant",
                "task": "Submit claim clm_emp101_01",
            },
        )
        assert run_res.status_code == 201
        run_id = run_res.json()["run_id"]
        assert run_res.json()["state"] == "WAITING_FOR_APPROVAL"

        # Query correlated telemetry records from PostgreSQL
        rec_res = client.get(
            f"/v1/telemetry/records?run_id={run_id}",
            headers={"X-GAR-Dev-Principal": "emp_101"},
        )
        assert rec_res.status_code == 200
        body = rec_res.json()
        assert body["total"] >= 3
        event_types = {r["event_type"] for r in body["records"]}
        assert {"RUN_CREATED", "MODEL_TURN_COMPLETED", "ACTION_APPROVAL_REQUIRED"}.issubset(
            event_types
        )
        approval_recs = [
            r for r in body["records"] if r["event_type"] == "ACTION_APPROVAL_REQUIRED"
        ]
        assert approval_recs and approval_recs[0]["outcome_category"] == "WAITING_APPROVAL"
        assert approval_recs[0]["category"] == "policy"
        assert all(r["schema_version"] == "gar.telemetry.v2" for r in body["records"])
        assert all(r["correlation_id"] == "corr-p02-pg-001" for r in body["records"])

        # Submit run feedback and inspect PostgreSQL summary
        fb_res = client.post(
            f"/v1/runs/{run_id}/feedback",
            headers={"X-GAR-Dev-Principal": "emp_101", "X-Correlation-ID": "corr-p02-pg-fb"},
            json={
                "rating": "HELPFUL",
                "category": "approval_clarity",
                "comment": "Waiting approval prompt was clear.",
            },
        )
        assert fb_res.status_code == 201

        summary_res = client.get(
            "/v1/telemetry/summary",
            headers={"X-GAR-Dev-Principal": "ops_001"},
        )
        assert summary_res.status_code == 200
        summary = summary_res.json()
        assert summary["source"] == "postgresql_telemetry_store"
        assert summary["total_events"] >= 5
        assert summary["distinct_runs"] >= 1
        assert summary["exporter_health"]["status"] == "healthy"

    # Append-only trigger prevents mutation or deletion in PostgreSQL
    with pytest.raises(DomainViolationError):
        with db_transaction(pg_pool) as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM telemetry_records WHERE run_id = %s", (run_id,))
