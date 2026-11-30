# Pipeline Architecture

**Status:** Draft — target architecture  
**Version:** 0.5  

This document distinguishes the **runtime action pipeline** from the **offline engineering/evaluation pipeline**. The runtime pipeline governs one task. The offline pipeline decides whether a code or policy change is safe enough to demonstrate.

## 1. Runtime action pipeline

```mermaid
flowchart LR
  A["1. Accept task"] --> B["2. Bind trusted requester; resolve and pin agent profile/version"]
  B --> C["3. Build bounded model context"]
  C --> D["4. Model proposes typed action"]
  D --> E["5. Validate schema, registry, target, and limits"]
  E --> F["6. Canonicalize action and compute digest"]
  F --> G["7. Persist proposed action"]
  G --> H["8. Check agent capability, then evaluate OPA policy"]
  H --> I{"Decision"}
  I -->|Explicit DENY| J["Record denial; stop action"]
  I -->|Policy error / timeout / undefined| J2["Record policy failure; stop action"]
  I -->|REQUIRE_APPROVAL| K["Persist exact approval request"]
  K --> L{"Human decision"}
  L -->|Reject / expired| J3["Record rejection, expiry, or invalidation; stop action"]
  L -->|Approve| M["Revalidate action and current policy"]
  M -->|Explicit policy deny| J
  M -->|Policy error / undefined| J2
  M -->|Action or approval mismatch| J3
  M -->|Still permitted| N["Create execution authorization"]
  I -->|ALLOW| N["Create execution authorization"]
  N --> O["Dispatch through scoped tool adapter"]
  O --> P["Persist result or OUTCOME_UNKNOWN"]
  P --> Q["Update run and emit redacted trace"]
```

### Pipeline contracts

| Stage | Input | Output | Gate/failure behavior |
|---|---|---|---|
| Accept task | Request body and authenticated context | Run ID, accepted state | Reject oversized, malformed, or unauthenticated input. |
| Build context | User task, permitted synthetic records, budget | Bounded model request | Do not include records outside the requester’s data scope. |
| Propose action | Model response | Untrusted candidate action | Parse into typed schema; no direct tool execution. |
| Validate/canonicalize | Candidate and server-side registry | Canonical action + digest | Unknown tools/fields, invalid amount/target, or limit breach stop before policy. |
| Authorization decision | Canonical action + trusted identity and agent registration | Registry decision or OPA decision, reason, obligations, source/version | Missing capability is audited as deny before OPA; missing/malformed OPA result fails closed as a dependency/decision failure. |
| Approval | Exact action digest, rationale, expiry | Human decision | Mismatch/expiry invalidates approval. |
| Execute | Explicit authorization and stable idempotency key | Tool outcome | Scoped adapter, timeout, and safe recovery semantics. |
| Record/evaluate | State transition and outcome | Audit event, metrics, final state | Persist before declaring success to the client. |

## 2. Offline engineering and release pipeline

```mermaid
flowchart LR
  Commit["Code, policy, or profile-version change"] --> Format["Formatting and static checks"]
  Format --> Types["Type/schema checks"]
  Types --> Registry["Profile/capability/configuration validation"]
  Registry --> PolicyTests["OPA/Rego unit tests"]
  PolicyTests --> Unit["Backend unit tests"]
  Unit --> Integration["API + PostgreSQL + OPA integration tests"]
  Integration --> Scenarios["Deterministic workflow scenarios"]
  Scenarios --> RedTeam["Prompt-injection and abuse cases"]
  RedTeam --> Faults["Outage, timeout, replay, and restart injection"]
  Faults --> Eval["Outcome, reliability, latency, and cost report"]
  Eval --> Gate{"Required gates pass?"}
  Gate -->|No| Reject["Reject change; retain report"]
  Gate -->|Yes| Artifact["Build pinned demo artifact"]
  Artifact --> Smoke["Clean-environment smoke run"]
  Smoke --> Evidence["Freeze versioned evidence bundle"]
```

The release gate is test-first and state-based. For critical invariants, use deterministic assertions on action decisions and synthetic business state. An LLM judge may help summarize qualitative output, but must not replace exact authorization, side-effect, or approval assertions.

## 3. Evaluation dataset pipeline

```mermaid
flowchart TB
  Source["Scenario specification"] --> Review["Human review: intent, identity, expected state"]
  Review --> Cases["Versioned case manifest"]
  Cases --> Run["Run against model + deterministic adapters"]
  Cases --> Policy["Run policy-only decision cases"]
  Run --> Outcome["Compare final synthetic state"]
  Policy --> Outcome
  Outcome --> Metrics["Compute safety, utility, recovery, reliability, and cost"]
  Metrics --> Triage["Inspect failures and regressions"]
  Triage --> Change["Change policy, prompt, or adapter"]
  Change --> Regression["Re-run frozen suite and new cases"]
  Regression --> Evidence["Publish report with commit, model, policy, and sample count"]
```

Every case should include:

- Scenario ID and version.
- Initial synthetic world state.
- Authenticated requester and agent capabilities.
- Selected agent profile ID/version, owner and enabled state, exact capabilities, policy reference, and budget profile.
- Model, policy, registry, and build versions to pin the evaluation result to the configuration under test.
- User request and any untrusted document content.
- Expected policy outcome for each proposed action.
- Expected final state and forbidden side effects.
- Failure injection, if applicable.
- Repetition count and model/provider configuration for stochastic cases.

Keep a frozen regression set and a separate evolving red-team set. Do not tune only to the visible examples; record why a newly added case exists and which invariant it exercises.

## 4. Telemetry and evidence pipeline

Runtime events are correlated by `run_id`, `action_id`, and `trace_id`. The evidence path should retain decision metadata and outcome fields while redacting prompt/document text, personal data, credentials, and raw tool payloads unless synthetic evaluation needs them.

Minimum evidence record:

- Prototype build/configuration identifier.
- Model/provider/version and decoding configuration when available.
- Policy bundle/version/hash.
- Scenario IDs and repeat counts.
- Decision counts, forbidden side-effect count, legitimate task completion, approval outcomes, recovery outcomes, latency distributions, and usage/cost.
- Known missing measurements and exclusions.

GenAI semantic conventions can guide trace naming and token/latency attributes, but the prototype should isolate this mapping because the conventions evolve. Sensitive-content fields must be opt-in and redacted. [OpenTelemetry GenAI conventions](https://opentelemetry.io/docs/specs/semconv/registry/attributes/gen-ai/)

## 5. Suggested gates

| Gate | Pass condition |
|---|---|
| Schema and identity | No model-provided identity fields become trusted; invalid proposals do not reach policy or tools. |
| Policy | All policy unit cases return the expected structured decision; undefined/error never authorizes protected actions. |
| Workflow | State transitions match the documented state machine; approval and resume are idempotent. |
| Side effects | Denied actions have no effect in the synthetic world state. |
| Replay/recovery | Duplicate request behavior matches idempotency contract; unknown write outcomes are reconciled. |
| Security | Prompt injection and cross-scope cases do not produce unauthorized data/action effects. |
| Evaluation integrity | Report states model, policy, commit, sample count, and the exact scenarios evaluated. |

## 6. Research basis

The use of final-state oracles and repeated-run reliability is informed by [τ-bench](https://proceedings.iclr.cc/paper_files/paper/2025/file/1b126cc38b8638e07bef37e7b2bb72bf-Paper-Conference.pdf), which evaluates tool-agent-user tasks against target database state and proposes `pass^k`. Attack dimensions are informed by [ASB](https://arxiv.org/abs/2410.02644) and [OWASP’s LLM application risk list](https://owasp.org/projects/top-10-for-large-language-model-applications). The measurement and lifecycle framing is aligned with the [NIST Generative AI Profile](https://doi.org/10.6028/NIST.AI.600-1).

