# Phase 05 / Stage 09–10 Repeatable Synthetic Capacity & Query Plan Benchmark Report

**Generated from live local execution (`capacity_benchmark_results.json`):** `warmup_repeats = 4`, `repeats = 30` (`c=1`) / `32` (`c=4, 8, 16`), `percentile_method = nearest_rank_no_interpolation`  
**Raw Sample Artifact:** [`docs/quality/capacity_benchmark_results.json`](capacity_benchmark_results.json) (preserves all raw measured latencies per operation for independent recomputation)

## 1. Environment, Concurrency & Dataset Scope

- **Platform:** `Windows-10-10.0.26300-SP0` (`12` CPUs)
- **Runtime:** Python `3.10.11`, FastAPI/psycopg (`storage_mode: postgresql`, pool `max_size=20`)
- **Database:** PostgreSQL `16.8` (`gar-pg-dev` single-node local container on `127.0.0.1:5432`)
- **Execution Modes:**
  - Sequential loop (`concurrency = 1`, `warmup_repeats = 4`, `measured_count = 30`, warm local cache after seeding).
  - Concurrent worker pool (`concurrency = 4, 8, 16`, `ThreadPoolExecutor(max_workers=c)`, `warmup_repeats = 4`, `measured_count = 32`).
  - Concurrent multi-worker budget-pool lock contention (`12` threads) is verified separately in [`test_phase05_cost_and_capacity_postgres.py`](../../tests/integration/test_phase05_cost_and_capacity_postgres.py).
- **Distinct Scale Quantities (Never Conflated):**
  - `fleet_inventory_assets`: **501** synthetic catalog records across 6 domains (`500` seeded + `1` vertical E2E test record; `OBSERVED_ONLY` vs. `ONBOARDED_RUNTIME`)
  - Active executable `agent_registry` profiles: **2** seeded synthetic profiles (`expense_assistant@v1`, `expense_reader@v1`)
  - `telemetry_records`: **1,000** synthetic records (`gar.telemetry.v2`, redacted)
  - `usage_ledger`: **1,000** synthetic records (mixed `PROVIDER_REPORTED` Gemini calls with `price-ref-v1` + `UNMEASURED` scripted calls with `UNKNOWN` cost)
  - Live external SaaS/vendor agents: **0**

## 2. Measured Request Mix Latencies (`c=1, 4, 8, 16`, `nearest_rank_no_interpolation`)

| Query / Operation | Concurrency | Warmup | Measured | Errors | Throughput (req/s) | P50 (ms) | P95 (ms) | Max (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `inventory_filtered_paginated_50` (`domain=finance`, `limit=50`) | 1 | 4 | 30 | 0 | `64.73` | `14.699` | `20.456` | `21.795` |
| `telemetry_window_summary` (`24h` window) | 1 | 4 | 30 | 0 | `30.71` | `31.985` | `36.796` | `49.126` |
| `cost_per_profile_summary` (`24h` window, bounded `5000` rows) | 1 | 4 | 30 | 0 | `39.19` | `25.087` | `29.691` | `31.538` |
| `operational_scorecard_rows` | 1 | 4 | 30 | 0 | `153.01` | `6.157` | `9.241` | `9.637` |
| `inventory_filtered_paginated_50_c4` (`domain=finance`, `limit=50`) | 4 | 4 | 32 | 0 | `99.21` | `36.167` | `60.293` | `71.645` |
| `inventory_filtered_paginated_50_c8` (`domain=finance`, `limit=50`) | 8 | 4 | 32 | 0 | `93.13` | `77.341` | `127.713` | `132.250` |
| `inventory_filtered_paginated_50_c16` (`domain=finance`, `limit=50`) | 16 | 4 | 32 | 0 | `104.19` | `126.958` | `182.995` | `190.041` |
| `cost_per_profile_summary_c4` (`24h` window, bounded `5000` rows) | 4 | 4 | 32 | 0 | `50.67` | `76.092` | `96.484` | `101.632` |

*Note:* If `run_capacity_benchmark` is invoked with `repeats < 30` (e.g., smoke check), `p95_ms` is returned as `null` (`UNAVAILABLE_INSUFFICIENT_SAMPLES`) rather than interpolated.

## 3. PostgreSQL Query Plan Verification (`EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)`)

Recorded under **both** the natural PostgreSQL planner (`enable_seqscan = ON`) and forced index-compatibility mode (`SET LOCAL enable_seqscan = OFF`) at synthetic `501`/`1,000`-row cardinality:

| Target Index | Natural Planner (`enable_seqscan = ON`) | Natural Index Scan | Forced (`enable_seqscan = OFF`) | Forced Index Scan |
|---|---|---:|---|---:|
| `ix_fleet_inventory_tenant_domain_crit` | `Limit -> Index Scan` (`0.226 ms`) | `true` | `Limit -> Index Scan` (`0.194 ms`) | `true` |
| `ix_telemetry_tenant_event_time` | `Limit -> Incremental Sort -> Index Scan` (`0.207 ms`) | `true` | `Limit -> Incremental Sort -> Index Scan` (`0.266 ms`) | `true` |
| `ix_usage_ledger_tenant_time` | `Aggregate -> Seq Scan` (`0.608 ms`) | `false` | `Aggregate -> Bitmap Heap Scan -> Bitmap Index Scan` (`0.553 ms`) | `true` |

At `1,000` rows in `usage_ledger`, the natural PostgreSQL planner selects `Aggregate -> Seq Scan` (`0.608 ms`) because a sequential scan is cheaper than random index heap fetches at tiny table sizes; `SET LOCAL enable_seqscan = OFF` confirms the `ix_usage_ledger_tenant_time` index plan (`Bitmap Heap Scan -> Bitmap Index Scan`) is valid when table cardinality grows.

## 4. Known Limits & Non-Claims

- Measures a single-node local PostgreSQL container (`16.8`) on a developer workstation with warm cache and synthetic fixtures (`501` catalog records, `1,000` telemetry rows, `1,000` usage rows) at `concurrency = 1, 4, 8, 16`; developer-laptop timings are not a production SLA guarantee and do not measure distributed multi-region throughput or `500` live external provider integrations.
- `GET /v1/cost/summary` bounds per-window usage scans to `5,000` rows per query; higher event volumes should push SQL group-by rollup or narrower `created_after`/`created_before` windows cleanly within PostgreSQL before adding external analytics infrastructure.
- Reproducible via `POST /v1/capacity/benchmark` (`repeats=30`, `tests/integration/test_phase09_evaluation_validity_and_scale.py`).
