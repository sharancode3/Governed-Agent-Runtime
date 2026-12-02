"""Phase 05 PostgreSQL integration tests: concurrent budget pool locks & 500-agent capacity."""

from __future__ import annotations

import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.configuration.settings import Settings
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
from app.recovery import CircuitBreakerRegistry
from app.telemetry import StructuredTelemetryLogger
from app.tools import PostgresExpenseStore, default_seed_claims


def _get_test_dsn() -> str | None:
    return os.environ.get("GAR_TEST_DATABASE_URL")


@pytest.fixture()
def pg_pool() -> Iterator[Any]:
    dsn = _get_test_dsn()
    if not dsn:
        pytest.skip("Set GAR_TEST_DATABASE_URL to run Phase 05 PostgreSQL integration tests.")
    pool = create_connection_pool(database_url=dsn, timeout_seconds=5.0, min_size=2, max_size=12)
    apply_migrations(pool)
    reset_local_data(pool)
    yield pool
    pool.close()


def test_postgres_concurrent_budget_pool_no_overshoot_and_500_agent_capacity(pg_pool: Any) -> None:
    registry = PostgresAgentRegistry(pg_pool)
    registry.seed_profiles()
    store = PostgresPersistenceRepository(pg_pool)
    seed_fixture_principals(store)
    inventory_store = PostgresInventoryRepository(pg_pool)
    telemetry_store = PostgresTelemetryRepository(pg_pool)
    assurance_store = PostgresAssuranceRepository(pg_pool)
    incident_store = PostgresIncidentRepository(pg_pool)
    cost_store = PostgresCostAndCapacityRepository(pg_pool)
    expense_store = PostgresExpenseStore(pg_pool)
    expense_store.seed_claims(default_seed_claims())

    settings = Settings(
        environment="test",
        database_url=_get_test_dsn(),  # type: ignore[arg-type]
        auto_execute_runs=False,
        run_recovery_on_startup=False,
    )
    app = create_app(
        settings,
        registry=registry,
        store=store,
        expense_store=expense_store,
        telemetry=StructuredTelemetryLogger(
            service_name="gar-pg-p05-test",
            build_version=settings.build_version,
            telemetry_store=telemetry_store,
        ),
        inventory_store=inventory_store,
        telemetry_store=telemetry_store,
        assurance_store=assurance_store,
        incident_store=incident_store,
        cost_store=cost_store,
        breaker_registry=CircuitBreakerRegistry(store=incident_store),
    )

    with TestClient(app) as client:
        # 1. Configure a hard pool budget: 500 tokens & $0.01 max
        pool_resp = client.post(
            "/v1/cost/budgets",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "pool_id": "pool_concurrent_pg",
                "scope_type": "PROFILE",
                "scope_id": "expense_assistant",
                "max_tokens": 500,
                "max_estimated_cost_usd": 0.01,
            },
        )
        assert pool_resp.status_code == 200

        svc = app.state.runtime.cost_service
        assert svc is not None
        now = datetime.now(timezone.utc)

        # Launch 12 parallel workers each asking for 100 tokens + $0.002 -> at most 5 fit
        def _worker(idx: int) -> tuple[bool, str | None, str]:
            _, rsv, ok, reason = svc.reserve_budget(
                pool_id="pool_concurrent_pg",
                run_id=f"run_worker_{idx}",
                tokens_requested=100,
                cost_requested_usd=0.002,
                now=now,
            )
            return ok, (rsv.reservation_id if rsv else None), reason

        with ThreadPoolExecutor(max_workers=12) as pool_exec:
            outcomes = list(pool_exec.map(_worker, range(12)))

        wins = [o for o in outcomes if o[0]]
        losses = [o for o in outcomes if not o[0]]
        assert len(wins) == 5
        assert len(losses) == 7

        mid_pool = client.get(
            "/v1/cost/budgets/pool_concurrent_pg",
            headers={"X-GAR-Dev-Principal": "ops_001"},
        ).json()
        assert mid_pool["reserved_tokens"] == 500
        assert mid_pool["reserved_cost_usd"] == pytest.approx(0.01, abs=1e-6)

        # Refund 2 failed worker reservations & settle 3 -> frees 200 tokens / $0.004
        for idx, (_, rid, _) in enumerate(wins):
            assert rid is not None
            if idx < 2:
                svc.settle_or_refund_budget(
                    reservation_id=rid, actual_tokens=0, actual_cost_usd=0.0, refund=True, now=now
                )
            else:
                svc.settle_or_refund_budget(
                    reservation_id=rid, actual_tokens=90, actual_cost_usd=0.0018, refund=False, now=now
                )

        end_pool = client.get(
            "/v1/cost/budgets/pool_concurrent_pg",
            headers={"X-GAR-Dev-Principal": "ops_001"},
        ).json()
        assert end_pool["reserved_tokens"] == 0
        assert end_pool["consumed_tokens"] == 270
        assert end_pool["consumed_cost_usd"] == pytest.approx(0.0054, abs=1e-6)

        # 2. Repeatable 500-agent + telemetry + usage scale benchmark with PostgreSQL EXPLAIN plans
        bench = client.post(
            "/v1/capacity/benchmark",
            headers={"X-GAR-Dev-Principal": "ops_001"},
            json={
                "repeats": 5,
                "seed_scale_data": True,
                "telemetry_event_count": 1000,
                "usage_event_count": 1000,
            },
        )
        assert bench.status_code == 200
        data = bench.json()
        assert data["dataset_counts"]["inventory_assets"] >= 500
        assert data["dataset_counts"]["telemetry_records"] >= 1000
        assert data["dataset_counts"]["usage_records"] >= 1000
        assert len(data["request_mix"]) >= 4
        assert len(data["query_plans"]) == 3
        assert all(p["uses_index_scan"] is True for p in data["query_plans"])
        assert len(data["known_limits"]) >= 3
