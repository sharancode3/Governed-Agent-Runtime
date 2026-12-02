# Coding-Agent Implementation Guide

**Status:** Reconciled baseline (`0.10.0` runtime implemented) + gated Case 1 Command-Center Phase Plan (`01–10`)  
**Version:** 0.6

## 1. Purpose

Use this guide with the repository-level [`AGENTS.md`](../AGENTS.md) and the specifications indexed in [`docs/README.md`](README.md).

**Current verified baseline (`0.10.0` + Phases 01–06 + Stages 01–10 hardening):** The backend P0/P1 control plane (`migrations/001–010`, `policies/gar/`, `tests/`) and the React/TypeScript Command-Center UI (`web/`) are implemented. For current test counts, hashes, and verification ledger, see [`docs/quality/SUBMISSION_EVIDENCE_AND_RUNBOOK.md`](quality/SUBMISSION_EVIDENCE_AND_RUNBOOK.md). Historical build prompt packs remain under [`docs/prompts/ps1-command-center/README.md`](prompts/ps1-command-center/README.md) and [`docs/prompts/ps1-submission-hardening/README.md`](prompts/ps1-submission-hardening/README.md).

## 2. Required behavior

- Preserve every non-negotiable invariant in [`AGENTS.md`](../AGENTS.md) (server-derived identity, `AGENT_REGISTRY` capability gate before OPA, fail-closed OPA PEP, digest-bound approval revalidation, idempotency + `OUTCOME_UNKNOWN` reconciliation, redacted telemetry).
- Treat **Fleet Inventory records** (~500 synthetic heterogeneous catalog entries) and **Executable Runtime Profiles** (`agent_registry`) as distinct concepts: cataloged `OBSERVED_ONLY` records cannot execute through GAR unless explicitly onboarded with exact registered capabilities.
- Keep **deterministic checks/oracles**, **model-based quality graders**, **human review**, and **automated remediation** separated; never replace PEP/OPA or final-state oracles with an LLM scorer.
- Prefer the existing modular stack (FastAPI/Pydantic, PostgreSQL, OPA/Rego, explicit Python state machine, React/TypeScript/Vite); justify and pin any added dependency.
- Keep claims honest: no simulated enterprise discovery or fabricated provider pricing/metrics.

## 3. Dependency-ordered roadmap & Phase-by-Phase Acceptance Map

The core P0 runtime (`Milestones 0–5` / original Backend Phases `1–10` + Frontend Phases `0–8`) is complete. The official Case 1 command-center expansion follows this strict dependency sequence:

| Phase | Owner / Primary Layer | Dependency Prerequisites | Core Deliverables | Required Acceptance Evidence |
|---|---|---|---|---|
| **Phase 00** (Current) | Architecture / Docs | Official Case 1 PDF + existing `0.10.0` codebase | Reconcile specs, gap matrix, risk/eval definitions, minimal coherent MVP & exclusions; **zero code edits**. | Updated aligned docs + gap/conflict report approved before Phase 01. |
| **Phase 01** | `app/inventory`, `migrations/004+`, `app/api` | Phase 00 | Synthetic ~500-agent heterogeneous catalog (`OBSERVED_ONLY` vs `ONBOARDED`), import/filter/summary endpoints, deterministic 3-tier risk classification (`LOW` / `MEDIUM` / `HIGH_CRITICAL`) with conservative missing-metadata handling. | Deterministic 500-record seed idempotency test, risk-tier unit tests + explainable rationale factors, API tests blocking `OBSERVED_ONLY` execution. |
| **Phase 02** | `app/telemetry`, `app/persistence` | Phase 01 | OTel-aligned trace/span/metric attribute mapping (`gen_ai.*` + governance attributes), bounded trace query API, health/latency/error/token signal extraction preserving redaction. | Redaction & allowlist tests (`DSN`/key/prompt scrubbing), telemetry correlation across run -> PEP -> approval -> tool -> failure, query pagination tests. |
| **Phase 03** | `app/evaluation`, `app/application` | Phases 01–02 | Dual evaluation engine: offline suite (`S01–S25+` + Case 1 risk/domain cases) separated from risk-tiered sampled online evaluation, baseline comparison, bounded advisory quality metrics (groundedness/relevance/hallucination), human review queue for flagged samples, Sample Agent Assessment Report generator. | Tests proving offline vs. online separation, grader/oracle non-confusion, conservative risk-tier gating (`CAND-*` + Tier 3 stricter gate), generated Sample Assessment Report JSON/markdown artifact. |
| **Phase 04** | `app/recovery`, `app/agents`, `app/policy` | Phases 01–03 | Incident lifecycle (`DETECTED -> TRIAGED -> CONTAINED -> RESOLVED`), circuit breakers (provider/OPA/tool), configured risk-tier-aware fallback routing, graceful degradation, human takeover, and immutable profile rollback controls. | Fault-injection integration tests: incident creation/triage/containment, breaker trip/reset, Tier 3 fallback restriction, safe rollback without mutating historical run provenance. |
| **Phase 05** | `app/cost` / `app/application` | Phases 01–02 | Usage & token accounting, explicit synthetic rate-card vs. `null` unknown-price disclosure, abnormal consumption detection (`ALERT`/budget caps), evidence-based optimization recommendations, `500`-agent / high-event query capacity checks. | Tests confirming unknown prices remain `null` (never `0.0`), anomaly trigger tests, P1 runtime duration/token budget stops, measured query latency across 500 synthetic catalog records. |
| **Phase 06** | `web/` | Phases 01–05 frozen APIs | Extend React console with Fleet Inventory + Risk View, Incidents & Resilience view, Cost/Usage view, and Role-Oriented views (Executive, Risk/Governance, Platform Owner, Developer) + Assessment Report screen following `DESIGN_SYSTEM.md`. | OpenAPI type sync (`check:api`), Vitest component tests, role-scoping tests (no forged client authority). |
| **Phase 07** | Full-stack (`tests/`, `web/`) | Phase 06 | Cross-component contract, migration rollback/idempotency, PostgreSQL + OPA integration, and end-to-end API verification. | Full `pytest` integration suite + OpenAPI drift check passing against disposable PostgreSQL + live OPA. |
| **Phase 08** | Security & Resilience QA | Phase 07 | Adversarial suite (prompt injection, excessive agency, sensitive leakage, identity tamper), OPA/DB/tool/model fault injection, breaker/fallback/rollback verification. | Zero unauthorized side effects across `S01–S25+` + new Case 1 attack/failover cases. |
| **Phase 09** | Eval & Scale Verification | Phases 07–08 | Evaluation threshold disclosure checks, repeated `pass^k` trials (including real-model check if configured, clearly separated from scripted runs), and measured 500-agent catalog/event throughput benchmark. | Reproducible evaluation + scale benchmark report with sample sizes, `k`, and confidence caveats. |
| **Phase 10** | Release & Demo Freeze | Phases 07–09 | Clean checkout verification, lockfile install, Compose verification, worked high-impact scenario walkthrough, frozen Sample Agent Assessment Report, and explicit exclusions report. | Zero failing gates across backend, OPA, frontend Vitest/Playwright/axe-core, and documented demo script. |

## 4. Original P0/P1 Vertical Slice Baseline (Completed in `0.10.0`)

The already-verified baseline satisfies all core invariants:
- `expense_assistant@v1` & `expense_reader@v1` pinned on shared PostgreSQL/OPA runtime (`migrations/001–003`).
- Independent `AGENT_REGISTRY` capability denial (`CAPABILITY_NOT_REGISTERED`), fail-closed OPA PEP, exact action-digest approval binding + revalidation, idempotent synthetic tools, restart/`OUTCOME_UNKNOWN` recovery, redacted telemetry, P1 profile lifecycle + scorecard + recovery resolution, `S01–S25` offline evaluation, and thin `web/` console (`99` backend pytest tests, `10` OPA tests, `17` Vitest tests, `8` Playwright E2E/a11y tests verified in `0.10.0`).

