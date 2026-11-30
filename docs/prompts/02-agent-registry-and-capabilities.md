# Phase 2 Prompt — Agent Registry and Capabilities

Copy this prompt after Phase 1 is reviewed and accepted. Implement this phase only.

---

Implement **Phase 2: Agent Registry and Independent Capability Enforcement** for GAR. The purpose is to prove that profiles are server-owned, versioned configurations and that profile-specific permissions are enforced independently from model output and policy.

## Required source reading

`AGENTS.md`; PRD requirements PR-F01, PR-F02, PR-F16 and acceptance criteria 5–7; `docs/TRD.md` profile/identity sections; `docs/backend/BACKEND_SPEC.md`; `docs/backend/API_AND_DATA_CONTRACTS.md`; `docs/workflows/WORKFLOWS.md`; `docs/quality/SECURITY_AND_EVALUATION.md` cases S11, S23, S24.

## In scope

1. Implement a server-owned profile registry/resolver and safe read-only catalog service. Seed immutable versioned profiles `expense_assistant` and `expense_reader` over the same runtime/tool set, with exact operation identifiers and explicit model/policy/budget references as required by the contracts.
2. Model profile versions as immutable configuration. Any effective configuration change requires a new version; existing runs must retain the exact profile/version resolved at creation.
3. Treat `agent_profile_id` from a request as an untrusted selector. Resolve it server-side, enforce caller access/enabled status, and return a safe error for unknown, disabled, or unauthorized selections without leaking profile configuration or creating a runnable run.
4. Implement the independent agent capability check for a validated canonical operation. If the operation is absent from the selected profile's allowlist, create the domain authorization record with decision `DENY`, source `AGENT_REGISTRY`, reason `CAPABILITY_NOT_REGISTERED`, and registry version. This path must stop before OPA and any tool adapter.
5. Keep catalog and capability behavior behind application/domain interfaces so later persistence and API phases can replace in-memory/bootstrap storage without changing the authorization contract. If using temporary seed configuration, make its temporary status explicit and do not claim durable registry persistence yet.
6. Apply the same runtime and capability check to both profiles; do not fork separate agent execution code.

## Concepts and method

Use least privilege and exact operation-level allowlists. Profile selection is identity/configuration resolution, not authorization by user-supplied string. The registry capability check and policy decision are separate controls: an OPA allow cannot override a missing profile capability. ASB/OWASP motivate testing tool misuse and excessive agency, but do not prove these controls complete.

## Required scenarios and exit gate

- Assistant profile resolves to its pinned version; reader profile resolves to its pinned version.
- Reader may read within the requester scope but is denied for create/submit operations even if a later policy would allow them.
- Capability denial is recorded with the exact source/reason/version and makes zero OPA and zero tool calls.
- Unknown, disabled, and caller-unauthorized profile selectors are rejected before model work and do not produce a runnable run.
- Model-provided profile, role, tenant, or capability fields cannot alter resolved server context.
- Same capability check is applied through the single common action path.

Add deterministic unit/application tests for these properties using the existing domain model. Do not build P1 profile authoring/activation/revocation APIs here; P0 catalog is read-only. Do not add UI.

## Required loop and report

Follow the eight-step loop in `00-project-context.md`. Inspect Phase 1 code and preserve its transition contracts. Implement only this phase, run targeted checks, trace a hostile profile-escalation request, fix and rerun, then stop. Report changed files, profile/capability matrix, evidence for “no OPA/tool call” on capability denial, actual checks, and whether Phase 3 is unblocked. Do not start Phase 3.

---

End of Phase 2 prompt.
