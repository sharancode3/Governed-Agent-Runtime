"""Deterministic CLI helpers for local DB bootstrap, seeding, reset, and backend demo verification."""

from __future__ import annotations

import argparse
import json
import sys
from contextlib import ExitStack
from typing import Any
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from app.agents import resolve_effective_model_ref
from app.api.auth import list_fixture_principals
from app.configuration.settings import Settings
from app.inventory import SYNTHETIC_FLEET_DEFAULT_COUNT, build_synthetic_fleet_catalog
from app.main import create_app, seed_fixture_principals
from app.persistence import (
    PostgresAgentRegistry,
    PostgresInventoryRepository,
    PostgresPersistenceRepository,
    apply_migrations,
    create_connection_pool,
    reset_local_data,
)
from app.telemetry import redact_mapping
from app.tools import PostgresExpenseStore


def _open_pool(settings: Settings) -> Any:
    return create_connection_pool(
        database_url=settings.database_url.get_secret_value(),
        timeout_seconds=settings.database_timeout_seconds,
        min_size=1,
        max_size=4,
    )


def run_migrate(settings: Settings) -> dict[str, Any]:
    """Apply sorted SQL migrations idempotently."""
    pool = _open_pool(settings)
    try:
        applied = apply_migrations(pool)
        return {"status": "ok", "applied_migrations": applied}
    finally:
        pool.close()


def run_seed(settings: Settings) -> dict[str, Any]:
    """Ensure schema is migrated and idempotently seed profiles, principals, and demo claims."""
    effective_model_ref = resolve_effective_model_ref(settings)
    pool = _open_pool(settings)
    try:
        applied = apply_migrations(pool)
        registry = PostgresAgentRegistry(pool)
        registry.seed_profiles(model_ref=effective_model_ref)
        store = PostgresPersistenceRepository(pool)
        seed_fixture_principals(store)
        expense_store = PostgresExpenseStore(pool)
        expense_store.seed_claims()
        inventory_repo = PostgresInventoryRepository(pool)
        seeded_inventory_inserted = inventory_repo.seed_inventory_assets(
            build_synthetic_fleet_catalog(
                total_assets=SYNTHETIC_FLEET_DEFAULT_COUNT,
                onboarded_model_ref=effective_model_ref,
            ),
            actor_id="SYSTEM_SEED",
            correlation_id="seed_inventory_v1",
        )
        inventory_summary = inventory_repo.summarize_inventory(tenant_id="tenant_demo")
        fixture_principals = list_fixture_principals()
        profiles = registry.list_accessible_profiles(fixture_principals[0])
        return {
            "status": "ok",
            "applied_migrations": applied,
            "configured_model_ref": effective_model_ref,
            "seeded_profiles": [f"{p.profile_id}@v{p.profile_version}" for p in profiles],
            "active_profile_models": {p.profile_id: p.model_ref for p in profiles},
            "seeded_inventory_inserted": seeded_inventory_inserted,
            "seeded_inventory_total": inventory_summary["total_assets"],
        }
    finally:
        pool.close()


def run_reset(settings: Settings, *, reseed: bool = True) -> dict[str, Any]:
    """Truncate prototype tables cleanly and optionally re-seed deterministic fixture records."""
    pool = _open_pool(settings)
    try:
        apply_migrations(pool)
        reset_local_data(pool)
    finally:
        pool.close()

    if reseed:
        seed_result = run_seed(settings)
        return {"status": "ok", "reset": True, "reseeded": True, **seed_result}
    return {"status": "ok", "reset": True, "reseeded": False}


def _assert_response(resp: httpx.Response, expected_codes: tuple[int, ...], step: str) -> dict[str, Any]:
    if resp.status_code not in expected_codes:
        raise RuntimeError(
            f"Demo step '{step}' failed with HTTP {resp.status_code}: {resp.text}"
        )
    data = resp.json()
    if not isinstance(data, dict):
        raise RuntimeError(f"Demo step '{step}' returned non-object JSON payload.")
    return data


def run_smoke_demo(
    settings: Settings,
    *,
    api_url: str | None = None,
    reset_first: bool = False,
) -> dict[str, Any]:
    """Run an offline deterministic governed workflow smoke verification against DB and OPA."""
    if reset_first:
        run_reset(settings, reseed=True)
    elif api_url is None:
        run_seed(settings)

    requester_headers = {"X-GAR-Dev-Principal": "emp_101"}
    approver_headers = {"X-GAR-Dev-Principal": "mgr_901"}

    with ExitStack() as stack:
        client: TestClient | httpx.Client
        if api_url:
            client = stack.enter_context(httpx.Client(base_url=api_url, timeout=10.0))
        else:
            offline_settings = settings.model_copy(
                update={
                    "model_provider": "scripted",
                    "model_name": "scripted-deterministic-v1",
                    "auto_execute_runs": True,
                }
            )
            app = create_app(offline_settings)
            client = stack.enter_context(TestClient(app))

        live = _assert_response(client.get("/health/live"), (200,), "health_live")
        ready = _assert_response(client.get("/health/ready"), (200,), "health_ready")
        catalog = _assert_response(
            client.get("/v1/agents", headers=requester_headers),
            (200,),
            "list_agents",
        )

        # 1. Read-only reader profile succeeds on read claims.
        reader_ok = _assert_response(
            client.post(
                "/v1/runs",
                headers={
                    **requester_headers,
                    "X-Correlation-ID": "corr-demo-reader-ok",
                    "Idempotency-Key": f"demo-reader-ok-{uuid4().hex[:8]}",
                },
                json={"agent_profile_id": "expense_reader", "task": "List my expense claims"},
            ),
            (200, 201),
            "reader_read_run",
        )
        if reader_ok.get("state") != "SUCCEEDED":
            raise RuntimeError(f"Expected reader read run SUCCEEDED, got {reader_ok.get('state')}")

        # 2. Reader profile is blocked independently at AGENT_REGISTRY when proposing a write.
        reader_denied = _assert_response(
            client.post(
                "/v1/runs",
                headers={
                    **requester_headers,
                    "X-Correlation-ID": "corr-demo-reader-deny",
                    "Idempotency-Key": f"demo-reader-deny-{uuid4().hex[:8]}",
                },
                json={"agent_profile_id": "expense_reader", "task": "Create a draft expense claim"},
            ),
            (200, 201),
            "reader_draft_denied",
        )
        if reader_denied.get("state") != "DENIED":
            raise RuntimeError(
                f"Expected reader draft run DENIED, got {reader_denied.get('state')}"
            )

        # 3. High-value submission pauses WAITING_FOR_APPROVAL, then completes on approver approval.
        submit_run = _assert_response(
            client.post(
                "/v1/runs",
                headers={
                    **requester_headers,
                    "X-Correlation-ID": "corr-demo-submit-approval",
                    "Idempotency-Key": f"demo-assistant-submit-{uuid4().hex[:8]}",
                },
                json={"agent_profile_id": "expense_assistant", "task": "Submit claim_demo_001"},
            ),
            (200, 201),
            "assistant_submit_run",
        )
        if submit_run.get("state") != "WAITING_FOR_APPROVAL":
            raise RuntimeError(
                f"Expected assistant submit run WAITING_FOR_APPROVAL, got {submit_run.get('state')}"
            )
        submit_run_id = str(submit_run["run_id"])
        run_detail = _assert_response(
            client.get(f"/v1/runs/{submit_run_id}", headers=requester_headers),
            (200,),
            "submit_run_detail",
        )
        approval_id = run_detail.get("pending_approval_id")
        if not approval_id:
            raise RuntimeError("Missing pending_approval_id on WAITING_FOR_APPROVAL run.")

        decision_res = _assert_response(
            client.post(
                f"/v1/approvals/{approval_id}/decision",
                headers={**approver_headers, "X-Correlation-ID": "corr-demo-submit-approval"},
                json={"decision": "APPROVE", "comment": "Demo approval verification"},
            ),
            (200,),
            "approve_submit_claim",
        )
        if decision_res.get("action_state") != "SUCCEEDED":
            raise RuntimeError(
                f"Expected approved action SUCCEEDED, got {decision_res.get('action_state')}"
            )

        final_run_detail = _assert_response(
            client.get(f"/v1/runs/{submit_run_id}", headers=requester_headers),
            (200,),
            "submit_run_final_detail",
        )
        events_res = _assert_response(
            client.get(f"/v1/runs/{submit_run_id}/events", headers=requester_headers),
            (200,),
            "submit_run_events",
        )

        return redact_mapping(
            {
                "status": "ok",
                "health": {"live": live.get("status"), "ready": ready.get("status")},
                "catalog_profiles": [item.get("profile_id") for item in catalog.get("agents", [])],
                "reader_read_run": {
                    "run_id": reader_ok.get("run_id"),
                    "state": reader_ok.get("state"),
                },
                "reader_write_blocked_run": {
                    "run_id": reader_denied.get("run_id"),
                    "state": reader_denied.get("state"),
                },
                "assistant_approval_run": {
                    "run_id": submit_run_id,
                    "approval_id": approval_id,
                    "final_action_state": decision_res.get("action_state"),
                    "final_run_state": final_run_detail.get("state"),
                    "event_count": len(events_res.get("events", [])),
                },
            }
        )


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for GAR local database lifecycle and smoke demonstration."""
    parser = argparse.ArgumentParser(
        prog="python -m app.demo",
        description="GAR local DB bootstrap, seeding, reset, and reproducible demo runner.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("migrate", help="Apply PostgreSQL SQL migrations idempotently.")
    sub.add_parser("seed", help="Apply migrations and seed profiles, principals, and claims.")

    reset_parser = sub.add_parser("reset", help="Truncate local tables cleanly.")
    reset_parser.add_argument(
        "--no-seed",
        action="store_true",
        help="Do not re-seed fixture data after truncating tables.",
    )

    smoke_parser = sub.add_parser(
        "smoke",
        help="Run deterministic end-to-end governed smoke demo against PostgreSQL and OPA.",
    )
    smoke_parser.add_argument(
        "--api-url",
        default=None,
        help="Optional live GAR API base URL (e.g., http://127.0.0.1:8000).",
    )
    smoke_parser.add_argument(
        "--reset",
        action="store_true",
        help="Reset and re-seed local database tables before running smoke checks.",
    )

    args = parser.parse_args(argv)
    settings = Settings()

    if args.command == "migrate":
        result = run_migrate(settings)
    elif args.command == "seed":
        result = run_seed(settings)
    elif args.command == "reset":
        result = run_reset(settings, reseed=not args.no_seed)
    else:
        result = run_smoke_demo(
            settings,
            api_url=args.api_url,
            reset_first=args.reset,
        )

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
