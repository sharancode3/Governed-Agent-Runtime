# Phase 9 Prompt — Telemetry and Reproducible Backend Demo

Copy this prompt after Phase 8 is reviewed and accepted. Implement this phase only.

---

Implement **Phase 9: Redacted Backend Telemetry and Reproducible Local Demonstration**. Make the backend inspectable and repeatable on a clean local setup. This remains a backend-only phase: no web app, frontend bundle, browser automation, or Playwright.

## Required source reading

`AGENTS.md`; PRD requirements PR-F09 and PR-F12 where applicable; `docs/TRD.md` observability/deployment/security sections; `docs/architecture/PIPELINE_ARCHITECTURE.md`; `docs/architecture/SYSTEM_ARCHITECTURE.md`; `docs/quality/SECURITY_AND_EVALUATION.md`; `docs/RESEARCH_BASIS.md`.

## In scope

1. **P0 evidence:** correlate request, run, action, authorization decision, approval, tool execution, and final state in the durable event/run view. Add structured operational logs with a small allowlist of fields. Rich OpenTelemetry spans/metrics and per-component latency instrumentation are P1 enhancements; do not block the P0 backend gate on optional instrumentation.
2. Redact/omit prompts, private records, raw tool arguments/results, credentials, tokens, and chain-of-thought by default. Synthetic scenario evidence may store only bounded data necessary for its oracle. Include a check/fixture that verifies sensitive values are not emitted in routine telemetry.
3. Record build/configuration, model, policy, registry/profile versions, scenario/repeat metadata, and decision/outcome classifications needed to interpret P0 evidence. Capture latency and token/cost only when actually available. Never fabricate missing provider measurements; treat expanded operational measurements as P1 if they exceed basic demo evidence.
4. Provide pinned local Compose services for API, PostgreSQL, and OPA; keep DB/OPA on a private service network. Add example environment file without secrets, migrations, deterministic seeds, startup/readiness guidance, safe reset, and a reproducible backend demo/evaluation command.
5. Document clean-checkout setup, required optional model-provider secret, offline mode, test/evaluation commands, expected demo flow through API/CLI, and known limitations. Pin container and dependency versions; avoid floating `latest`.
6. Provide liveness/readiness separation and graceful shutdown behavior appropriate to the single-service prototype. Do not claim production-grade deployment, high availability, external audit integrity, or enterprise monitoring.

## Concepts and research use

NIST AI 600-1 motivates lifecycle-aware measurement and risk documentation. OpenTelemetry GenAI conventions can inform later span names/attributes, but conventions evolve and some attributes carry sensitive content; use an allowlist/redaction layer. GAAT is a preprint/reference architecture and Governance-as-a-Service is workshop/simulation evidence: treat them as optional inspiration, not required P0 controls or proven outcomes. Keep runtime telemetry separate from the offline scenario evidence report.

## Exit gate

- A clean checkout can start backend dependencies, apply migrations/seeds, run deterministic acceptance scenarios, and stop/reset using documented commands.
- Readiness accurately reflects API plus required services; secrets are not exposed by health or logs.
- Run/action events can be correlated end to end without storing raw chain-of-thought or unrestricted content.
- Telemetry redaction is checked, not merely described.
- The demo identifies exact build/configuration and gives reproducible scenario evidence.
- There is no frontend source, frontend package, browser test, or UI dependency added in this phase.

## Required loop and report

Follow the eight-step loop in `00-project-context.md`. Reproduce the documented clean setup, inspect the telemetry for sensitive values, run the offline evaluation and smoke flow, fix any setup/redaction issue, and rerun. Implement only backend packaging/telemetry. Report exact setup/evaluation commands and results, required secrets (names only, never values), redaction evidence, and P0 acceptance gaps. Stop; do not start optional P1 Phase 10 unless the user asks.

---

End of Phase 9 prompt.
