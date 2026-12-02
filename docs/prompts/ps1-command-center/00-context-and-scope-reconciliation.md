# Phase 00 — Context and Scope Reconciliation

## Goal

Establish an accurate, brief-aligned implementation contract before changing product code. The official Case 1 brief is broader than the original GAR slice. This phase resolves the gap in the repository documents so later work does not implement against stale assumptions.

## Prompt for the coding agent

You are continuing the existing Governed Agent Runtime prototype for the Sonata–IISc Case 1 problem statement, “Resilient and Governed AI Agent Platform.” This is a scope reconciliation task, not a feature implementation task.

### Read and inspect

1. Read AGENTS.md and the document index, then PRD, TRD, system architecture, backend specification, API/data contracts, workflows, security/evaluation, pipeline architecture, research basis, and coding-agent guide.
2. Inspect the actual backend, migrations, frontend, configuration, dependency locks, and tests. Check the current working-tree changes before editing.
3. Read the official Case 1 PDF and rubric supplied by the user. The current file is C:/Users/tms10/Downloads/Sonata-IISc Day_Sonata_AI_Internship_Case_Problems.pdf. If it cannot be accessed at that path, locate the user-provided copy; if no copy is accessible, stop and report that blocker. Do not reconstruct the brief from memory or from the registration screenshot.
4. Compare each official requirement with actual code and evidence. Mark it implemented, partial, absent, proposed, or not applicable, with file/test evidence where available. A documented target is not implementation evidence; an existing test file is not a passing test result.

### Required outputs

Update only the affected specifications and indices so the agreed prototype target clearly distinguishes:

- Existing verified runtime foundation from new command-center work.
- Inventory records from executable, onboarded runtime profiles.
- Synthetic catalog simulation from real discovery/connectors.
- Three explainable risk tiers and which operational/evaluation controls each tier changes.
- Offline evaluation from sampled online evaluation; deterministic oracles from model graders and human review.
- Telemetry, incident lifecycle, resilience/failover, cost visibility, and role-oriented outputs.
- Minimum viable demonstration from optional extensions and production-only integrations.
- Each requirement, owner/component, acceptance evidence, dependency, and explicit non-goal.

Use realistic, reviewable scope: a deterministic synthetic heterogeneous catalog can represent approximately 500 agent records and support scale testing. Do not claim connection to 500 real agents. The prototype may support a small number of controllable GAR profiles; external inventory entries remain observed/unmanaged unless an actual connector and permission boundary are implemented.

Define the smallest coherent demonstration that covers the brief: a high-impact synthetic agent, its risk rationale and evaluation gates, one governed run, one measurable quality/operational signal, an incident or injected dependency failure, a safe containment/recovery path, and a sample assessment report. Identify what can be credibly measured during the hackathon and avoid invented thresholds.

### Research use

Use docs/RESEARCH_BASIS.md and verify exact claims against its linked/local sources. Map NIST AI RMF/GenAI Profile to lifecycle risk and evidence; OWASP and Agent Security Bench to threat scenarios; τ-bench to final-state and repeated-run evaluation; OpenTelemetry conventions to telemetry naming. Do not copy benchmark numbers as GAR results, use an LLM as an authorization engine, or claim the cited work proves our design.

### Constraints

- Make no application/source, migration, UI, or test changes in this phase.
- You may edit product/research/architecture/workflow/quality specifications and their indexes where needed to make the official brief authoritative.
- Preserve existing invariants in AGENTS.md. If a literal conflict remains, document it and stop before resolving that conflict in implementation.
- Do not change technologies merely to sound enterprise-grade. State the reason and evidence for any proposed dependency or service.

### Completion report and stop

Report a requirement-by-requirement gap matrix, the agreed MVP and exclusions, documents changed, conflicts/unknowns, dependency order, and a phase-by-phase acceptance map. Mark every item using evidence, not confidence language. Stop after this report. Do not start Phase 01 automatically.
