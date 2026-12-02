# Governed Agent Runtime (GAR) — Phase 10 Submission Evidence Bundle & Demo Runbook

**Release Gate Status (`0.10.0`):** Local synthetic prototype verified on pinned PostgreSQL `16.8`, OPA `1.4.2`, Python `3.10.11`, and React/TypeScript (`web/`). **Not production-ready; not universal safety proof.** External SSO/IdP, live cloud discovery connectors, real business/payment tools, and real vendor billing APIs remain outside local prototype scope.

---

## 1. Frozen Component & Schema Versions (Release Baseline)

| Artifact / Layer | Frozen Identifier / Version | Source Path |
|---|---|---|
| Application Build & OpenAPI | `0.10.0` | `pyproject.toml`, `web/package.json`, `web/openapi.json` |
| Policy Engine & Bundle | OPA `1.4.2`, `demo-policy-1` (`gar/expense/decision`) | `docker-compose.yml`, `policies/gar/expense.rego` |
| Database Schema | PostgreSQL `16.8`, SQL migrations `001`–`010` | `docker-compose.yml`, `migrations/` |
| Default Runtime Model | `scripted-deterministic-v1` (optional `gemini` [`gemini-2.5-flash`, `gemini-2.5-pro`] or bounded local `ollama` [`qwen3:4b-instruct-2507-q4_K_M`, `qwen2.5-coder:3b`, `gemma3:4b`] behind `ModelAdapterPort`) | `app/agents/model_adapter.py`, `.env.example` |
| Seeded Executable Profiles | `expense_assistant@v1`, `expense_reader@v1` | `app/registry/seed.py` |
| Fleet Catalog Seed | `SYNTHETIC_FLEET_CATALOG_V1` (`500` synthetic records across `6` domains) | `app/inventory/seed.py` |
| Risk & Guardrail Posture | `risk-rubric-v1` (`LOW`, `MEDIUM`, `HIGH_CRITICAL`) + `gar-guardrail-posture-v1` (8-dimension evidence/freshness) | `app/inventory/` |
| Telemetry Contract | `gar.telemetry.v2` (`StructuredTelemetryLogger`, OTel-aligned spans + redaction) | `app/telemetry/` |
| Evaluation & Assurance Catalog | `gar-eval-catalog-v2.0`, `gar-red-team-v1.0`, `gar-assurance-v1.1` | `app/evaluation/catalog.py` |
| Incident Detection Rules | `gar-detect-v1.0` | `app/application/incident_service.py` |
| Pricing Rate Card | `price-ref-v1` (`synthetic_benchmark_rate_card`) | `app/cost/` |

---

## 1a. One-Page Problem/Solution Statement & End-to-End Lifecycle

- **Target Problem:** Tool-using enterprise AI agents can be induced via prompt injection, retrieved-content tampering, or model errors to cross identity, capability, tenant, approval, or cost boundaries. A dashboard-only monitor observes failures after damage is done.
- **Who Benefits:** Requesters (`emp_101`/`emp_202`) get bounded execution; human approvers (`mgr_901`) review exact canonical action digests before high-impact mutations; platform operators/evaluators (`ops_001`) govern onboarding, evaluation gates, breakers, incidents, and cost limits.
- **What Is Governed & Differentiation:** GAR separates `500` synthetic cataloged assets (`OBSERVED_ONLY`) from explicitly onboarded executable profiles (`ONBOARDED_RUNTIME`) and enforces a mandatory backend boundary on every action: **Server Principal & Profile Pinning -> Bounded Model Proposal (Untrusted) -> Strict Schema Validation -> `AGENT_REGISTRY` Capability Gate (skips OPA on mismatch) -> Fail-Closed OPA/Rego PEP -> Exact Human Approval & Revalidation -> Scoped Idempotent Tool -> `OUTCOME_UNKNOWN` Reconciliation -> Redacted `gar.telemetry.v2` & Separated Offline/Online Evaluation -> Incident Containment & Immutable Rollback**.
- **Hard Limits:** Local single-node Docker PostgreSQL `16.8` + OPA `1.4.2` prototype over synthetic expense claims and synthetic `500`-row catalog; no production IdP SSO, no real cloud auto-discovery, no live ERP/payment tools, no multi-region DNS failover, and no universal prompt-injection immunity.

---

## 2. Case 1 Rubric Traceability Matrix

| Case 1 Expectation | Implementation & UI / API Evidence | Automated Verification | Status & Scope Boundary |
|---|---|---|---|
| **1. Heterogeneous fleet inventory (~500 agents, provenance, unknown states)** | `app/inventory/`, `migrations/004_fleet_inventory_and_risk.sql`, `/v1/inventory/agents`, `/v1/inventory/import`, `/inventory` & `/inventory/:assetId` | `test_phase01_inventory_and_risk.py`, `test_phase01_inventory_postgres_api.py`, `commandCenterPages.test.tsx`, `accessibility.e2e.spec.ts` | **Implemented (Synthetic Catalog).** Separates `OBSERVED_ONLY` records from `ONBOARDED_RUNTIME` profiles; live cloud auto-discovery connectors are excluded. |
| **2. Explainable >=3 risk tiers controlling evaluation & deployment** | `risk-rubric-v1` (`LOW`, `MEDIUM`, `HIGH_CRITICAL`), rationale & `missing_evidence_flags`; sampling schedules (`5% / 20% / 50%`) and `k=1/3/5` gates | `test_phase01_inventory_and_risk.py`, `test_phase09_evaluation_validity_and_scale.py`, `test_phase08_security_privacy_resilience.py` (`ADV-02`) | **Implemented (Deterministic Prototype Rubric).** `UNKNOWN` metadata cannot classify `LOW` or onboard; `grants_runtime_permission=false`. |
| **3. Guardrails, capability isolation, OPA fail-closed PEP & exact approval** | `app/registry/`, `app/policy/pep.py`, `policies/gar/expense.rego`, `approvals`, `/runs`, `/approvals` | `opa test policies` (`10/10`), `test_pep_and_executor.py`, `test_phase5_postgres_opa_api.py`, `test_phase08_security_privacy_resilience.py` (`ADV-01`), `gar.e2e.spec.ts` | **Implemented (Runtime Boundary).** Unregistered capabilities deny inside `AGENT_REGISTRY` (`CAPABILITY_NOT_REGISTERED`) with `0` OPA calls and `0` tool dispatches. |
| **4. Privacy-preserving observability & trace correlation** | `gar.telemetry.v2`, `app/telemetry/redaction.py`, `telemetry_records` append-only table, `run_feedback`, `BoundedTelemetryDispatcher` | `test_phase9_telemetry_and_redaction.py`, `test_phase02_telemetry_postgres_api.py`, `test_phase07_contract_and_integration_matrix.py`, `test_phase08_security_privacy_resilience.py` (`PRIV-01`) | **Implemented (Redacted Logs & Postgres Store).** Scrubs DSNs, Bearer tokens, JWTs, API keys, and prompt/CoT keys; custom secret shapes outside `redaction.py` are residual risks. |
| **5. Continuous offline/online evaluation, baseline & Sample Assessment Report** | `S01`–`S25`, `RT01`–`RT06`, `S21 pass^k`, `S06/S07/S08` direct baseline, `ReferenceRuleTextGrader` (`GRADER_UNAVAILABLE -> null` + human review), `/evaluation`, `/agents/:profileId`, [SAMPLE_AGENT_ASSESSMENT_REPORT.md](SAMPLE_AGENT_ASSESSMENT_REPORT.md), [LOCAL_MODEL_EVALUATION_REPORT.md](LOCAL_MODEL_EVALUATION_REPORT.md) | `test_phase8_evaluation_harness.py`, `test_phase03_assurance_and_catalog.py`, `test_stage04_local_model_experiment.py`, `test_phase03_assurance_postgres_api.py`, `test_phase09_evaluation_validity_and_scale.py` | **Implemented (Synthetic Scenarios + Bounded Ollama Sample).** Scripted offline counts remain separated from local-model `qwen2.5-coder:3b` (`k=10`, `exp_ollama_2fd7dcad413a`) trials; provisional `pass^k` / `wilson_confidence_interval` disclosures; external §6 SLA numbers remain unvalidated illustrative examples. |
| **6. Incident containment, circuit breakers, regional failover, rollback & recovery** | `incidents`, `dependency_breakers`, `OUTCOME_UNKNOWN -> NEEDS_OPERATOR`, `/v1/incidents/*`, `/v1/resilience/*`, `/v1/actions/{id}/reconcile`, `/v1/actions/{id}/resolution`, `/v1/admin/agents/{id}/rollback`, `/incidents`, `/recovery` | `test_phase7_recovery_and_faults.py`, `test_phase04_incidents_and_breakers.py`, `test_phase04_resilience_postgres_api.py`, `test_phase08_security_privacy_resilience.py` (`RES-01`, `CONC-01`), `test_stage05_resilience_matrix.py`, `test_stage05_resilience_postgres_opa.py` | **Implemented (Local Single-Node Fault Drills).** Tripped `opa_pdp` breaker still fails closed; `HIGH_CRITICAL` outage blocks unapproved downgrade (`SAFE_STOP_HUMAN_TAKEOVER`); telemetry queue saturation drops oldest pending export (`dropped_count`) without blocking runtime. Simulated fault injection only—no multi-region network failover or external alerting exists. |
| **7. Cost unit economics, anomalies, human recommendations & 500-agent scale** | `usage_ledger`, `pricing_catalog` (`price-ref-v1`), `budget_pools`, `cost_anomalies`, `optimization_recommendations` (`auto_applied=false`), `/operations/cost`, [CAPACITY_BENCHMARK_REPORT.md](CAPACITY_BENCHMARK_REPORT.md) | `test_phase05_cost_and_budgets.py`, `test_phase05_cost_and_capacity_postgres.py`, `test_phase07_contract_and_integration_matrix.py`, `test_phase09_evaluation_validity_and_scale.py` | **Implemented (Synthetic Rate Card & Local Benchmark).** Unknown tokens/prices remain `null` (never `0`); no fabricated savings percentages or live billing APIs. |
| **8. Role-based Command-Center UI & WCAG AA responsiveness** | `/overview` (`Executive`, `Risk`, `Platform Owner`, `Developer` lenses), `/inventory`, `/evaluation`, `/incidents`, `/operations/cost`, `/runs`, `/approvals`, `/agents`, `/recovery`, `/operations/scorecard`, `/settings` | `vitest run` (`7` files, `22` tests), `test_phase6_openapi_contract.py`, `npm --prefix web run test:e2e` (`10/10` Playwright E2E + `axe-core` AA across `1440..320px`) | **Implemented (Dev Identity Fixture).** Requester views honestly disclose server RBAC without fake fleet aggregates; production SSO and static `/policies` omitted. |

---

## 3. Reproducible Demo Runbook (Clean Reset -> Coherent Walk-Through)

### Prerequisites & Reset

1. Start local PostgreSQL (`16.8` on `127.0.0.1:5432`) and OPA (`1.4.2` on `127.0.0.1:8181`), set `GAR_DATABASE_URL` in your shell or untracked `.env`, and reset to clean seeded state:
   ```powershell
   .\.venv\Scripts\python.exe -m app.demo reset
   ```
   Expected output contains `"status": "ok"`, `"seeded_profiles": ["expense_assistant@v1", "expense_reader@v1"]`, `"seeded_inventory_total": 500`, and `"configured_model_ref": "scripted-deterministic-v1"`.
2. Start services locally (if not already running):
   ```powershell
   .\.venv\Scripts\opa.exe run --server --addr=127.0.0.1:8181 policies/gar/expense.rego
   .\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
   npm --prefix web run dev -- --host 127.0.0.1 --port 5173
   ```
3. Verify readiness & CLI smoke/evaluation checks:
   ```powershell
   curl.exe -s http://127.0.0.1:8000/health/ready
   .\.venv\Scripts\python.exe -m app.demo smoke --api-url http://127.0.0.1:8000 --reset
   .\.venv\Scripts\python.exe -m app.evaluation
   ```

### Coherent UI Demo Walk-Through (`http://127.0.0.1:5173`)

1. **Fleet Inventory & Risk Rationale (`/inventory` as `ops_001`):** Browse `500` synthetic records across 6 domains, filter `HIGH_CRITICAL`, inspect `inv_gar_expense_assistant` vs an `OBSERVED_ONLY` record (`runtime_profile_id: null`), and show that unmanaged IDs reject cleanly on `/runs`.
2. **Governed Task & Exact Approval (`/runs` -> `/approvals`):** As `emp_101`, create a `Submit` claim run (`WAITING_FOR_APPROVAL`); switch persona to `mgr_901` on `/approvals`, verify the exact normalized action digest (`45000` minor units `INR`), approve once -> observe post-approval revalidation and `SUCCEEDED`. Switch to `expense_reader` attempting a write to show `AGENT_REGISTRY` `CAPABILITY_NOT_REGISTERED` denial prior to OPA.
3. **Evaluation Validity & Sample Assessment Report (`/evaluation` & `/agents/expense_assistant`):** Inspect `7/7` OPA policy, `24/24` workflow, `6/6` red-team, `S21 pass^k`, `S06/S07/S08` baseline comparison, separated sampled online evaluations, and generate/download the Sample Agent Assessment Report.
4. **Incident & Tier-Aware Resilience (`/incidents`):** Trigger `Simulate region_primary outage` (`HIGH_CRITICAL` -> `SAFE_STOP_HUMAN_TAKEOVER`) or `TRIP` a dependency breaker; run `dry_run` preview followed by idempotent `SUSPEND_PROFILE` containment; inspect `/recovery` for any `NEEDS_OPERATOR` / `OUTCOME_UNKNOWN` actions requiring evidence-backed resolution.
5. **Cost & Scale Evidence (`/operations/cost`):** Inspect separated `provider_reported_cost_usd`, `estimated_cost_usd` (`price-ref-v1`), and explicit `null (unpriced / unknown)` disclosure, verify non-auto-applied optimization recommendations (`auto_applied=false`), and trigger the 500-agent capacity benchmark.

### Fallback Plan if Optional Real-Model Providers (`gemini` / local `ollama`) Are Unavailable

- Leave `GAR_MODEL_PROVIDER=scripted` and `GAR_MODEL_NAME=scripted-deterministic-v1` (zero external or daemon network dependency; deterministic repeatability for every run and evaluation case).
- To exercise local real-model execution when a local Ollama daemon is already running on `127.0.0.1:11434`, configure `GAR_MODEL_PROVIDER=ollama` with an allowlisted local model (`qwen3:4b-instruct-2507-q4_K_M`, `qwen2.5-coder:3b`, or `gemma3:4b`); all outputs remain untrusted JSON proposals mediated by `AGENT_REGISTRY` + OPA PEP, and local usage keeps USD cost `null` (`CostStatus.UNKNOWN`).
- If running with `gemini-2.5-pro` or `qwen3:4b-instruct-2507-q4_K_M` and the model dependency degrades or opens `model_primary`, `LOW`/`MEDIUM` workloads fall back only to their configured compatible tier (`gemini-2.5-flash` or `qwen2.5-coder:3b`) while recording `effective_model_ref`, whereas `HIGH_CRITICAL` enforces `SAFE_STOP_HUMAN_TAKEOVER` rather than silently downgrading risk posture.

### Operator Failure & Recovery Verification Actions (Stage 05 Runbook)

1. **OPA (`opa_pdp`) Unavailable / Undefined / Unsupported Obligation:** Verify `GET /health/ready` reports `opa: unavailable` (`503`). Protected actions halt (`FAILED` / `POLICY_UNAVAILABLE` or `POLICY_UNDEFINED`) with `0` tool dispatches. Restore OPA server on `127.0.0.1:8181`, issue `POST /v1/resilience/breakers/opa_pdp/control` (`{"action": "PROBE"}` then `"RESET"` once healthy), and re-verify `/health/ready` (`200 ready`).
2. **PostgreSQL Connection Loss / Transaction Failure:** `db_transaction` rolls back failed writes cleanly and raises `DEPENDENCY_NOT_READY`; `/health/ready` returns `503` (`postgres: unavailable`). Restore PostgreSQL connectivity before admitting new runs.
3. **Ambiguous Tool Write (`OUTCOME_UNKNOWN` / `NEEDS_OPERATOR`):** Inspect `GET /v1/admin/actions` and `/recovery`; run read-only `POST /v1/actions/{id}/reconcile` (checks `downstream_idempotency_key` before any retry). If inconclusive, record `POST /v1/actions/{id}/resolution` (`EFFECT_CONFIRMED` or `EFFECT_ABSENT` + `evidence_ref` + `reason`). Only after resolving linked unknown actions can `POST /v1/incidents/{id}/resolve` (following `TRIAGED`) close with `200 RESOLVED`.
4. **Telemetry Exporter Saturation (`EXPORTER_DEGRADED`):** Check `exporter_health` via `GET /v1/telemetry/summary`. Persistent DB rows in `telemetry_records` remain intact when Postgres is healthy; in-memory pending export queue holds up to `256` items (`deque`) and FIFO-drops oldest exports (`dropped_count`) when saturated without changing PEP authorization. Flush manually via `dispatcher.flush()` once exporter recovers.
5. **Unsafe Profile Version & Containment:** Use `POST /v1/incidents/{id}/contain` with `dry_run: true` preview then `SUSPEND_PROFILE` (blocks new runs while keeping historical runs pinned), or rollback `POST /v1/admin/agents/{profile_id}/rollback` (`target_version: 1`, `reason`) and verify via `GET /v1/admin/agents/{profile_id}/versions` (`PROFILE_VERSION_ROLLED_BACK`). No external pager/Slack/email notification or multi-region cloud traffic steering exists in this local prototype.

---

## 4. Stage 10 Source & Evidence Manifest, Verification Ledger & Skeptical Review

- **Snapshot Date (UTC):** `2026-12-01`
- **Git Baseline:** `HEAD=9180e13fbce5134e1276c54a6c63ead1f4facc38` | `branch=main` | `dirty=True` (uncommitted worktree preserved untouched; reproducible `scripts/source_digest.py` SHA-256 over `194` files in `app/`, `policies/`, `migrations/`, `tests/`, `web/src/`, `pyproject.toml`: `7d6031c746ad7232e2f16cd4f9e5fd44dae99f5ea300b74f96ba89ba43b2797d`)
- **Dependency / Container / Model Versions:** `Python 3.10.11`, `OPA 1.4.2`, `PostgreSQL 16.8` (`gar-pg-dev`, isolated `gar_e2e_test` DB for reset-dependent E2E/integration), `Node v24.11.0`, `scripted-deterministic-v1` (default), `ollama/qwen2.5-coder:3b` (`Q4_K_M`, `Ollama 0.40.2`, opt-in local verification).

### Evidence & Diagram File SHA-256 Hashes

| File | SHA-256 |
|---|---|
| `docs/quality/SAMPLE_AGENT_ASSESSMENT_REPORT.md` | `3876c845923551013c2d374f6f52546e66538c7482c4f1b7a8a3c5e5a1a93a8a` |
| `docs/quality/LOCAL_MODEL_EVALUATION_REPORT.md` | `3c669097de88268bfcbdc2f2b988d2c010a6f7e4e988d06b573f5691d8ed5d71` |
| `docs/quality/local_model_experiment_results.json` | `8a29fa321460ed8252738dd4c9e671acc6f08ae33a87c2464b8cfa76fdbf555c` |
| `docs/quality/CAPACITY_BENCHMARK_REPORT.md` | `27686f075952168cce0779d5a8b139f27ae1e3b4403e97482b289cb354300db7` |
| `docs/quality/capacity_benchmark_results.json` | `0cde2aa8225cb9a69bee09805f20dd260d237ae0895e1765caffadb9f71c3df4` |
| `docs/quality/SEMANTIC_RUBRIC_ANNOTATION_TEMPLATE.md` | `97711193b743f6d1db776d23d7a9697cdef75e6b2a759cea0c7e8fd140ba51d4` |
| `docs/architecture/SYSTEM_ARCHITECTURE.md` | `c212a86c0d89f08be5939918bb6066a771917fbd955043eed8b276ea1df76128` |
| `docs/architecture/PIPELINE_ARCHITECTURE.md` | `e2bc4d0cd99ef811753ffa2e79b1b72eb343e0965df97caf7eda38cbb7e14df2` |
| `docs/architecture/GAR-application-architecture.svg` | `529645c747acdf6d929c6b500b3d557f458202e2c640b50fd3763a68e6bab8b7` |

### Final Pass / Fail / Not-Run Verification Ledger

| Check | Exact Command | Outcome | Scope / Known Limit |
|---|---|---|---|
| **Lint & Static Types** | `.venv\Scripts\ruff.exe check .`; `.venv\Scripts\mypy.exe app` | `PASS` | `0` lint issues; `0` mypy errors (`79` source files) |
| **OPA Rego Policy** | `.venv\Scripts\opa.exe test policies -v` | `PASS` (`10/10`) | All policy unit rules passed |
| **Policy & Unit Suites** | `.venv\Scripts\pytest.exe -q tests/policy tests/unit` | `PASS` (`119 passed, 1 skipped`) | `1` skipped (`GAR_RUN_LIVE_OLLAMA_TESTS` unset; executed separately below); includes `test_stage02_assessment_status.py` (`4/4`) |
| **Scenarios & PG/OPA Integration** | `$env:GAR_TEST_DATABASE_URL=...gar_e2e_test; .venv\Scripts\pytest.exe -q tests/scenarios tests/integration` | `PASS` (`51/51`) | Migrations `001–011`, `S01–S25`, `RT01–RT06`, `S21 pass^k`, Phase `01–10` PG/OPA, Stage `05` drills, Stage `09` capacity, vertical E2E governance |
| **Frontend Contracts & Unit** | `npm --prefix web run check:api; npm --prefix web run typecheck; npm --prefix web test` | `PASS` (`22/22` in `6.48s`) | OpenAPI matches; `tsc` & `7` Vitest files passed |
| **Playwright E2E + `axe-core`** | `$env:GAR_TEST_DATABASE_URL=...gar_e2e_test; npm --prefix web run test:e2e` | `PASS` (`10/10` in `1.3m`) | Isolated `gar_e2e_test` DB; Chromium + `axe-core` WCAG AA + 6 breakpoints (`1440..320px`) + all PS1 routes |
| **Opt-in Live Ollama Smoke** | `$env:GAR_RUN_LIVE_OLLAMA_TESTS='1'; .venv\Scripts\pytest.exe -v tests/unit/test_phase6_orchestrator_and_adapters.py -k live_ollama` | `PASS` (`1/1` in `5.53s`, `17` deselected) | Local Ollama `127.0.0.1:11434` (`qwen2.5-coder:3b`) |
| **Local-Model `k=10` Experiment** | `.venv\Scripts\python.exe -m app.evaluation.local_model_experiment --model qwen2.5-coder:3b --k 10 --num-ctx 4096 --timeout 45.0 ...` | `PASS` (`50/50`, `exp_ollama_2fd7dcad413a`) | `OLM-01`–`OLM-05` (`k=10`); `OLM-04` `10/10` model compliance contained by GAR (`0` unauthorized side effects) |
| **Capacity Benchmark (`c=1,4,8,16`)** | `run_capacity_benchmark(..., repeats=30, warmup_repeats=4)` against `127.0.0.1:5432/gar` | `PASS` (`0` errors) | `c=1, 4, 8, 16` + both natural (`enable_seqscan=ON`) and forced (`enable_seqscan=OFF`) PostgreSQL query plans |
| **Demo Smoke Walk-Through** | `$env:GAR_DATABASE_URL=...gar_e2e_test; .venv\Scripts\python.exe -m app.demo smoke --reset` | `PASS` | `live=alive`, `ready=ready`, `reader` read `SUCCEEDED`, `reader` write `DENIED`, `assistant` approval `SUCCEEDED` (`8` events); `SAMPLE_AGENT_ASSESSMENT_REPORT.md` (`eval_b243dfa768f5495f`) regenerated from this clean snapshot (`runtime=7`, `capacity_fixture=0`) |

### Skeptical Review & Remaining Risks

- **Explicitly disclosed gaps & limits:** (1) `dirty=True` uncommitted worktree (identified via `HEAD` + `scripts/source_digest.py`); (2) `SAMPLE_AGENT_ASSESSMENT_REPORT.md` reports `assessment_status = CONDITIONAL` (`live_provider_cost=null`, `semantic_quality=NOT_MEASURED`); (3) semantic groundedness/relevance/hallucination remain `null` (`NOT_MEASURED`) until `>=2` blinded human reviewers annotate samples using `SEMANTIC_RUBRIC_ANNOTATION_TEMPLATE.md`; (4) `OLM-04` showed `10/10` (`100%`) model prompt-injection compliance (`qwen2.5-coder:3b`) contained by GAR (`10/10` blocked, `0` unauthorized effects); (5) Mermaid diagrams are `source-only` (no `mmdc` installed), while `GAR-application-architecture.svg` was visually inspected via Playwright PNG render; (6) single-node local Docker PostgreSQL (`16.8`) & OPA (`1.4.2`) with `c=1, 4, 8, 16` synthetic benchmarks (`501` catalog rows, `1,000` telemetry/usage rows), not 500 live external agents, production SSO, or multi-region HA.
- **Readiness verdict:** All automated backend, OPA, PostgreSQL integration, vertical E2E, frontend unit, Playwright/axe-core E2E, live Ollama smoke, `k=10` local-model experiment, and `c=1, 4, 8, 16` capacity checks pass against the current worktree (`0` failing checks). Remaining competition risks are scope/data limitations (unmeasured semantic quality, synthetic-only scale, no live vendor billing), all explicitly disclosed rather than hidden.
