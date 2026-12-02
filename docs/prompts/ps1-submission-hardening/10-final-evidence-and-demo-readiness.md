# Stage 10 Prompt — Evidence Snapshot, Rubric Traceability, and Demo Readiness

Paste the shared context and completed Stage 00–09 reports before this prompt. Make documentation/evidence changes only unless a blocking defect is found; route a defect back to the appropriate stage rather than introducing last-minute features.

## Goal

Prepare a truthful, reproducible submission/demo package mapped to the official Case 1 rubric and deliverables. The purpose is to help judges verify the solution quickly, not to inflate scores or imply production readiness.

## Required artifacts

1. A one-page problem/solution statement: target problem, who benefits, what is governed, differentiation from dashboard-only monitoring, and hard limits.
2. Current architecture diagrams and integration matrix showing implemented/local, synthetic, optional/live-tested, planned, and absent components.
3. End-to-end lifecycle narrative: inventory/assessment → onboarding/version pinning → execute/enforce → observe/evaluate → contain/recover → review/rollback.
4. Evaluation design/results: deterministic gates, model experiment, human-review method, task/repeat counts, confidence/limits, thresholds and their calibration maturity.
5. Security/governance summary: identity, capability, OPA, approval, posture evidence, data handling, threat tests, and residual risk.
6. Resilience/operations evidence: failure matrix, test/drill results, incident/recovery runbook, breaker/fallback behavior, and what remains untested.
7. Cost/scale: exact observed sample sizes, price/usage unknowns, single-node limits, and no invented production savings.
8. Sample Agent Assessment Report regenerated from current evidence with correct denominators and honest metric labels.
9. Demo script with preflight, seed/setup, exact routes/commands, one allowed action, one denied/high-impact action, one injected failure and recovery, report inspection, expected output, timing, and a fallback if local model/PostgreSQL/OPA are unavailable.
10. A source/evidence manifest: Git HEAD SHA; branch; dirty/clean state; list of in-scope diff paths; hashes for generated reports and diagram files; dependency/container/model versions; test command ledger; date; and known blockers. Do not commit or clean the user's tree to manufacture a clean snapshot.

## Loop

1. Map every claim in the package to current source lines, test result, generated report, or external requirement page. Delete or qualify unsupported claims.
2. Cross-check totals and labels between PDF/rubric mapping, PRD, architecture, runbook, sample report, tests, and actual demo output.
3. Walk the demo script in the documented environment if authorized and safe. If a service cannot be exercised, mark the path as unverified and provide a recorded fallback path; do not substitute screenshots as proof of live behavior.
4. Check that no credentials, local prompts, personal data, raw secrets, or unredacted tool arguments appear in committed artifacts.
5. Have a skeptical-review pass: what could a judge reasonably challenge, what evidence answers it, and what is the remaining limitation? Make those limitations visible rather than burying them.
6. Re-run only the affected artifact generation and evidence checks when correcting a discrepancy. Repeat until all claims have a source and every source supports the claim.

## Exit gate

Deliver an evidence manifest, rubric traceability matrix, demo/runbook, explicit limitations, and a final pass/fail/not-run ledger. Do not claim a guaranteed winning score, universal safety, live integration, or a clean/frozen release unless the recorded evidence demonstrates it. Stop and report readiness with remaining risks; do not begin another implementation phase automatically.
