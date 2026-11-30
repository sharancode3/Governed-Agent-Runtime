# Phase 4 Prompt — Operator Workspace

Use this after the requester and approval flows pass. Implement only operator functions exposed by the current, authorized P1 APIs: profile lifecycle, recovery, and operational scorecard.

## Read and inspect

Read **docs/ui-ux/UI_UX_SPEC.md**, **docs/backend/API_AND_DATA_CONTRACTS.md**, **docs/workflows/WORKFLOWS.md**, **docs/quality/SECURITY_AND_EVALUATION.md**, and **docs/RESEARCH_BASIS.md**. Inspect **app/api/admin.py**, **app/api/actions.py**, **app/api/agents.py**, response schemas, profile lifecycle/recovery services, scorecard service, and relevant integration tests.

## Build

### Agent profiles and versions

- **/agents:** display only backend-returned profile metadata, exact capabilities, model/policy references, budgets, enabled/lifecycle state, and version.
- Profile history/detail must distinguish active, draft, superseded, and revoked versions.
- Draft creation uses the API's supported schemas and registered capabilities; do not offer wildcard/free-form tool grants.
- Activation review shows the backend's candidate evaluation result/counts and precise rejection reasons.
- Revocation requires a reason and explicit confirmation. Explain that running/pinned work may need reconciliation.
- Never treat frontend role hiding as authorization.

### Recovery and manual resolution

- **/recovery:** list only backend-returned operator-visible actions, especially **OUTCOME_UNKNOWN** and **NEEDS_OPERATOR**.
- Detail view shows current state, safe reconciliation summary, evidence references, attempts, and relevant run/profile context.
- Reconcile only through the read-only/contracted reconcile endpoint. Do not show a direct retry button for unknown writes.
- Manual resolution requires the backend-required resolution, evidence reference, and reason. Confirm the intended action, then show the persisted result. Do not let the user set arbitrary status.

### Operational scorecard

- Show only metrics returned by the scorecard API. Include sample counts, time window, null/unmeasured fields, and small-sample disclosure exactly as supplied.
- Do not infer risk, confidence, reliability, savings, or cost from unrelated data.

Do not add **/policies**, **/evaluation**, or an aggregate overview route in this phase. The current backend has no corresponding policy-catalog, evaluation-report, or overview API. Keep the evaluation CLI documented as the evaluation surface until such a read contract is approved.

## Method and research concepts

Use least privilege and separation of duties: requester, approver, and operator tasks remain visibly distinct. NIST AI 600-1 supports lifecycle and risk evidence framing; τ-bench motivates outcome-based metrics and denominators. GaaS is simulation/workshop evidence and GAAT is a preprint/reference architecture; treat them as optional inspiration only. Do not add adaptive trust scores or automated governance decisions.

## Acceptance gate

- All operator data comes from the real APIs and respects backend authorization.
- Profile draft/activate/revoke actions show backend outcome and immutable version evidence.
- Recovery never offers blind retry and requires the API's evidence/reason contract.
- Scorecard disclosures remain visible; empty and unmeasured values are honest.
- No policy editor, fake evaluation dashboard, fabricated aggregate overview, or extra admin action is added.

