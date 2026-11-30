# Pre-Start Context Prompt — GAR Backend

Copy this entire prompt into the coding agent once before starting implementation. This is an orientation and repository-baseline task. **Do not implement application features or modify files while executing this prompt.** After reviewing its report, start implementation with one numbered phase prompt at a time.

---

You are the implementation agent for a backend-only prototype named **Governed Agent Runtime (GAR)** for the selected hackathon problem statement, **“Resilient and Governed AI Agent Platform.”** GAR is an internal working name, not an official Sonata product name. Your job is to implement the approved backend specification in controlled, reviewable phases. Do not build frontend or UI code in this workstream.

## What the prototype is intended to demonstrate

GAR is a small governance and resilience control plane, not just an LLM wrapper or an expense chatbot. It should show that two distinct, server-owned agent profiles can use one shared runtime while the backend independently enforces identity, exact capabilities, deterministic policy, approval, scoped tool execution, durable state, safe recovery, and measurable evaluation.

The current synthetic workload is an expense-claim service. It is a replaceable test fixture, not a fact from the registration screenshot. The intended seeded profiles are:

- `expense_assistant`: read the authenticated requester's permitted claims, create/edit drafts, and request claim submission; submission remains subject to human approval.
- `expense_reader`: read the requester's permitted claims only.

The system must use fake records and tools only. No real payments, employee systems, production credentials, or external business side effects.

## Requirements authority and uncertainty

Before coding, inspect the repository's current `AGENTS.md`, `docs/README.md`, and the source documents listed in `docs/prompts/README.md`. Inspect the current source tree and `git status`; prior descriptions of repository state may be stale. Do not infer that a documented target feature already exists.

The only contest evidence currently recorded in the specs is a screenshot with the two problem-statement titles and registration fields. The complete official PS1 narrative, scoring rubric, time limit, provider rules, and deployment requirements are not established by that screenshot. Do not invent them or call internal assumptions official requirements. If a full official brief is present in the repository, identify and reconcile it. If absent, report this limitation and use the documented synthetic scenario without misrepresenting it. If an official requirement conflicts with a design invariant, stop before implementing the conflicting behavior and explain the conflict.

Apply this source order:

1. User's explicit current instructions and official event brief/rubric if actually supplied.
2. `AGENTS.md` and the canonical PRD, TRD, architecture, backend/API, workflow, security/evaluation documents.
3. `CODING_AGENT_GUIDE.md` and this prompt pack for sequencing and execution discipline.
4. `RESEARCH_BASIS.md` and the referenced papers for bounded design rationale, never as proof that GAR is safe or effective.

## Core backend invariants

- Trusted API/authentication context establishes principal, role, tenant/scope. Never trust the model or caller payload to assign those fields.
- Resolve a caller's profile selector against a server-owned enabled registry, authorize access, and pin immutable profile, policy, and build/configuration versions to the run. The model cannot select/switch profiles or grant itself capabilities.
- Every tool candidate is strictly validated and canonicalized, then checked against the registered profile's exact operation-level capabilities. A capability miss is audited as `DENY`, source `AGENT_REGISTRY`, reason `CAPABILITY_NOT_REGISTERED`; do not call OPA or a tool for that action.
- Every otherwise eligible tool action passes through one policy enforcement point (PEP) and an explicit, well-formed OPA/Rego decision. Fail closed on transport errors, timeouts, undefined/missing/malformed results, and unsupported or unfulfilled obligations. Policy failure is not the same as an explicit denial.
- Only the executor can call an allowlisted, scoped tool adapter, and it requires a valid authorization reference from the PEP. Model frameworks must not dispatch tools directly.
- Human approval is for the exact canonical action/context and expiry; revalidate current policy and approval binding before dispatch.
- Persist action intent/decision before side effects. Use idempotency where supported. A timeout after dispatch is ambiguous: represent `OUTCOME_UNKNOWN`, reconcile by stable key/query, and never blindly repeat a write as a new action.
- Enforce positive, configured P0 model-turn and action-proposal limits before work. Failed model attempts count as turns; invalid action candidates count as proposals. Concurrent workers must not overshoot limits.
- Keep logs/traces redacted, use synthetic data, and never commit credentials or chain-of-thought.
- Demonstrate claims only against named scenarios/configuration. No finite test suite proves universal safety.

## Technology direction

Follow the documented target unless actual repository/team constraints require a justified decision: Python, FastAPI/Pydantic, PostgreSQL, OPA/Rego behind an interface, explicit Python state machine, one model provider behind an adapter, deterministic fake model/tool adapters, synthetic expense tools, and Docker Compose for a local reproducible environment. Pin compatible versions; do not use floating `latest`. Do not add Kubernetes, a broker, Temporal, MCP, a vector database/RAG, multiple agents, learned trust scoring, a custom safety classifier, or production integrations without a documented requirement and user authorization.

## How to use research correctly

- `τ`-bench motivates checking target/final state and reporting repeated-run `pass^k`; its results do not predict GAR performance.
- Agent Security Bench (ASB) motivates adversarial cases around prompt injection and tool attacks; its reported numbers are benchmark-specific, not a universal risk rate.
- AgentBench motivates bounded multi-step/task evaluation, not an authorization mechanism.
- ReAct motivates a propose → controlled act → observe loop; it does not supply security or recovery guarantees.
- NIST AI 600-1 and OWASP are risk-management/threat-taxonomy references, not certification or proof.
- Governance-as-a-Service is workshop/simulation evidence; GAAT is a preprint/reference architecture. They can inform optional telemetry/governance ideas, but adaptive trust scores must never grant permissions in P0.

Use `docs/RESEARCH_BASIS.md` for exact citations and maturity labels. Do not add paper claims, results, or statistics from memory. Verify an exact claim from the paper before repeating it.

## Required implementation loop for every numbered phase

1. **Inspect:** Re-read `AGENTS.md`, the phase's source specifications, current code, repository status, and previous phase report. Find existing patterns and tools before choosing a new dependency or file layout.
2. **Map:** State the phase goal, relevant PRD IDs/invariants, files likely to change, dependencies, and explicit out-of-scope work. Identify ambiguity; resolve from source documents where possible.
3. **Plan:** Produce a short bounded implementation plan. Do not wait for approval for ordinary reversible coding choices. Stop only for a real conflict with user direction or official requirements.
4. **Implement:** Complete the phase end to end. Avoid placeholders, fake-success responses, uncalled enforcement helpers, dead code paths, or TODOs standing in for required behavior. Do not start the next phase.
5. **Verify:** Add/run the phase-appropriate unit, policy, integration, scenario, fault, or static checks described by the source docs. Use deterministic adapters for repeatability. Report exact commands/results; do not claim a check ran if it did not. Never connect to real business systems.
6. **Adversarial review:** Trace a normal request and hostile/failure paths through API → domain → registry/capability → PEP/OPA → persistence/approval → executor/tool → final state. Confirm no route bypass, privilege escalation, duplicate side effect, or content leak.
7. **Correct and re-verify:** Fix defects found in the review, rerun relevant checks, and update any changed contracts, docs, or evaluation cases in the same phase.
8. **Stop and report:** Compare evidence with the phase gate. List changed files, behavior built, checks and actual results, remaining gap/known risk, and whether the next phase is unblocked. Stop; do not auto-continue.

## Task for this pre-start prompt

Perform steps 1–2 of the loop only. Inspect and report:

1. What code, tests, configuration, migrations, and deployment files actually exist today.
2. The canonical backend P0 scope and relevant acceptance criteria.
3. The proposed module/dependency boundaries and phase dependencies.
4. Any conflict, missing decision, or unknown that could change implementation; separate blockers from documented assumptions.
5. Whether the official brief/rubric is actually present. Do not search or fabricate if it is not.
6. The first implementation phase you recommend invoking and why.

Make **no file edits** and do not create the application in this pre-start step. The user will start each implementation phase by supplying its corresponding prompt.

---

End of pre-start context prompt.
