# PS1 Submission Hardening Prompt Pack

This is a **post-implementation quality and evidence plan** for Case 1, *Resilient and Governed AI Agent Platform*. It does not restart the completed P0 or command-center phases. Use it to close verified gaps, correct inaccurate claims, and produce stronger evidence for the competition.

For the evaluation-design, architecture/integration, and three-pass visible-browser task requested now, use [16 — Evaluation Design, Architecture Integration, and Three-Pass Browser Closure](16-evaluation-architecture-and-three-pass-browser-closure.md). It extends the audit discipline in prompt 15 and requires a complete route/control/workflow matrix in a visible browser, repeated for three full fix-and-recheck passes. Prompt 15 remains the broader score/evidence correction prompt; prompt 14 is a historical snapshot.

## Start here

1. Read [the gap review](../../quality/POST_IMPLEMENTATION_GAP_REVIEW.md) and the official brief at `C:\Users\tms10\Downloads\Sonata-IISc Day_Sonata_AI_Internship_Case_Problems.pdf`. If it is unavailable in the agent environment, use the repository's reconciled PRD as a navigation aid, but do not invent or paraphrase requirements that are not visible. Ask the user to attach/copy the PDF before making requirement-dependent changes.
2. Read the prompt [00 — shared context](00-shared-context.md) once and paste it before each stage prompt.
3. Run [Stage 00 — audit and scope gate](00-audit-and-scope-gate.md). It is read-only. Review its findings before authorizing implementation stages.
4. Use prompt 15 for broad score/evidence reconciliation. Use prompt 16 for the requested evaluation-design, architecture/integration, and three-pass visible-browser closure. Avoid running both consecutively unless the read-only audit finds distinct unresolved work; both prompts require the agent to preserve existing work and stop only for a real safety, data, requirements, or dependency blocker.

## Stage map

| Stage | Prompt | Purpose | Code changes? | Depends on |
|---|---|---|---:|---|
| 00 | [Audit and scope gate](00-audit-and-scope-gate.md) | Audit the official brief, current worktree, docs, implementation, and evidence. Produce a prioritized delta without editing. | No | — |
| 01 | [Evaluation truth and report integrity](01-evaluation-truth-and-report-integrity.md) | Make evaluation metrics, grader labels, and scenario accounting truthful. | Yes, only where audit confirms | 00 |
| 02 | [Risk rubric and posture evidence](02-risk-rubric-and-posture-evidence.md) | Align risk-tier inputs and add provenance-backed guardrail posture evidence only where missing. | Maybe | 00, 01 |
| 03 | [Ollama local-model adapter](03-ollama-local-model-adapter.md) | Add a bounded local-model adapter through the existing provider boundary. | Yes, if local model support is absent | 00 |
| 04 | [Local-model evaluation experiment](04-local-model-evaluation-experiment.md) | Run and report reproducible local-model evaluation without confusing model quality with authorization. | Yes, harness/report as needed | 01, 03 |
| 05 | [Resilience and operations assurance](05-resilience-and-operations-assurance.md) | Verify incident, breaker, fallback, recovery, and outage operations through deterministic fault injection. | Yes, only to fix demonstrated gaps | 00, 02, 03 |
| 06 | [Architecture and integration traceability](06-architecture-and-integration-traceability.md) | Reconcile professional architecture, pipeline, and integration documentation to the actual system. | Docs/diagrams | 01–05 findings |
| 07 | [Security and privacy adversarial assurance](07-security-and-privacy-adversarial-assurance.md) | Strengthen adversarial security and privacy verification at server-enforced boundaries. | Tests and justified fixes | 01–05 |
| 08 | [Full contract and regression verification](08-full-contract-and-regression-verification.md) | Perform full API/database/OPA/frontend-contract regression in a reproducible environment. | Tests/fixes | 01–07 |
| 09 | [Evaluation and capacity methodology](09-evaluation-and-capacity-methodology.md) | Re-run capacity/evaluation measurements with defensible methods and accurately bounded claims. | Benchmark/evidence only | 01, 03–08 |
| 10 | [Final evidence and demo readiness](10-final-evidence-and-demo-readiness.md) | Build final evidence manifest, scorecard mapping, runbook, and demo readiness report. | Docs/artifacts only | 01–09 |

## Focused follow-on

| Prompt | Purpose | Scope |
|---|---|---|
| [15 — Scorecard, evidence, and final closure correction](15-scorecard-evidence-and-closure-correction.md) | Reconcile scoring claims and evidence, then close confirmed gaps. | Broad audit and evidence correction |
| [16 — Evaluation, architecture, and three-pass browser closure](16-evaluation-architecture-and-three-pass-browser-closure.md) | Improve evaluation and integration evidence, then inspect all current UI routes and controls in three complete visible-browser passes. | Implementation, documentation, and manual browser verification |
| [17 — Case 1 competition submission document](17-case1-submission-document.md) | Create a concise, evidence-backed, professionally formatted DOCX/PDF with the correct architecture, lifecycle, runtime workflow, research, and rubric coverage. | Submission document only; no application code changes |

## Why these stages address the weak rubric areas

- **Evaluation design:** Stage 01 removes unsupported scores and clarifies the exact deterministic ID set, separate `S21` repeat results, and `S25` setting; Stage 04 adds repeated representative local-model behavior with independent state oracles and a human-reviewed semantic sample.
- **Architecture and integration:** Stage 06 makes real, simulated, optional, and absent interfaces visible on architecture/data-flow diagrams and a connector matrix.
- **Communication and evidence:** Stage 00 establishes a baseline; Stage 10 records exact source and artifact identity and maps claims to evidence.
- **Resilience and operations:** Stage 05 tests actual failure semantics and operator procedures, not merely the presence of resilience modules.
- **Security and governance:** Stage 02 distinguishes risk classification from evidence of guardrail posture; Stage 07 checks that model output cannot change identity, permissions, policy, approval, or dispatch authority.
- **Cost and scalability:** Stage 09 distinguishes 500 catalog rows from concurrency, gives p95 a defensible sample size or removes it, and preserves unknown local-model price/usage as unknown.

## Operating rules

- Work on one stage at a time. Finish its loop, report exact outcomes, and stop. The user decides when to start the next stage.
- Preserve the current working tree. Do not commit, reset, clean, delete, stash, or overwrite unrelated files. Never manufacture a “clean release” by dropping existing work.
- Read `AGENTS.md` and the required docs in its exact order before implementation. The official event brief overrides older assumptions; `AGENTS.md`'s safety invariants remain mandatory.
- Before every code change, locate the existing implementation and tests. Extend existing service/adapters/contracts. Do not duplicate subsystems or rebuild already implemented phases.
- If code, state, route, policy, or failure behavior changes, update every affected contract, workflow, architecture document, and evaluation case in the same stage.
- Run only the tests relevant to that stage and report commands, counts, skips, environment limitations, and failures. A test that could not run is `NOT RUN`, never `PASS`.
- Local-model testing is explicitly separate from deterministic CI: scripted fixtures prove deterministic boundaries; Ollama exercises representative model behavior. A local model never decides authorization.

## Research and methodology basis

Use [`docs/RESEARCH_BASIS.md`](../../RESEARCH_BASIS.md) and [`docs/papers/PAPER_SUMMARIES.md`](../../papers/PAPER_SUMMARIES.md) as the repository's research index. Apply the evidence at the level it supports:

- **Official Case 1 PDF, pp. 1–3 and 7:** problem framing, architecture/integration, evaluation, security/governance, resilience/operations, cost/scale, communication/evidence, deliverables, and stated design constraints.
- **`τ`-bench (Yao et al., ICLR 2025):** derive task success from final environment state and repeat stochastic trials; do not transfer its model scores or domains to GAR.
- **Agent Security Bench (Liu et al., 2024):** include direct/indirect prompt-injection and tool/memory attack paths; its reported benchmark results are not GAR results.
- **NIST AI RMF 1.0 / NIST Generative AI Profile:** keep risk identification, measurement, mitigation, governance, and documentation lifecycle-wide; do not claim certification.
- **OWASP LLM application risk taxonomy:** organize attack tests around injection, data exposure, excessive agency, output handling, and resource exhaustion; a mapped control is not a proof of prevention.
- **OpenTelemetry GenAI semantic conventions:** use stable, allowlisted, redacted attributes and explicit unknown usage values. Conventions evolve; avoid logging prompts, secrets, or sensitive tool arguments.
- **OPA integration semantics:** undefined/error/malformed decisions fail closed for protected actions.

## Stop conditions shared by every prompt

Stop and report a blocker instead of guessing when the PDF conflicts with current specifications, a database migration would destroy user data, a local model would require a large download, a required service/credential is unavailable, a safety invariant cannot be preserved, a test demonstrates unauthorized side effects, or the available evidence does not support the proposed claim. Offer the smallest safe next step. Do not hide a failed test by changing the test's expected result without independent justification.
