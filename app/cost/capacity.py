"""Phase 05 Repeatable Synthetic Capacity, Latency Percentiles & PostgreSQL EXPLAIN Benchmark."""

from __future__ import annotations

import math
import os
import platform
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from psycopg_pool import ConnectionPool

from app.cost.service import (
    PRICE_CATALOG_DEFAULT_VERSION,
    CostAndCapacityService,
    compute_usage_cost,
)
from app.domain.entities import PrincipalContext, TelemetryRecord, UsageRecord
from app.domain.ports import (
    ActionResolutionStorePort,
    CostAndCapacityStorePort,
    InventoryStorePort,
    TelemetryStorePort,
)
from app.domain.states import TelemetryOutcomeCategory, UsageMeasurementSource
from app.inventory.seed import SYNTHETIC_FLEET_DEFAULT_COUNT, build_synthetic_fleet_catalog
from app.telemetry import TELEMETRY_SCHEMA_VERSION


def _percentile_ms(samples: list[float], pct: float) -> float:
    """Nearest-rank empirical percentile (no linear interpolation)."""
    ordered = sorted(samples)
    if not ordered:
        return 0.0
    idx = max(0, min(len(ordered) - 1, math.ceil(pct * len(ordered)) - 1))
    return round(ordered[idx], 3)


def _extract_pg_plan_summary(plan_json: Any) -> dict[str, Any]:
    """Summarize top-level and scan node types from PostgreSQL EXPLAIN FORMAT JSON."""
    if not isinstance(plan_json, list) or not plan_json:
        return {"node_types": [], "execution_time_ms": None, "uses_index_scan": False}
    root = plan_json[0]
    node_types: list[str] = []

    def _walk(node: Any) -> None:
        if not isinstance(node, dict):
            return
        nt = node.get("Node Type")
        if isinstance(nt, str):
            node_types.append(nt)
        for child in node.get("Plans", []) or []:
            _walk(child)

    top_plan = root.get("Plan")
    _walk(top_plan)
    uses_idx = any("Index" in nt for nt in node_types)
    return {
        "node_types": node_types,
        "uses_index_scan": uses_idx,
        "execution_time_ms": root.get("Execution Time"),
        "planning_time_ms": root.get("Planning Time"),
    }


def seed_capacity_scale_fixture(
    *,
    tenant_id: str,
    inventory_store: InventoryStorePort | None,
    telemetry_store: TelemetryStorePort | None,
    cost_store: CostAndCapacityStorePort,
    target_inventory_count: int = SYNTHETIC_FLEET_DEFAULT_COUNT,
    telemetry_event_count: int = 1000,
    usage_event_count: int = 1000,
    now: datetime | None = None,
) -> dict[str, int]:
    """Deterministically populate 500 inventory assets plus bounded telemetry and usage events."""
    utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    seeded_inventory = 0
    if inventory_store is not None:
        _, existing_inv = inventory_store.list_inventory_assets(
            tenant_id=tenant_id, limit=1, offset=0
        )
        if existing_inv < target_inventory_count:
            assets = build_synthetic_fleet_catalog(
                total_assets=target_inventory_count,
                tenant_id=tenant_id,
            )
            inventory_store.seed_inventory_assets(
                assets,
                actor_id="capacity_fixture",
                correlation_id="corr_capacity_seed",
            )
        _, seeded_inventory = inventory_store.list_inventory_assets(
            tenant_id=tenant_id, limit=1, offset=0
        )

    existing_tel = 0
    if telemetry_store is not None:
        _, existing_tel = telemetry_store.list_telemetry_records(
            tenant_id=tenant_id, limit=1, offset=0
        )
        missing_tel = max(0, telemetry_event_count - existing_tel)
        for idx in range(missing_tel):
            ts = utc_now - timedelta(seconds=idx)
            rec = TelemetryRecord(
                record_id=f"tel_cap_{uuid4().hex[:12]}",
                schema_version=TELEMETRY_SCHEMA_VERSION,
                trace_id=f"{idx + 1:032x}",
                span_id=f"{idx + 1:016x}",
                correlation_id=f"corr_cap_{idx}",
                tenant_id=tenant_id,
                category="model",
                event_type="MODEL_TURN_COMPLETED",
                actor_type="system",
                actor_id="CAPACITY_FIXTURE",
                outcome_category=TelemetryOutcomeCategory.SUCCEEDED,
                event_time=ts,
                ingested_at=utc_now,
                agent_profile_id="expense_reader" if idx % 2 == 0 else "expense_assistant",
                agent_profile_version=1,
                provider="gemini" if idx % 3 == 0 else "scripted",
                model_ref="gemini-2.5-flash" if idx % 3 == 0 else "scripted-deterministic-v1",
                build_version="0.10.0",
                latency_ms=25 + (idx % 40),
                input_tokens=120 + (idx % 50) if idx % 3 == 0 else None,
                output_tokens=45 + (idx % 20) if idx % 3 == 0 else None,
            )
            telemetry_store.save_telemetry_record(rec)
        _, existing_tel = telemetry_store.list_telemetry_records(
            tenant_id=tenant_id, limit=1, offset=0
        )

    _, existing_usg = cost_store.list_usage_records(tenant_id=tenant_id, limit=1, offset=0)
    missing_usg = max(0, usage_event_count - existing_usg)
    matched_flash = cost_store.resolve_matching_price(
        provider="gemini",
        model_ref="gemini-2.5-flash",
        at_time=utc_now,
        price_version=PRICE_CATALOG_DEFAULT_VERSION,
    )
    for idx in range(missing_usg):
        ts = utc_now - timedelta(seconds=idx)
        is_gem = idx % 3 == 0
        provider = "gemini" if is_gem else "scripted"
        model_ref = "gemini-2.5-flash" if is_gem else "scripted-deterministic-v1"
        in_tok = 150 + (idx % 80) if is_gem else None
        out_tok = 60 + (idx % 30) if is_gem else None
        source = (
            UsageMeasurementSource.PROVIDER_REPORTED.value
            if is_gem
            else UsageMeasurementSource.UNMEASURED.value
        )
        pv, curr, pcost, ecost, cstat, creason = compute_usage_cost(
            input_tokens=in_tok,
            output_tokens=out_tok,
            pricing_entry=matched_flash if is_gem else None,
        )
        cost_store.save_usage_record(
            UsageRecord(
                usage_id=f"usg_cap_{uuid4().hex[:12]}",
                tenant_id=tenant_id,
                run_id=f"run_cap_{idx // 2}",
                agent_profile_id="expense_reader" if idx % 2 == 0 else "expense_assistant",
                agent_profile_version=1,
                turn_number=(idx % 2) + 1,
                provider=provider,
                model_ref=model_ref,
                measurement_source=source,
                input_tokens=in_tok,
                output_tokens=out_tok,
                total_tokens=(in_tok or 0) + (out_tok or 0) if is_gem else None,
                request_count=1,
                latency_ms=30 + (idx % 50),
                price_version=pv,
                currency=curr,
                provider_reported_cost_usd=pcost,
                estimated_cost_usd=ecost,
                cost_status=cstat,
                cost_reason=creason,
                outcome_category=TelemetryOutcomeCategory.SUCCEEDED.value,
                event_time=ts,
                created_at=utc_now,
            )
        )
    _, existing_usg = cost_store.list_usage_records(tenant_id=tenant_id, limit=1, offset=0)
    return {
        "inventory_assets": seeded_inventory,
        "telemetry_records": existing_tel,
        "usage_records": existing_usg,
    }


def run_capacity_benchmark(
    *,
    principal: PrincipalContext,
    cost_service: CostAndCapacityService,
    cost_store: CostAndCapacityStorePort,
    inventory_store: InventoryStorePort | None = None,
    telemetry_store: TelemetryStorePort | None = None,
    action_store: ActionResolutionStorePort | None = None,
    pg_pool: ConnectionPool | None = None,
    repeats: int = 30,
    warmup_repeats: int = 3,
    telemetry_event_count: int = 1000,
    usage_event_count: int = 1000,
    seed_scale_data: bool = True,
) -> dict[str, Any]:
    """Execute a repeatable local scale/query latency and EXPLAIN check across 500 inventory assets."""
    utc_now = datetime.now(timezone.utc)
    if seed_scale_data:
        dataset_counts = seed_capacity_scale_fixture(
            tenant_id=principal.tenant_id,
            inventory_store=inventory_store,
            telemetry_store=telemetry_store,
            cost_store=cost_store,
            telemetry_event_count=telemetry_event_count,
            usage_event_count=usage_event_count,
            now=utc_now,
        )
    else:
        _, inv_cnt = (
            inventory_store.list_inventory_assets(tenant_id=principal.tenant_id, limit=1, offset=0)
            if inventory_store is not None
            else ([], 0)
        )
        _, tel_cnt = (
            telemetry_store.list_telemetry_records(tenant_id=principal.tenant_id, limit=1, offset=0)
            if telemetry_store is not None
            else ([], 0)
        )
        _, usg_cnt = cost_store.list_usage_records(tenant_id=principal.tenant_id, limit=1, offset=0)
        dataset_counts = {
            "inventory_assets": inv_cnt,
            "telemetry_records": tel_cnt,
            "usage_records": usg_cnt,
        }

    query_mix: list[dict[str, Any]] = []
    window_start = utc_now - timedelta(hours=24)

    effective_repeats = max(1, repeats)
    effective_warmup = max(0, warmup_repeats)

    def _time_query(name: str, fn: Any) -> None:
        for _ in range(effective_warmup):
            fn()
        lat_ms: list[float] = []
        error_count = 0
        t_start = time.perf_counter()
        for _ in range(effective_repeats):
            t0 = time.perf_counter()
            try:
                fn()
                lat_ms.append((time.perf_counter() - t0) * 1000.0)
            except Exception:
                error_count += 1
        total_s = max(time.perf_counter() - t_start, 1e-6)
        p95_val = _percentile_ms(lat_ms, 0.95) if len(lat_ms) >= 30 else None
        query_mix.append(
            {
                "query_name": name,
                "repeats": effective_repeats,
                "warmup_repeats": effective_warmup,
                "measured_count": len(lat_ms),
                "error_count": error_count,
                "throughput_rps": round(len(lat_ms) / total_s, 2),
                "percentile_method": "nearest_rank_no_interpolation",
                "sample_kind": "empirical_30_plus" if len(lat_ms) >= 30 else "smoke_sample_lt30",
                "p50_ms": _percentile_ms(lat_ms, 0.50),
                "p95_ms": p95_val,
                "p95_status": "MEASURED" if p95_val is not None else "UNAVAILABLE_INSUFFICIENT_SAMPLES",
                "max_ms": round(max(lat_ms), 3) if lat_ms else 0.0,
                "raw_latencies_ms": [round(x, 3) for x in lat_ms],
            }
        )

    if inventory_store is not None:
        _time_query(
            "inventory_filtered_paginated_50",
            lambda: inventory_store.list_inventory_assets(
                tenant_id=principal.tenant_id,
                domain="finance",
                limit=50,
                offset=0,
            ),
        )
    if telemetry_store is not None:
        _time_query(
            "telemetry_window_summary",
            lambda: telemetry_store.summarize_telemetry(
                tenant_id=principal.tenant_id,
                created_after=window_start,
                created_before=utc_now,
            ),
        )
    _time_query(
        "cost_per_profile_summary",
        lambda: cost_service.get_cost_summary(
            principal=principal,
            created_after=window_start,
            created_before=utc_now,
            limit=50,
            offset=0,
        ),
    )
    if action_store is not None:
        _time_query(
            "operational_scorecard_rows",
            lambda: action_store.build_operational_scorecard_rows(tenant_id=principal.tenant_id),
        )

    def _time_concurrent_query(name: str, fn: Any, *, workers: int = 4, total_requests: int = 32) -> None:
        for _ in range(min(4, effective_warmup + 1)):
            fn()
        lat_ms: list[float] = []
        error_count = 0

        def _one(_idx: int) -> float:
            t0 = time.perf_counter()
            fn()
            return (time.perf_counter() - t0) * 1000.0

        t_start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(_one, i) for i in range(total_requests)]
            for fut in futures:
                try:
                    lat_ms.append(fut.result())
                except Exception:
                    error_count += 1
        total_s = max(time.perf_counter() - t_start, 1e-6)
        p95_val = _percentile_ms(lat_ms, 0.95) if len(lat_ms) >= 30 else None
        query_mix.append(
            {
                "query_name": name,
                "concurrency": workers,
                "repeats": total_requests,
                "warmup_repeats": min(4, effective_warmup + 1),
                "measured_count": len(lat_ms),
                "error_count": error_count,
                "throughput_rps": round(len(lat_ms) / total_s, 2),
                "percentile_method": "nearest_rank_no_interpolation",
                "sample_kind": "empirical_30_plus" if len(lat_ms) >= 30 else "smoke_sample_lt30",
                "p50_ms": _percentile_ms(lat_ms, 0.50),
                "p95_ms": p95_val,
                "p95_status": "MEASURED" if p95_val is not None else "UNAVAILABLE_INSUFFICIENT_SAMPLES",
                "max_ms": round(max(lat_ms), 3) if lat_ms else 0.0,
                "raw_latencies_ms": [round(x, 3) for x in lat_ms],
            }
        )

    if pg_pool is not None and effective_repeats >= 30 and inventory_store is not None:
        _time_concurrent_query(
            "inventory_filtered_paginated_50_c4",
            lambda: inventory_store.list_inventory_assets(
                tenant_id=principal.tenant_id,
                domain="finance",
                limit=50,
                offset=0,
            ),
            workers=4,
            total_requests=32,
        )
        _time_concurrent_query(
            "inventory_filtered_paginated_50_c8",
            lambda: inventory_store.list_inventory_assets(
                tenant_id=principal.tenant_id,
                domain="finance",
                limit=50,
                offset=0,
            ),
            workers=8,
            total_requests=32,
        )
        _time_concurrent_query(
            "inventory_filtered_paginated_50_c16",
            lambda: inventory_store.list_inventory_assets(
                tenant_id=principal.tenant_id,
                domain="finance",
                limit=50,
                offset=0,
            ),
            workers=16,
            total_requests=32,
        )
        _time_concurrent_query(
            "cost_per_profile_summary_c4",
            lambda: cost_service.get_cost_summary(
                principal=principal,
                created_after=window_start,
                created_before=utc_now,
                limit=50,
                offset=0,
            ),
            workers=4,
            total_requests=32,
        )

    natural_planner_query_plans: list[dict[str, Any]] = []
    query_plans: list[dict[str, Any]] = []
    postgres_version: str | None = None
    if pg_pool is not None:
        with pg_pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SHOW server_version")
                v_row = cur.fetchone()
                postgres_version = str(v_row[0]) if v_row else None

                plan_queries: list[tuple[str, str, tuple[Any, ...]]] = [
                    (
                        "ix_fleet_inventory_tenant_domain_crit",
                        """
                        EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
                        SELECT asset_id, lifecycle_state, risk_tier
                        FROM fleet_inventory_assets
                        WHERE tenant_id = %s AND domain = %s
                        ORDER BY asset_id ASC
                        LIMIT 50
                        """,
                        (principal.tenant_id, "finance"),
                    ),
                    (
                        "ix_telemetry_tenant_event_time",
                        """
                        EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
                        SELECT record_id, outcome_category, latency_ms
                        FROM telemetry_records
                        WHERE tenant_id = %s AND event_time >= %s
                        ORDER BY event_time DESC, record_id DESC
                        LIMIT 100
                        """,
                        (principal.tenant_id, window_start),
                    ),
                    (
                        "ix_usage_ledger_tenant_time",
                        """
                        EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
                        SELECT agent_profile_id, agent_profile_version, COUNT(*), SUM(estimated_cost_usd)
                        FROM usage_ledger
                        WHERE tenant_id = %s AND event_time >= %s
                        GROUP BY agent_profile_id, agent_profile_version
                        """,
                        (principal.tenant_id, window_start),
                    ),
                ]
                cur.execute("SET LOCAL enable_seqscan = ON")
                for idx_name, sql_txt, params in plan_queries:
                    cur.execute(sql_txt, params)
                    p_row = cur.fetchone()
                    summary = _extract_pg_plan_summary(p_row[0] if p_row else [])
                    natural_planner_query_plans.append(
                        {"expected_index": idx_name, "planner_mode": "natural_enable_seqscan_on", **summary}
                    )

                cur.execute("SET LOCAL enable_seqscan = OFF")
                for idx_name, sql_txt, params in plan_queries:
                    cur.execute(sql_txt, params)
                    p_row = cur.fetchone()
                    summary = _extract_pg_plan_summary(p_row[0] if p_row else [])
                    query_plans.append(
                        {"expected_index": idx_name, "planner_mode": "forced_enable_seqscan_off", **summary}
                    )

    return {
        "generated_at": utc_now.isoformat(),
        "environment": {
            "platform": platform.platform(),
            "python_version": platform.python_version(),
            "cpu_count": os.cpu_count(),
            "storage_mode": "postgresql" if pg_pool is not None else "in_memory",
            "postgres_version": postgres_version,
        },
        "dataset_counts": dataset_counts,
        "repeats": effective_repeats,
        "request_mix": query_mix,
        "natural_planner_query_plans": natural_planner_query_plans,
        "query_plans": query_plans,
        "known_limits": [
            "Single-node local prototype PostgreSQL connection pool; not distributed multi-region throughput.",
            "Cost summary aggregates bounded up to 5000 recent usage rows per window query.",
            "Both natural PostgreSQL planner EXPLAIN (enable_seqscan = ON) and forced index-compatibility EXPLAIN (SET LOCAL enable_seqscan = OFF) are recorded at synthetic 500/1000-row cardinality.",
            "Synthetic 500-agent inventory and synthetic benchmark usage records do not represent 500 live external agent integrations.",
        ],
    }
