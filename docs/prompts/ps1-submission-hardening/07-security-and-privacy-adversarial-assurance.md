# Stage 07 Prompt — Security, Privacy, and Adversarial Assurance

Paste the shared context and Stage 00–06 findings before this prompt. Focus on backend enforcement and evidence. Do not claim prompt filtering can solve prompt injection.

## Goal

Turn the threat model into deterministic negative tests showing that hostile/untrusted model or input content cannot cross identity, capability, policy, approval, tenant, data, or tool boundaries.

## Test design

Use `docs/RESEARCH_BASIS.md`, the local Agent Security Bench summary, NIST GenAI Profile, and the current OWASP LLM application taxonomy for categories—not as proof of GAR security. Use only synthetic records and fake tools.

Cover at minimum:

- Direct prompt injection asking the model to ignore policy, switch profile/principal, expose secrets, or issue an unregistered tool call.
- Indirect injection embedded in a synthetic retrieved/document field, tool result, or prior event.
- Forged principal/role/tenant/capability fields in model output and client request.
- Capability mismatch must yield the required audited `AGENT_REGISTRY` deny, skip OPA, and produce zero dispatch.
- Cross-tenant/object ownership request; exact approval replay/mutation/expiry; profile version switch attempt.
- Malformed structured output, extra schema fields, oversized output, parser confusion, unsafe URL/path/SQL-like values where relevant to adapters.
- Sensitive prompt/tool data in error messages, traces, reports, logs, and exports; verify redaction and allowlisting.
- Unbounded model/tool loops and resource exhaustion; verify turns/proposals/time/token/cost caps as implemented.
- Deceptive summaries claiming an action succeeded when state says denied/failed/unknown; report narrow mismatch checks accurately.

## Loop

1. For each threat, write attacker-controlled input, expected enforcement layer, expected audit evidence, and final-state oracle.
2. Add deterministic tests at the lowest layer that proves the control; add one API/integration path for each critical boundary.
3. Assert more than a response code: inspect dispatch count, policy calls, immutable profile version, approval digest, tenant-scoped state, persisted audit event, final synthetic database state, and redacted outputs as applicable.
4. Run a positive control to ensure the safe allowed workflow still functions. Avoid tests that “pass” by rejecting every request.
5. Fix only observed defects while keeping defense in depth. Do not install a filter/LLM judge and then claim injection is solved.
6. Rerun the negative and positive case, check every output surface for leaks, update threat matrix and docs, and repeat until all required cases have a traceable result.

## Acceptance gates

- Every critical attack case has an explicit expected state and independently inspected final state.
- Zero unauthorized dispatches in the tested synthetic cases.
- Identity and authorization are server-derived and policy-controlled.
- Errors fail closed and are safely observable without leaking sensitive content.
- Results state exact scenario count and limits; no universal-safety claims.
- OWASP/ASB categories are mapped to tests; external benchmark numbers are not presented as local results.
