# Phase 01 — Fleet Inventory and Risk Tiers

## Goal

Give the command center a trustworthy inventory foundation and explainable risk classification. Inventory must represent discovered, assessed, onboarded, active, suspended, and retired states without pretending all listed agents can be governed by GAR.

## Prompt for the coding agent

Implement only the inventory and risk-tier slice approved in Phase 00. Read AGENTS.md, the Phase 00 report, current PRD/TRD/architecture/contracts, migrations, registry code, API patterns, and relevant evaluation cases. Inspect the working tree first.

### Build

1. Define a canonical inventory asset separate from the runtime execution profile. Include documented fields needed by the official brief: stable asset ID, display name, owner, purpose, business criticality, provider/model/version, framework, tools/capabilities, data sources and sensitivity, permissions, environment, deployment status, discovery/source, last-seen timestamp, lifecycle/onboarding state, and evidence/provenance.
2. Define data validation, field sensitivity, safe defaults, and lifecycle transitions. Unknown provider/model/owner/permissions must remain explicitly unknown; never infer them from model text.
3. Implement the three approved risk tiers using a transparent rule set based on business criticality, data sensitivity, permission breadth, external exposure, and side-effect impact. Persist rationale and rule/version. Do not ask an LLM to assign the authoritative tier. Missing critical evidence must trigger review or the conservative tier specified in Phase 00.
4. Make each tier affect concrete controls from the approved policy matrix: assessment depth/frequency, deployment or activation evidence, sampling/review, and containment authority. A tier never grants permission and cannot bypass the existing capability gate, OPA, approval, or identity boundary.
5. Provide a deterministic synthetic import/seed path that can represent roughly 500 diverse inventory records across multiple providers/frameworks/environments. Label all records synthetic. Do not build or claim live vendor discovery connectors. Validate duplicates, malformed rows, unsupported values, and partial imports with a reviewable result.
6. Add paginated/filterable read APIs and role-scoped access consistent with current API conventions. Ensure an inventory entry cannot start a run unless it is separately onboarded as an enabled, authorized GAR profile.
7. Add indexes/constraints only for measured query needs and use migrations compatible with existing data. Keep response contracts versionable.

### Required concepts and references

Use an asset registry/control-plane boundary, provenance, least privilege, data minimization, and explicit risk rationale. NIST AI RMF/GenAI Profile informs lifecycle risk framing; OWASP informs sensitive-data and excessive-agency threats. Cite sources in updated docs, but do not claim compliance or certification.

### Acceptance gate

- Synthetic import is deterministic, idempotent, validated, and visibly labeled.
- A scale fixture of approximately 500 assets can be listed, filtered, and paginated without changing runtime behavior.
- Risk tier and rationale are stable for the same evidence and rule version; missing evidence is not silently treated as low risk.
- Unmanaged inventory cannot execute; runtime profile capability enforcement remains independent.
- Access control, tenant/scope filtering, audit fields, and migrations are covered by tests.
- Update PRD, schema/API contracts, architecture, workflow, and evaluation cases in the same phase.

### Work loop and report

Inspect → map Phase 00 requirement IDs → write a bounded plan → implement the end-to-end inventory path → run relevant tests → test malformed/untrusted/unauthorized imports and inventory-to-runtime boundaries → correct and re-run. Report exact files, endpoints, migration, risk matrix, test commands/results, synthetic-vs-live limits, and whether Phase 02 is unblocked. Stop.
