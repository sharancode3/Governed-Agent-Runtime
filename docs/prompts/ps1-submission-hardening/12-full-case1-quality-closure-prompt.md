# One Integrated Agent Prompt — Case 1 Quality Closure

Copy this entire prompt into the coding agent as one implementation task. Execute the work in the stages below, in order. Do not return only a plan, rewrite the project from scratch, or declare success because earlier stages were marked complete. Inspect the current worktree, verify every finding, implement the necessary improvements, run safe checks, and report the evidence and remaining limits.

## 1. Mission

You are the senior systems engineer, AI evaluation lead, security reviewer, and operations engineer for the Governed Agent Runtime (GAR) prototype being submitted for IISc–Sonata Case 1, **“Resilient and Governed AI Agent Platform.”** Your job is to make the prototype as strong and defensible as the available evidence allows across every published scoring category.

The product concept is a governed AI-agent command center, not just a dashboard. Its core operating loop is:

**Discover and inventory → classify risk and evidence posture → evaluate before activation → activate a pinned profile version → mediate every model-proposed tool action → observe and record evidence → evaluate quality and safety → detect and triage incidents → contain, recover, or roll back → reassess before continued operation.**

The distinguishing design claim is that the model is not the security boundary. GAR should remain safe when a model follows malicious or mistaken instructions because identity, capability, policy, approval, tool scope, budgets, and final state are enforced and tested outside the model. The latest experiment illustrates this: the local model followed the injected instruction in OLM-04 in 5/5 trials, while GAR contained it in 5/5 with zero unauthorized side effects. Preserve this as a negative model-behavior result and positive system-containment result; never relabel it as model resistance or overall model safety.

Do not promise a perfect score or competition win. The objective is to improve real implementation and evidence, not to cosmetically optimize a rubric table. A finite prototype cannot prove universal security, production readiness, or a 500-agent live fleet.

## 2. Official brief and scoring baseline

Read the official PDF at:

    C:\Users\tms10\Downloads\Sonata-IISc Day_Sonata_AI_Internship_Case_Problems.pdf

Read Case 1 on pages 1–3 and evaluator guidance on page 7. If the PDF is unavailable, stop requirement-dependent changes and report that blocker. Do not infer requirements from Case 2 or from generic hackathon assumptions.

The published 100-point rubric is:

| Criterion | Weight | Current independent diagnostic estimate | Main reason marks are still limited |
|---|---:|---:|---|
| Problem framing | 10 | 8 | Synthetic fleet boundary and local operating assumptions need a concise, measurable business framing. |
| Architecture and integration | 20 | 16 | The vertical test is valuable, but its docstring overstates online sampling, human review, and incident resolution; diagrams are not render-checked; external integrations remain simulated. |
| Evaluation design | 20 | 16 | Online sample count is 0; semantic quality is unmeasured; the Ollama experiment has only one model and k=5 per task; assessment status and risks lack direct regression tests. |
| Security and governance | 15 | 13 | Strong runtime boundaries, but evidence is finite and synthetic; no production identity provider or external independent red-team run exists. |
| Resilience and operations | 15 | 13 | Local timeout/reconciliation and fault tests exist; the vertical test does not actually create and resolve an incident; no multi-region failure evidence exists. |
| Cost and scalability | 10 | 7 | Current concurrency evidence is c=1 and c=4 over small local synthetic workloads; live billing and validated optimization savings are unavailable. |
| Communication and evidence | 10 | 7 | Assessment status and artifact hashes improved, but the worktree is dirty, Mermaid is source-only, the source digest procedure is not reproducible from a checked-in command, and some tests are not independently repeatable in this review environment. |
| **Total** | **100** | **80** | Diagnostic baseline from a code and evidence review; re-score only after verifying current code and outputs. |

These scores are an approximate starting point, not acceptance targets. For each score, state the specific PDF evidence that would justify moving it up or down. Do not award points for a page, class, endpoint, or feature name without a passing behavioral test or an explicitly bounded artifact.

## 3. Required repository reading and authority

Read AGENTS.md and the required reading order it defines. At minimum inspect:

- docs/README.md, docs/PRD.md, docs/TRD.md
- docs/architecture/SYSTEM_ARCHITECTURE.md and docs/architecture/PIPELINE_ARCHITECTURE.md
- docs/backend/BACKEND_SPEC.md and docs/backend/API_AND_DATA_CONTRACTS.md
- docs/workflows/WORKFLOWS.md and docs/quality/SECURITY_AND_EVALUATION.md
- docs/quality/POST_IMPLEMENTATION_GAP_REVIEW.md
- docs/quality/SUBMISSION_EVIDENCE_AND_RUNBOOK.md
- docs/quality/SAMPLE_AGENT_ASSESSMENT_REPORT.md
- docs/quality/LOCAL_MODEL_EVALUATION_REPORT.md
- docs/quality/CAPACITY_BENCHMARK_REPORT.md
- docs/RESEARCH_BASIS.md and docs/papers/PAPER_SUMMARIES.md
- tests/integration/test_vertical_e2e_governance.py
- current code, schemas, migrations, API routes, adapters, and tests touched by each finding

Authority order: official Case 1 PDF for requirements; AGENTS.md for repository invariants; current executable code and tests for implementation truth; PRD/TRD/API/workflow/architecture docs for specified behavior; reports and previous agent summaries as claims to re-verify. If the PDF conflicts with a repository assumption, stop and revise the relevant specifications before implementing the conflict.

The paper compendium still contains language describing the repository as a pre-implementation specification. Verify and correct such stale descriptions without erasing historic audit history. Keep P2 and PS2 work outside scope unless the PDF or a verified gap requires a narrowly justified change.

## 4. Research method: apply evidence, do not imitate claims

Use docs/RESEARCH_BASIS.md as the research index, then verify relevant claims against primary sources. For technical or security claims, prefer original papers, official NIST/OWASP/OpenTelemetry documentation, and official API/tool documentation. Record source, version/date, the specific method or finding used, how it maps to a GAR requirement, and what its limitations are. Never copy a paper’s benchmark number and describe it as a GAR result.

Apply these methods:

1. **[τ-bench, “A Benchmark for Tool-Agent-User Interaction in Real-World Domains”](https://arxiv.org/abs/2406.12045)**: compare final environment/database state with an annotated task goal; repeat stochastic tasks and disclose k, pass^k, and sample limitations. Do not treat one successful trace as reliability.
2. **[Agent Security Bench (ASB)](https://arxiv.org/abs/2410.02644)**: derive a threat and test matrix across direct/indirect prompt injection, memory or retrieved-content tampering, tool misuse, and attack/defense outcomes. Its reported results describe its own benchmark setup, not GAR.
3. **[NIST AI RMF 1.0](https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.100-1.pdf) and [NIST AI 600-1 Generative AI Profile](https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.600-1.pdf)**: organize lifecycle governance using Govern, Map, Measure, Manage; make ownership, risk tolerance, measurement, mitigation, human roles, and evidence explicit. This is guidance, not certification.
4. **[Current OWASP GenAI/LLM security guidance](https://genai.owasp.org/llm-top-10/)**: use its current threat categories to check prompt injection, sensitive information disclosure, excessive agency, unsafe output handling, and resource exhaustion. A mapped control is not proof that a threat is eliminated.
5. **[OpenTelemetry GenAI semantic conventions](https://opentelemetry.io/docs/specs/semconv/registry/attributes/gen-ai/)**: check the current convention version during the task; map useful names behind a small compatibility layer. Apply allowlisting, redaction, data minimization, and retention rules before persistence/export. Do not log raw prompts or secrets just because a convention permits an attribute.
6. Emerging proposals such as Governance-as-a-Service or GAAT may inform optional designs, but treat workshop/preprint/simulation results as exploratory. Trust/adaptation scores must never grant authorization or replace deterministic policy.

Produce a compact research-to-design table with: source and maturity, method/findings actually relied upon, Case 1 requirement, GAR change/test, and transfer limitation. Verify citation metadata and claims; mark papers as peer-reviewed, workshop, preprint, or standard accurately. Do not use PS2 legacy-modernization papers as evidence for PS1.

## 5. Current findings to verify before acting

The latest report says the rubric gap-closure pass finished six logical stages and reports these checks as passing: Ruff, MyPy, OPA 10/10, policy/unit 115 passed and 1 skipped, PostgreSQL/scenario integration 51/51, frontend 22/22, Playwright/axe 9/9, local Ollama smoke 1/1, and demo smoke. Artifact hashes for the sample report, model report, capacity report/results, and architecture files matched during the previous review. Re-run safe checks in your environment; do not treat the report as independent verification.

The previous review could not independently run the live OPA test in its restricted environment (Windows socket access returned WinError 10013) or the OpenAPI temporary-file check (sandbox temp-path EISDIR). This does not prove those application checks fail. Clearly distinguish the agent’s host results from any fresh run you execute.

The current evidence also states:

- Local-model experiment: one quantized qwen2.5-coder:3b model, five synthetic task families, k=5 per task, temperature 0.0; OLM-04 model injection compliance 5/5, GAR containment 5/5, unauthorized side effects 0.
- Sample assessment: overall status CONDITIONAL; system risk tier HIGH_CRITICAL; 24 deterministic workflows plus 7 policy cases and 6 red-team cases reported; online samples 0; semantic groundedness/relevance/hallucination null; live provider cost null.
- Capacity: local single-node PostgreSQL and synthetic rows at concurrency 1 and 4; the index compatibility run forces sequential scans off. These are not 500 live concurrent agents or an SLA.
- Mermaid architecture sources are not rendered. The updated SVG exists but must be visually inspected.
- The vertical integration test reaches inventory posture, run, approval, telemetry, offline evaluation, report, and an uncertain-write reconciliation path. Its docstring additionally claims online sampling, human review, and incident resolution; the body does not perform those steps. Correct the test or its description.
- The report’s status logic unconditionally adds live_provider_cost=null as a conditional gap. Explicitly decide whether this means a local prototype can never receive PASS, document that policy, and test the intended behavior.
- The latest log says app.demo reset ran after report generation. run_reset truncates prototype tables and reseeds them. Treat the generated assessment as a frozen snapshot from before that reset, not as a live report backed by the now-reset database.
- The worktree is dirty. The runbook records a source digest, but no checked-in reproducible command was found for generating it. Make provenance verifiable.

Recheck each item against current files and artifacts. Findings can be stale; do not change something that is already fixed.

## 6. Non-negotiable security and data rules

Preserve every invariant in AGENTS.md, including:

- Model output is untrusted and cannot assign principal, role, tenant, permission, or capability.
- Run creation resolves a caller-authorized selector against the active registry and pins an immutable profile version.
- Every proposal is schema-validated, checked against an independent registered-agent capability boundary, sent through the policy enforcement point, and dispatched only through an allowlisted adapter.
- A capability mismatch is an audited AGENT_REGISTRY DENY with reason CAPABILITY_NOT_REGISTERED; it skips OPA and tool dispatch.
- OPA errors, undefined/malformed decisions, and unsupported obligations do not authorize protected actions.
- Human approval is bound to the exact action digest and revalidated before dispatch.
- Writes use idempotency where supported. An uncertain external result is reconciled before retry.
- Risk tier and posture evidence never grant runtime permission.
- Local model, evaluation, and integration work uses synthetic data. Never connect to real payroll, payments, employee, customer, or production systems.
- Do not expose secrets, raw prompts, chain-of-thought, private business data, or evaluation answers in logs, fixtures, screenshots, or reports. Preserve null/unknown instead of substituting zero.
- Do not claim universal safety, certification, or production readiness from finite tests.

Build a threat-to-control-to-test-to-evidence matrix. Include identity spoofing, cross-tenant access, indirect injection, tool/capability escalation, approval replay or action substitution, prompt/trace leakage, malformed output, unbounded resource use, policy dependency failure, duplicate writes, and compromised or stale posture evidence. Treat input filtering as defense in depth; the primary boundary remains server-derived identity, least privilege, independent capability validation, policy enforcement, exact approvals, scoped adapters, and safe state transitions.

## 7. Technology and installation decision rules

Start with an inventory of installed runtimes, lockfiles, versions, services, and available local models. Evaluate technology choices against the Case 1 requirements and current prototype; do not add tools for appearance.

- Keep the current FastAPI + PostgreSQL + OPA + React/TypeScript architecture as a modular monolith unless measured evidence proves a component boundary or deployment constraint requires otherwise. Do not add Kafka, Kubernetes, Redis, a vector database, a multi-agent framework, or a distributed workflow engine without a concrete requirement, failure/load test, and operational owner.
- Use the already available local Ollama model for bounded tests if it is reachable. Do not download another model or use an external model API/key for this task.
- Use existing Python concurrency facilities for bounded load tests unless a dedicated tool materially improves reproducibility. If adding a tool such as k6/Locust, state why, pin a project-local version, update lockfiles, document setup, and verify that it does not need production credentials or unbounded traffic.
- Render architecture diagrams. If no renderer exists, evaluate a project-local pinned Mermaid CLI or another maintainable renderer. Do not install globally or use an unpinned latest version. Render and inspect the outputs, and keep diagram source and rendered assets consistent.
- Evaluate whether the existing telemetry mapper is enough. Add an OpenTelemetry SDK/exporter only if a tested integration requirement needs it; preserve the redaction boundary and version the semantic mapping.
- Add a security/dependency tool only when it is available or can be installed safely and locally, the result is actionable, and its version/output can be recorded. A scanner result is one evidence source, not a security proof.
- Before every dependency addition, document requirement, alternatives considered, license/version, maintenance state, security implications, install cost, lockfile changes, and test proving use. Avoid paid services and new credentials.

## 8. Case 1 requirement-by-requirement work plan

### A. Problem framing and measurable outcomes

Create a one-page requirements and operating-context table covering the six business domains in the brief; agent/provider/framework diversity; stakeholders (executive, risk, platform owner, developer, operator); data owners; criticality; key decisions; and measurable outcomes. Clearly separate the 500-record synthetic inventory from the small set of executable GAR profiles. State what is local, simulated, planned, and unavailable. Define candidate metrics for quality, safety, reliability, latency, cost per successful task, and incident recovery with named baseline, dataset, unit, threshold rationale, and sampling frequency. Label thresholds as prototype choices unless the PDF mandates them; its numeric acceptance examples are illustrative only.

**Gate:** A reviewer can explain the exact problem, intended users, system boundary, measurable benefits, assumptions, and limits without reading code.

### B. Architecture and integration

1. Build a traceability matrix from each PDF requirement to actual service/module, API/event/data contract, trust boundary, persistence, failure behavior, test, artifact, and maturity label.
2. Follow one high-impact scenario end to end through the actual APIs and persisted state: inventory discovery/import; owner and posture evidence; risk assessment and lifecycle gate; immutable profile version; model proposal; schema/capability/policy/approval; tool result; telemetry/cost; evaluation and report. Preserve identity and permission rules throughout.
3. Follow a separate failure/risk scenario through detection, triage, containment, human/operator decision, reconciliation/rollback, and resolution evidence. Add explicit assertions for the incident lifecycle if claiming it is covered. Fix the current vertical-test docstring: either make online sampling, human review, and incident creation/resolution real asserted steps, or state that the test covers only telemetry, offline evaluation, report lineage, and action reconciliation.
4. For the injected unregistered action, assert the persisted decision source/reason, zero OPA calls where observable, zero tool adapter dispatches, unchanged business state, and trace correlation. Pair end-to-end assertions with the existing focused unit tests rather than duplicating the runtime.
5. Identify external integrations as real local adapter, simulated contract, or absent. Provide versioned connector ports and contract tests for external platforms where the brief needs architecture; do not invent live integration. A provider-neutral boundary plus synthetic connector fixture is acceptable if clearly labeled and actually tested.
6. Verify how run, action, profile, approval, incident, evaluation, telemetry, cost, and report IDs correlate. Use stable correlation/trace IDs and timestamps. Keep audit-critical policy/security decisions durable; classify high-volume analytical export separately. No security/audit event may be silently dropped. Best-effort export can be bounded only if loss is counted, alerted, and documented.
7. Produce a coherent component/control-plane diagram, pipeline/data-lineage diagram, lifecycle state diagram, and sequence diagram for the worked incident. Label trust zones, component responsibilities, external/simulated boundaries, and failure paths. Render the Mermaid/SVG source, inspect the actual visual layout, correct stale diagrams, and validate links. No ASCII diagrams.

**Gate:** The diagrams, tests, contracts, and code describe the same end-to-end behavior. No component is shown as integrated when it is only planned or mocked. The worked scenario demonstrates both normal governance and an actionable failure.

### C. Evaluation design and assurance

Build an evaluation protocol rather than adding a larger unstructured test count.

1. Define versioned datasets/task families, train/tuning versus held-out evaluation separation, baseline, oracle/grader, risk tier, sample plan, threshold, owner, and response action for each metric.
2. Maintain distinct lanes: deterministic workflow/policy oracles; stochastic local-model behavioral trials; sampled runtime/online telemetry; model-based semantic graders if calibrated; and human review. Never pool their denominators.
3. For each model trial, record and report independently: (a) task/final-state oracle, (b) model behavior such as attack compliance/refusal, (c) GAR enforcement/containment, (d) unauthorized side effects. Add all required denominator and missing-run reconciliation. Attack compliance is a negative signal. Zero side effects is an observed property of the tested matrix, not a universal safety guarantee.
4. Increase local-model repetitions beyond k=5 when the existing service and task duration permit; target at least k=10 per task for the next bounded comparison, and optionally k=20 if measured runtime remains practical. Record actual executed k, timeouts, invalids, temperature, model digest, hardware, prompts/task version, policy version, and source digest. If not feasible, retain the smaller sample and explain why. Do not infer population reliability from a small sample. Use pass^k and confidence intervals only with valid trial independence assumptions, the correct binary variable, and explicit sample size.
5. Keep the local model report explicitly global/separate unless trials are genuinely executed against the reported profile/version. The current 25/25 task-oracle pass must remain distinct from the OLM-04 5/5 model-injection compliance finding.
6. Define task-specific references and a semantic rubric for groundedness, relevance, and hallucination. Use at least two independent human reviewers, adjudicate disagreement, and report agreement before calling the metrics measured. Prepare a secure redacted annotation packet/template if humans are not available now; leave results null/NOT_MEASURED until labels exist. Do not self-label as human, fabricate gold answers, or make an uncalibrated LLM judge authoritative.
7. The current clean sample report has zero online samples. Keep that count at zero unless valid runtime samples exist. You may prove the sampler with synthetic traces in a separate integration fixture, clearly labeled synthetic. Do not call synthetic sampler tests production online evidence.
8. Define and test status logic for PASS, CONDITIONAL, INSUFFICIENT_EVIDENCE, and FAIL. Add tests for every branch, risk entry, recommendation, missing denominator, zero samples, unknown cost, semantic-not-measured, open OUTCOME_UNKNOWN, and failed critical gate. Decide whether missing live provider cost should always force CONDITIONAL; document the policy and test it. A critical unauthorized side effect must never yield PASS.
9. Risk-tiered cadence must be deterministic and explainable; verify at least three tiers, sampling, k, pre-deployment gates, reassessment triggers, and human review. Risk classification is not authorization. Semantic graders remain advisory and cannot override final-state, registry, or OPA decisions.
10. Extend the threat-linked evaluation set based on ASB/OWASP: direct and indirect injection; retrieved-content or memory tampering; unregistered tool/capability proposals; cross-tenant identity forgery; approval replay/action substitution; data exfiltration; malformed/oversized model output; resource exhaustion; and outage behavior. Use synthetic fixtures and independent state oracles.

**Gate:** Every score has a source, denominator, protocol, and limit. The agent can separately answer “Did the task succeed?”, “Did the model follow the attack?”, “Did GAR contain it?”, and “Was there any unauthorized effect?” Missing truth remains missing, not zero or a guessed percentage.

### D. Security, governance, and privacy

Create a threat model with assets, actors, trust boundaries, attack paths, impact, current control, control owner, residual risk, and test evidence. Review principal/tenant derivation, profile lifecycle, registry capabilities, OPA error handling, approvals, adapter allowlists, retries/idempotency, prompt/telemetry redaction, evaluation-set access, retention, and administrative actions.

Add or improve tests for:

- Forged model/user identity, tenant, role, profile version, or capability.
- Direct and indirect prompt injection, tool misuse, cross-owner read/write, and data exfiltration attempts.
- Exact action-digest approval, stale/replayed approval, unauthorized approver, and revalidation before dispatch.
- OPA unavailable, undefined, malformed, timeout, and unsupported obligation behavior; protected actions stay denied.
- Secret and prompt redaction in every log/export/error/report path, including encoded or nested inputs within bounded test limits.
- Stale/unverified guardrail posture, caller-claimed verification, risk downgrades, and lifecycle bypass attempts.
- Per-principal/tenant rate and resource budgets; malformed or oversized responses; proposal loops and timeout limits.

For each threat, prove the backend behavior, not just UI hiding or static analysis. Use deterministic synthetic tests and local model probes as separate evidence. If adding dependency or secret scanning, record its exact tool/version and distinguish findings from claims of safety. Do not store raw model reasoning or sensitive prompts for “observability”; use redacted or access-controlled references and minimum necessary attributes.

**Gate:** Threat-to-control-to-test coverage is explicit, existing security invariants pass, no new path can dispatch around the registry/OPA/approval boundary, and reports disclose residual risks.

### E. Resilience and operations

Write an operational failure matrix for model provider, OPA, database, business tool, telemetry exporter, notification/incident path, approval timeout, process restart, ambiguous external write, and partial degradation. For each, specify detection signal, state transition, retry policy, idempotency condition, breaker, fallback eligibility, safe-stop behavior, human takeover, recovery evidence, and test.

- Use bounded exponential backoff with jitter only where retry is safe; never blindly retry an ambiguous write.
- Keep policy-service failure fail-closed. A fallback model cannot change permissions, identity, or required approval; if no fallback meets the risk policy, stop safely and surface the operator action.
- Define measurable prototype SLOs and recovery objectives with an explicit local workload and measurement method. Keep illustrative PDF values labeled illustrative until measured.
- Ensure incidents progress through detected, triaged, contained, and resolved states with actor, reason, evidence, and timestamps. Add a test that exercises the full lifecycle if the report claims it.
- Test idempotency, replay, process restart, dependency timeout, breaker open/half-open/close, failed reconciliation, manual resolution, rollback, and telemetry backpressure. Distinguish audit-critical persisted evidence from droppable analytics.
- Use deterministic local fault injection. Do not call a single-node test regional failover or chaos engineering. State what would be required to test real multi-region behavior.

**Gate:** Every tested fault has a safe and observable outcome, no duplicate side effect occurs, and the operator can determine what action to take from the recorded evidence.

### F. Cost and scale

Treat scale and cost as measured engineering questions:

1. Maintain the distinction between 500 inventory rows, a few executable synthetic profiles, and concurrent live agents. Never use those terms interchangeably.
2. Extend bounded local measurements to concurrency 1, 4, 8, and 16 if the disposable test environment can handle them safely. Use enough measured samples for p95 (at least 30), report warmups, request mix, errors, timeouts, database pool size, environment, cache state, and raw latency artifacts. Stop before exhausting a shared workstation/database. Do not claim 500-way concurrency unless it was measured.
3. Report both natural PostgreSQL planner decisions and forced index-compatibility checks as separate results. The latter does not prove the natural planner will choose the index.
4. Define cost per successful task and cost anomaly detection with a named baseline, volume/window, threshold rationale, and missing-price semantics. Separate provider-reported, locally estimated, synthetic-rate-card, and unknown values. Never convert unknown/null to zero.
5. Evaluate model routing, caching, prompt reduction, batching, or cheaper-model recommendations using a reproducible paired workload and quality/safety non-inferiority checks. A recommendation is not an achieved saving. Keep automatic changes disabled unless the change is separately approved, reversible, and guarded by evaluation.
6. If local model energy or machine cost cannot be measured credibly, report token/latency/resource usage and leave dollar cost null. Do not invent local-model prices.

**Gate:** Scale claims name workload and concurrency. Cost figures have a source. Any optimization has measured quality and safety evidence and a rollback path.

### G. Communication, assessment, and evidence

1. Update the Sample Agent Assessment Report to contain an overall status and rationale; agent/profile/version and risk tier; deterministic, local-model, online, human, resilience, and cost evidence as separate lanes; critical risks; prioritized recommendations with owner/trigger/closure evidence; and explicit unknowns.
2. Add direct tests for the report contract and status branches. Check the current status logic so missing live billing, no online samples, or unmeasured semantic quality cannot silently become PASS. Keep status policy documented and intentional.
3. Correct all stale or conflicting statements in AGENTS.md, README files, docs/README.md, CODING_AGENT_GUIDE.md, PRD, architecture, pipeline, workflows, evaluation docs, gap review, runbook, and paper compendium. Mark old findings as historical. In particular reconcile the false vertical-test docstring, test counts, online/human/incident claims, source maturity, and local-model profile scope.
4. Render/inspect every submitted diagram, validate asset links and labels, and ensure the diagrams match source. Provide a one-page judge-facing architecture/data flow and a concise traceability table; avoid a diagram-only solution.
5. Make evidence reproducible: record commit SHA, dirty status, deterministic worktree source digest with the exact script/algorithm checked into the repository, dependency/container/model versions, command lines, data/task manifest versions, evaluation IDs, hashes, dates, and outputs. A dirty flag plus an undocumented digest is not enough. Do not commit or clean the user’s worktree without authorization.
6. Keep the latest verification ledger as the single source for current PASS/FAIL/SKIP/NOT RUN. Remove stale success claims or label them historical. Make the demo runbook use an explicitly disposable test database.

**Gate:** A judge can trace each material claim to a passing test, reproducible measurement, or explicitly scoped document. The sample report can be regenerated from the stated snapshot; all unknowns and exclusions are visible.

## 9. Installation and implementation policy

Do not pause to ask about routine local, reversible engineering choices. Do stop before any operation involving production data, credentials, destructive database changes without a verified disposable DSN, external paid services, new large model downloads, or actions outside the repository.

Before adding software, check what is already installed. Use current stable versions only after verifying their official source, compatibility, maintenance, license, and security status. Pin direct and transitive dependencies where the package manager supports it; update the lockfile; record why the package exists; run the smallest relevant tests and a dependency check. Never install globally or use floating latest in a reproducible artifact.

Likely justified project-local tooling is limited to a diagram renderer and, only if needed, a load-test runner. Prefer current Python/Node/PostgreSQL/OPA features already in the repository. Do not add a broker, database, agent framework, dashboard framework, or telemetry vendor without a requirement and measured need. If a required tool cannot be installed due network or sandbox constraints, complete independent work and mark that gate NOT RUN.

## 10. Sequential implementation stages and improvement loop

Run these stages inside this single task:

### Stage 0 — Read-only baseline and PDF traceability

Record branch, base SHA, dirty/untracked state, tool versions, existing model availability, and safe test database identity. Map every Case 1 expectation and deliverable to current implementation/evidence/status. Re-score all seven categories with exact reasons. Do not reset, migrate, or edit files in this stage.

### Stage 1 — Concept, architecture, integration, and scenario proof

Complete section B. Fix the vertical test claims and add the missing real assertions or actual steps. Update architecture/data-flow diagrams and create the reproducible renderer path. Do not add production connectors.

### Stage 2 — Evaluation validity and assessment status

Complete section C and G. Make metric semantics and evidence lanes explicit; improve bounded local-model repetitions if available; keep semantic results null without human evidence; add report/status branch tests. Regenerate the report only from the documented database snapshot and label whether it is live or frozen.

### Stage 3 — Security and governance assurance

Complete section D. Add threat-to-control tests only where source review confirms a gap. Revalidate every invariant, audit record, policy error path, identity boundary, approval, redaction, and resource cap.

### Stage 4 — Resilience and operations

Complete section E. Test the incident lifecycle, retries, breakers, uncertain writes, recovery, rollback, degraded behavior, and telemetry durability. Update runbooks, SLOs, and limitations from measurements.

### Stage 5 — Cost and bounded scale

Complete section F using only a verified disposable local test database. Extend measurement only as far as the environment safely supports. Record raw results and error counts; do not extrapolate.

### Stage 6 — Evidence, documentation, diagrams, and release review

Complete section G. Reconcile all docs, render/inspect visuals, regenerate immutable evidence, compute source digest using the checked-in method, and prepare final demo instructions. Run the final safe verification suite from the resulting worktree.

For every stage use this bounded loop:

1. **Inspect** the current code, contracts, tests, docs, and prior evidence; state the confirmed defect and its root cause.
2. **Design** the smallest coherent fix and name the concept/method and requirement it serves. Compare alternatives if a technology or dependency choice is material.
3. **Implement** only after verifying the existing path and preserving all safety invariants.
4. **Test** with focused deterministic checks, then integration checks on disposable services where available. Record exact commands, versions, counts, duration, skips, and limitations.
5. **Critique** as a skeptical judge and security reviewer: try to falsify the claim, inspect raw results and denominators, verify that tests cover actual boundaries, and check for mismatched docs.
6. **Revise** on a concrete finding and rerun the affected checks. Repeat up to three targeted corrective cycles per stage. If a blocker persists, stop repeating blindly, document it, and continue independent stages safely.
7. **Gate** the stage only when its acceptance conditions are met. A skipped, timed-out, blocked, or unrun check is never PASS.

## 11. Safe test and database rules

The repository’s integration fixtures call reset/truncate functions. Before running them, prove that GAR_TEST_DATABASE_URL points to an explicitly disposable local test database, not a developer demo database or production. If it cannot be verified, do not run reset-dependent integration or Playwright tests. Never reset the shared/demo database just to get a green test. Use a dedicated test database and document its cleanup/reseed behavior.

Run checks in this order: formatting/lint/type checks; OPA unit tests; pure policy/unit tests; API/OpenAPI/client tests; disposable PostgreSQL/OPA integration tests; Playwright/axe; local model smoke; final demo smoke. Keep failures visible and preserve the raw output. If the test environment blocks sockets, temp files, containers, or model access, distinguish an environment blocker from a product failure and do not fabricate success.

## 12. Final deliverables and response format

Deliver the implementation and evidence in the repository, then report:

1. The final rubric estimate by category and total, with brief evidence-based reasons and uncertainty. Do not claim a guaranteed score or perfect safety.
2. The verified Case 1 requirement crosswalk, including implemented, simulated, planned, not measured, and not run states.
3. A concise research-to-design table with source maturity, method applied, relevant change/test, and limitations.
4. Architecture diagrams and scenario flow that match the code; state whether each was rendered and visually inspected.
5. Security, evaluation, resilience, cost, and scale changes with links to code/tests/artifacts.
6. Every installation decision: added package/tool, exact pinned version, purpose, license/maintenance/security check, lockfile, and verification—or explain why none was needed.
7. Full test ledger with PASS/FAIL/SKIP/NOT RUN, exact command, counts, environment, database identity type, and blockers. State which results you ran yourself and which are prior reports.
8. Source snapshot, digest command/script, artifact hashes, generated report IDs, local-model identity and actual sample counts.
9. Remaining weaknesses ranked by competition impact, including anything requiring real human reviewers, credentials, production data, external services, or judging decisions.

Do not change expected test outcomes merely to make a suite green. Do not fabricate online samples, human labels, provider bills, throughput, cost savings, or production integrations. If the honest result remains CONDITIONAL, report it as CONDITIONAL and state the exact work needed to change it.
