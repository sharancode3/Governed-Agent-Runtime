# PS1 Command-Center Expansion Prompt Pack

**Purpose:** Extend the existing Governed Agent Runtime toward the official Case 1 requirements  
**Approach:** Backend-first, synthetic and demonstrable, one gated phase at a time

## Why this pack exists

The existing prototype already has a meaningful governed runtime: profile-pinned runs, independent capability checks, OPA policy, exact-action approvals, scoped synthetic tools, durable audit/recovery, scenario evaluation, and a thin React console. The official Case 1 brief broadens the target to a command center for an enterprise fleet of roughly 500 heterogeneous agents, including inventory, risk-based evaluation, observability, incidents, resilience, cost, and role-oriented views.

This pack is an incremental expansion. It is not a request to rebuild completed P0 features, connect real production agents, or pretend that a synthetic catalog is live discovery. First reconcile the documents with the official brief; only then implement the missing, reviewable prototype capabilities.

## How to use it

1. Give the coding agent [00 — context and scope reconciliation](00-context-and-scope-reconciliation.md) first. It must inspect the current repository and official brief, update affected specifications, make no product-code changes, and report the approved MVP boundary.
2. Review that report and the changed specifications. If a material event requirement remains ambiguous, resolve it before implementation.
3. Give the agent [01 — fleet inventory and risk tiers](01-fleet-inventory-and-risk-tiers.md), then invoke one numbered prompt at a time. Each phase ends with an evidence report and a stop; never ask the agent to run the entire pack in one session.
4. Backend phases come before the optional command-center UI phase. The UI may only present data and actions backed by verified API contracts.
5. Run the three dedicated verification phases and then the final demo freeze. Do not call the prototype production-ready or universally safe.

## Phase map

| Prompt | Outcome |
|---|---|
| [00](00-context-and-scope-reconciliation.md) | Reconcile the official brief, current code, architecture, scope, acceptance criteria, and research claims. No product code. |
| [01](01-fleet-inventory-and-risk-tiers.md) | Canonical fleet inventory, honest discovery/management states, import path, and explainable three-tier risk governance. |
| [02](02-telemetry-and-observability.md) | Privacy-preserving correlated traces, metrics, health signals, and operational event contracts. |
| [03](03-evaluation-and-assurance.md) | Offline and sampled online evaluations with baselines, explicit metrics, thresholds, human review, and assessment evidence. |
| [04](04-incidents-and-resilience.md) | Incident lifecycle, triage, containment, recovery, configured fallback, dependency breakers, and rollback controls. |
| [05](05-cost-and-capacity.md) | Auditable usage/cost accounting, measurable budgets, evidence-based optimization, and capacity checks for the stated fleet scale. |
| [06](06-command-center-ui.md) | Extend the existing React console for fleet, risk, evaluation, incident, cost, and role-oriented views after the APIs are stable. |
| [07](07-contract-and-integration-verification.md) | API, migration, authorization, persistence, and cross-component verification. |
| [08](08-security-and-resilience-verification.md) | Adversarial, privacy, fault-injection, recovery, fallback, breaker, and rollback verification. |
| [09](09-evaluation-and-scale-verification.md) | Evaluation validity, threshold calibration, repeated model trials, and measured fleet/event throughput. |
| [10](10-final-verification-and-demo-freeze.md) | Clean-start full verification, reproducible demo, sample assessment report, evidence bundle, and limitations. |

## Shared source of truth

Every phase must read the repository AGENTS instructions and relevant current specifications. Start with the official Sonata–IISc case PDF supplied by the user, then check:

- Product: PRD, TRD, and the official brief/rubric.
- Architecture: system and pipeline architecture.
- Contracts: backend specification, API/data contracts, workflows, and migrations.
- Safety/evidence: security and evaluation, research basis, and paper compendium.
- Interface: UI/UX specification and the user-selected design system, but only in Phase 06.
- Actual implementation: source, current tests, configuration, dependency locks, and current working-tree status.

Use the official brief for what must be demonstrated. Use repository specifications for existing invariants until Phase 00 explicitly reconciles them. Use papers as bounded design rationale, never as proof that this prototype works or is safe.

## Rubric coverage

Use the official rubric categories as a traceability checklist, not as a promised score:

| Rubric area | Prompt phases that produce evidence |
|---|---|
| Problem framing | 00, 10 |
| Architecture and integration | 00–05, 07 |
| Evaluation framework | 03, 07–10 |
| Security and governance | 01–04, 07–08 |
| Resilience and operations | 02, 04, 07–08, 10 |
| Cost and scalability | 05, 07, 09 |
| Communication and evidence | 00, 03, 09–10 |

Phase 10 must map every submission claim to a concrete artifact or measured result. A feature implemented without evidence may still score poorly; an attractive dashboard cannot substitute for missing backend behavior.

## Rules every phase inherits

- Inspect before changing files. Identify the existing implementation and preserve it unless an evidence-backed defect requires a change.
- Work only on the invoked phase. Do not silently begin a later phase or broaden the architecture.
- Prefer the existing modular FastAPI/Pydantic, PostgreSQL, OPA/Rego, explicit Python orchestration, and React/TypeScript stack. Add a dependency or service only when the phase's requirements justify it; pin its version.
- Keep the demo synthetic. No production credentials, customer/employee data, payments, or real agent side effects.
- A registered runtime profile is not the same thing as an agent merely discovered in an inventory. Only explicitly onboarded, authorized profiles may execute through GAR.
- A risk tier is a documented governance classification, not an LLM opinion or authorization token. Missing or uncertain evidence must be visible and handled conservatively.
- Model output is untrusted. Existing identity, capability, OPA, approval, idempotency, audit, and unknown-outcome invariants remain mandatory.
- Unknown provider prices are unknown/null, never zero. Do not fabricate telemetry, sample sizes, success rates, savings, or live connectors.
- Keep deterministic policy/state assertions separate from model-based graders and human review. Report versions, data window, sample size, repeats, exclusions, and uncertainty.
- Update every affected specification and evaluation case when behavior, data, states, routes, risk controls, or failure semantics change.
- For implementation phases, follow inspect → map requirements → bounded plan → implement end-to-end → run applicable checks → review hostile/failure paths → correct and re-verify → report and stop. Do not claim checks that were not run.
- Each phase report lists changed files, behavior and requirement IDs, exact verification commands/results, remaining gaps, security implications, and whether the next phase is unblocked.

## Research references used by this pack

- NIST AI RMF and Generative AI Profile: lifecycle risk framing and measurement; guidance, not certification.
- OWASP Top 10 for LLM Applications: threat vocabulary for injection, sensitive information, and excessive agency; mapping a control is not proof of elimination.
- τ-bench: task-policy execution evaluated against final state and repeat consistency; benchmark findings do not predict this prototype's score.
- Agent Security Bench: adversarial agent/tool attack scenarios; results are specific to tested configurations.
- OpenTelemetry GenAI semantic conventions: useful trace/metric vocabulary; conventions evolve and do not justify collecting raw prompts.
- Local research maturity, links, and claim limitations are maintained in docs/RESEARCH_BASIS.md.

## Done means

The prototype can honestly show a synthetic but diverse inventory at the stated fleet scale, explain how risk affects evaluation and operation, trace a governed run into an evidence-backed evaluation and incident, account for known usage/cost without inventing missing prices, and demonstrate safe containment/recovery. Its report and demo name what was simulated, what was measured, and what remains outside scope.
