# Governed Agent Runtime (GAR) — PS1 Documentation

**Status:** Verified local runtime foundation + Phases 01–06 command-center backend & UI (`0.10.0` core + `migrations/004–008` + `web/` command-center views) reconciled with the official Case 1 brief (`Sonata-IISc Day_Sonata_AI_Internship_Case_Problems.pdf`)  
**Version:** 0.10.1-spec (reconciled baseline)  
**Selected problem statement:** Case 1 — Resilient and Governed AI Agent Platform  
**Working solution name:** Governed Agent Runtime (GAR); internal working title, not an official event/product name.

This documentation distinguishes cleanly between:

1. **Implemented local prototype (`0.10.0` foundation):** Domain state machines, server-derived synthetic identity fixture, immutable versioned agent registry (`expense_assistant@v1`, `expense_reader@v1`) with `AGENT_REGISTRY` capability checks, fail-closed OPA/Rego policy gateway, PostgreSQL persistence (`migrations/001–003`), idempotent synthetic expense tools, bounded orchestration, restart recovery, redacted telemetry, deterministic `S01–S25` offline evaluation harness, selected P1 extensions (profile lifecycle, operational scorecard, recovery inspection/manual resolution), and the thin React/TypeScript UI (`web/` Phases 0–8).
2. **Implemented command-center modules & UI (Phases 01–06 under [PS1 command-center prompt pack](prompts/ps1-command-center/README.md)):** Deterministic synthetic heterogeneous catalog (~500 inventory records distinct from executable onboarded runtime profiles), explainable 3-tier risk classification, OpenTelemetry-aligned trace/metric export, offline vs. sampled online evaluation with separated deterministic/model-grader/human-review lanes, incident containment lifecycle, resilience failover/circuit-breaker/rollback controls, unit economics + anomaly detection, Sample Agent Assessment Report, and role-oriented command-center views (`/overview`, `/inventory`, `/evaluation`, `/incidents`, `/operations/cost`). External production integrations and unrequested analytics (`PR-F18`, static `/policies`) remain outside local scope.

## Product direction

Build a provider-neutral AI Agent Command Center backed by verifiable runtime enforcement rather than a dashboard-only view. The existing GAR runtime proves execution-time containment (`registry capability -> policy/approval -> scoped tool -> durable audit/recovery`). The reconciled target extends this foundation to cover enterprise fleet governance at ~500 simulated records, separating **inventory observation** (`OBSERVED_ONLY`) from **explicitly onboarded executable GAR profiles** (`ONBOARDED_RUNTIME`), without claiming real enterprise discovery connectors or production external integrations.

## Documents

| Document | Purpose |
|---|---|
| [PRD](PRD.md) | Official Case 1 brief alignment, requirement gap matrix, scope/MVP/exclusions, and acceptance criteria |
| [TRD](TRD.md) | Stack justification, technical constraints, risk-tier enforcement, telemetry/cost bounds, and checklists |
| [System architecture](architecture/SYSTEM_ARCHITECTURE.md) | Implemented control plane, Phases 01–06 command-center topology, trust boundaries, integration matrix, and Case 1 evidence mapping |
| [Pipeline architecture](architecture/PIPELINE_ARCHITECTURE.md) | Runtime action pipeline, 4-lane Case 1 assurance model, offline vs. sampled online evaluation, and telemetry lineage |
| [Backend specification](backend/BACKEND_SPEC.md) | Implemented `0.10.0` + Phases 01–05 modules, entities, states, and Stage 05 failure semantics |
| [API and data contracts](backend/API_AND_DATA_CONTRACTS.md) | Implemented `0.10.0` + Phases 01–06 HTTP/DB contracts (`migrations/001–012`) and OpenAPI alignment |
| [Workflows](workflows/WORKFLOWS.md) | Runtime task/approval/recovery flows plus implemented inventory onboarding, risk gating, incident, and failover flows |
| [UI/UX specification](ui-ux/UI_UX_SPEC.md) | Implemented `web/` console routes and Case 1 role-based views (Executive, Risk, Platform Owner, Developer) |
| [Design system](ui-ux/DESIGN_SYSTEM.md) | User-selected visual tokens, components, responsive behavior, and accessibility rules |
| [Security and evaluation](quality/SECURITY_AND_EVALUATION.md) | Threat model, `S01–S25+` offline suite, sampled online evaluation, metric thresholds vs. examples, and claim limits |
| [Sample Agent Assessment Report](quality/SAMPLE_AGENT_ASSESSMENT_REPORT.md) | Generated profile/risk/offline/online assessment snapshot with provenance IDs and separated Stage 04 local-model reference |
| [Local-Model Evaluation Report](quality/LOCAL_MODEL_EVALUATION_REPORT.md) | Reproducible Stage 04 Ollama (`qwen2.5-coder:3b`) behavioral experiment (`OLM-01–OLM-05`, `k=10`, `exp_ollama_2fd7dcad413a`) with reconciled counts and limitations |
| [Submission Evidence & Runbook](quality/SUBMISSION_EVIDENCE_AND_RUNBOOK.md) | Frozen release versions, Case 1 rubric traceability matrix, repeatable demo steps, and fallback plan |
| [Research basis](RESEARCH_BASIS.md) | Authoritative research evidence, paper maturity, OTel/NIST/OWASP/τ-bench/ASB mappings, and excluded claims |
| [Paper compendium](papers/PAPER_SUMMARIES.md) | Supporting paper-by-paper notes for PS1 and PS2; useful background, not the PS1 design authority |
| [Glossary](GLOSSARY.md) | Shared vocabulary distinguishing inventory records, onboarded profiles, risk tiers, and assurance lanes |
| [Coding-agent guide](CODING_AGENT_GUIDE.md) | Current verified baseline status, invariants, and Phases 01–10 dependency order & acceptance map |
| [Backend implementation prompt pack](prompts/README.md) | Historical P0 + Phase 10 backend implementation prompts (completed) |
| [Frontend implementation prompt pack](prompts/frontend/README.md) | Historical Phases 0–8 UI implementation and verification prompts (completed) |
| [PS1 command-center expansion prompt pack](prompts/ps1-command-center/README.md) | Gated Phases 00–10 follow-on prompts reconciling the official Case 1 brief |
| [PS1 post-implementation hardening prompt pack](prompts/ps1-submission-hardening/README.md) | Prompts 15–17: score/evidence reconciliation, evaluation and architecture/integration improvements, three-pass visible-browser verification, and the Case 1 submission document |
| [Review log](REVIEW_LOG.md) | Iterative documentation reviews and verification results |

## Source-of-truth rules

1. The official Case 1 brief and 100-point rubric (`C:/Users/tms10/Downloads/Sonata-IISc Day_Sonata_AI_Internship_Case_Problems.pdf`, pages 1–3 & 7) override pre-brief assumptions for required capabilities, deliverables, and design-principle constraints ("do not present a dashboard-only solution").
2. Existing repository safety invariants in [AGENTS.md](../AGENTS.md) remain non-negotiable; any new command-center control (inventory, risk tier, model grader, circuit breaker, fallback, cost optimization) must operate within those server-enforced boundaries.
3. Unimplemented command-center specifications are explicitly tagged `PLANNED / TARGET` and never represented as verified code.
4. UI/UX screens in [UI_UX_SPEC.md](ui-ux/UI_UX_SPEC.md) remain strictly backend-backed; visual design preserves [DESIGN_SYSTEM.md](ui-ux/DESIGN_SYSTEM.md).
5. Research citations remain scoped to their published experiments and benchmarks; no cited paper proves GAR's safety or substitutes for evaluated evidence.
6. Any change to an invariant, action permission, approval rule, or state transition must update the PRD, backend/API contract, workflow, and evaluation cases together.

## Reconciled Case 1 operating assumptions

- The official brief and 100-point rubric are now available and authoritative; deployment timeframe, exact external model budget, and real org-specific SLA numbers remain unmandated (brief §6 thresholds are explicitly labeled *"Example only - not a mandated target"*).
- First integrated command-center release remains a local synthetic demonstration (`postgresql`, `opa`, `FastAPI`, `React/Vite`): ~500 heterogeneous agents are modeled cleanly in a deterministic synthetic inventory catalog (`OBSERVED_ONLY` / cataloged metadata) while executable governance runs over a bounded set of explicitly onboarded synthetic runtime profiles sharing GAR's `AGENT_REGISTRY` + OPA + executor boundary.
- A model never determines authorization, risk-tier bypasses, or synthetic identity; deterministic rules and server-side state remain authoritative.
- Claims cover only named scenarios, pinned versions, sample counts, repeat counts (`pass^k`), and disclosed exclusions.

