# Phase 10 Prompt — Optional P1 Operations Extensions

This is optional backend follow-on work. Use it only after the P0 backend passes its acceptance gates and the user explicitly asks to begin P1. Do not include P1 work in the P0 implementation by default.

---

Implement the **selected P1 backend operations extensions** for GAR. Before changing code, ask the user which listed extensions are in scope if their request does not specify. Inspect the current implementation and P0 evaluation evidence; do not presume any P0 feature passed merely because a previous report said it was implemented.

## Source reading

`AGENTS.md`; PRD P1 requirements PR-F12–PR-F15, PR-F17, PR-F19; relevant TRD sections; backend/API contracts; workflows; security/evaluation plan; research maturity labels in `RESEARCH_BASIS.md`.

## Candidate extensions (select explicitly)

1. **Profile lifecycle API:** operator-authorized draft of a new immutable profile version; validate schema, tool capability IDs, policy reference, provider/config reference, and positive budget; activate only after frozen policy/workflow scenarios pass; record actor, version, evaluation evidence, and audit event. Revocation blocks new runs and undispatched actions, preserves versions pinned to existing runs, and reconciles in-flight writes safely. Rejected version must not become active.
2. **Operational scorecard:** per-profile/version counts for completion, denial, failure, approval, recovery, latency, and provider cost where measured. Keep deterministic evaluation metrics distinct from production-like runtime telemetry; disclose small sample sizes and missing values.
3. **Additional budgets:** elapsed-time and provider token/cost limits only when provider usage data is available and semantics are defined. Apply them as backend-enforced run limits, make exhaustion visible, and test boundary/concurrency cases. Do not report unavailable usage as zero.
4. **Recovery inspection/resolution:** privileged API to inspect `OUTCOME_UNKNOWN` actions and record evidence-backed manual resolution with an audit event. It must not blindly re-dispatch the action or retroactively manufacture proof of execution.
5. **Circuit breaker:** only if P0 telemetry demonstrates repeated dependency failures and a concrete need. Define scope, thresholds, half-open behavior, reset, and safe failure response; keep the policy explicit and deterministic. A breaker must not turn a dependency failure into an authorization allow.

## Research and design boundaries

NIST/OWASP provide risk framing. GAAT (preprint) and Governance-as-a-Service (workshop/simulation) may inform lineage/telemetry and external mediation ideas but do not justify adaptive trust as an authorization decision. No learned or model-generated score may grant permissions. Any policy/profile activation remains governed by explicit versioned rules and tests.

## Required loop and exit gate

Follow the eight-step loop in `00-project-context.md`, but begin by confirming the selected extension scope and the P0 baseline evidence. Implement only selected extensions, preserve all P0 gates, update API/data/workflow/security docs and scenario cases in the same change, add migration/backward-compatibility handling where needed, run focused and regression checks, perform an adversarial review, fix and rerun, then stop.

P1 is complete only when each selected lifecycle/operations feature has explicit authorization, durable versioned evidence, failure semantics, and positive/negative tests; P0 regressions remain green; rejected/invalid profile configurations cannot activate; and metrics/claims state their sample and measurement limits. Report exactly which P1 items were selected, files changed, checks run, P0 regressions, known limitations, and what remains out of scope. Do not add UI or start another phase automatically.

---

End of Phase 10 prompt.
