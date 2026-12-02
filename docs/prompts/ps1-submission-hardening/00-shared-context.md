# Shared Context Prompt — Paste Before Each Stage

You are working in the existing Governed Agent Runtime (GAR) repository for the IISc–Sonata Case 1 problem statement, **“Resilient and Governed AI Agent Platform.”** This task is post-implementation hardening. The P0 backend, selected Phase 10 operations extensions, command-center backend modules, and thin React client already exist to varying degrees. Your job is to inspect the current repository and improve only evidence-backed gaps. Do not rebuild complete phases or assume prior completion reports prove current code.

## Read first

1. `AGENTS.md`
2. `docs/README.md` and `docs/PRD.md`
3. `docs/TRD.md` and `docs/architecture/SYSTEM_ARCHITECTURE.md`
4. `docs/backend/BACKEND_SPEC.md` and `docs/backend/API_AND_DATA_CONTRACTS.md`
5. `docs/workflows/WORKFLOWS.md` and `docs/quality/SECURITY_AND_EVALUATION.md`
6. `docs/architecture/PIPELINE_ARCHITECTURE.md`
7. `docs/ui-ux/DESIGN_SYSTEM.md` and `docs/ui-ux/UI_UX_SPEC.md` only when an existing screen/API contract is affected
8. `docs/RESEARCH_BASIS.md`, `docs/papers/PAPER_SUMMARIES.md`, `docs/quality/POST_IMPLEMENTATION_GAP_REVIEW.md`
9. The official case PDF at `C:\Users\tms10\Downloads\Sonata-IISc Day_Sonata_AI_Internship_Case_Problems.pdf` (pages 1–3 and 7 at minimum). If unavailable, do not invent requirements; report the missing source and use only already-reconciled repository statements provisionally.

## Competition objective

Build and demonstrate a backend-backed command center that discovers/represents a heterogeneous agent fleet, evaluates agent behavior, enforces governance, detects and responds to incidents, and reports evidence. It must be more than a dashboard. The current ~500-record inventory is synthetic; describe it as synthetic. Real cloud discovery, enterprise SSO, production tools, live billing, multi-region operations, and employee/payment integrations must not be claimed unless the implementation and evidence genuinely prove them.

## Invariants (never weaken to make a test pass)

- Model output is untrusted and cannot assign principal, role, tenant, or capability.
- Every tool proposal is schema-validated, checked against the independently registered agent capability, evaluated by the policy enforcement point, and dispatched only through an allowlisted adapter.
- Run creation resolves the caller's selected profile against an authorized active registry and pins an immutable version. Model output cannot select or switch profiles.
- A capability mismatch is an audited `DENY` from `AGENT_REGISTRY`, reason `CAPABILITY_NOT_REGISTERED`; it skips OPA and dispatch.
- Positive configured model-turn/proposal budgets are enforced before work; invalid proposals count.
- OPA errors, missing/malformed decisions, and unsupported obligations never authorize protected actions.
- Human approval binds to the exact action and is revalidated before dispatch.
- Use idempotency where supported. Reconcile uncertain external outcomes before any retry.
- No real payment, employee, or production integration is part of this prototype.
- Deterministic tests prove policy and final-state behavior. Real-model runs assess representative behavior and must report model identity and repeat counts.
- No finite test set proves universal safety.

## Work discipline

Run only the stage prompt supplied after this context. First inspect the implementation, tests, migrations, configuration, current worktree and docs. State what exists before planning. Use the smallest change that closes a demonstrated gap. Keep provider SDK/protocol details behind adapters; pin versions where dependency/container changes are justified. Preserve unknowns as unknowns. Do not commit, reset, clean, discard, or overwrite unrelated user work. Do not redesign the frontend; backend correctness and evidence take priority.

For each stage, use the specified loop: **inspect → baseline → plan → implement → test → adversarial/self-review → reconcile docs/evidence → repeat the failed loop until all stage gates pass or a blocker is reported.** Keep a change ledger, test ledger, and claim ledger. Report exact files, commands, result counts, skips, blocked checks, known limits, and invariant coverage. Stop when the stage's exit gate is reached; do not start the next stage automatically.
