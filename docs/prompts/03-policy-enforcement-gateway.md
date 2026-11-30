# Phase 3 Prompt — Policy Enforcement Gateway

Copy this prompt after Phase 2 is reviewed and accepted. Implement this phase only.

---

Implement **Phase 3: OPA/Rego Policy Enforcement and the Action Gateway**. The backend must have one enforceable route from an untrusted model proposal to a possible tool execution. A model's explanation, confidence, prompt, or structured output is never authorization.

## Required source reading

`AGENTS.md`; PRD requirements PR-F03, PR-F04, PR-F07; `docs/TRD.md` policy/model/security sections; `docs/backend/BACKEND_SPEC.md`; `docs/backend/API_AND_DATA_CONTRACTS.md`; `docs/architecture/PIPELINE_ARCHITECTURE.md`; `docs/workflows/WORKFLOWS.md`; `docs/quality/SECURITY_AND_EVALUATION.md` policy cases.

## In scope

1. Define canonical policy input using only validated action data, server-derived principal/scope, pinned profile/version and policy reference, and trusted resource facts. Do not serialize framework/provider objects or accept model-declared identity as authoritative.
2. Implement a policy client interface and OPA adapter with explicit timeout/error classification. Keep transport-specific response parsing outside domain/application policy contracts.
3. Define/implement Rego rules for the documented synthetic matrix: requester-owned read, draft operations, submission requiring approval, cross-owner read denial, disallowed payment/payout operations, and missing/unknown context. Use default-deny and explicit reason/policy version metadata according to the API contract.
4. Implement the PEP/action gateway in the prescribed order: strict validation/canonicalization → profile capability gate → OPA decision for eligible actions → enforce obligations → produce the domain decision or exact approval requirement → issue an execution authorization reference only for an explicit valid allow or approved-and-revalidated path. Route decision/audit events through the defined persistence port; Phase 4 wires its durable implementation. The executor/tool adapter must reject calls without a valid reference.
5. Treat OPA transport error, timeout, missing `result`, undefined decision, malformed result, unknown decision, or unsupported/unfulfilled obligation as a policy/decision failure that blocks protected execution. Do not mislabel dependency failure as explicit `DENY`.
6. Capability misses continue to use the Phase 2 `AGENT_REGISTRY` denial and must skip OPA. Ensure no alternate service path can call tools directly.
7. Add versioned policy fixtures and Rego tests for allow, deny, approval, missing context, boundary values, and default deny. Keep deterministic unit tests for PEP order and failure handling.

## Concepts and method

This is a policy-enforcement point (PEP) in front of a policy decision point (PDP). The registry capability set and OPA business policy are independent gates. Canonicalization ensures approval, idempotency, and audit refer to one stable action. OPA's HTTP integration can return success without a decision result; absent/undefined must fail closed. Recheck policy before every actual side effect, including after approval or recovery.

## Exit gate

- No protected adapter invocation is possible without a validated execution authorization reference minted by the PEP.
- Capability denial occurs before OPA and tool invocation.
- Explicit deny, policy dependency failure, and validation rejection remain distinct in records and responses.
- Missing/malformed/undefined OPA responses and unknown obligations cannot authorize execution.
- Policy tests cover all documented synthetic action outcomes and policy version is traceable.
- Tests demonstrate the executor/gateway boundary rather than only testing a helper function in isolation.

## Required loop and report

Follow the eight-step loop in `00-project-context.md`. Trace every call path into each tool adapter. Implement only policy and gateway behavior needed by this contract; do not invent durable storage or add persistence schema before Phase 4. Run Rego and backend checks, adversarially inspect bypasses and fail-open paths, correct and rerun, then stop. Report policy decision contract, exact failure mapping, actual test commands/results, any specification ambiguity, and whether Phase 4 is unblocked. Do not start Phase 4.

---

End of Phase 3 prompt.
