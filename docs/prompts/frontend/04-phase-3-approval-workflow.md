# Phase 3 Prompt — Approval Workflow

Use this after the requester run workspace passes. Implement the approver queue and exact-action review flow. Keep approval authorization and execution entirely server-side.

## Read and inspect

Read **docs/ui-ux/UI_UX_SPEC.md** approval journey and state contract; **docs/workflows/WORKFLOWS.md** approval, expiry, policy-change, and failure flows; **docs/backend/API_AND_DATA_CONTRACTS.md**; **docs/quality/SECURITY_AND_EVALUATION.md** S03–S05 and S18; and actual **app/api/approvals.py**, **app/api/runs.py**, **app/api/schemas.py**, and approval tests.

## Build

- **/approvals:** fetch only the authenticated/demo approver's authorized pending queue. Render honest loading, empty, stale, dependency, and error states.
- **/approvals/:approvalId:** show requester, agent profile/version, action/tool, exact target, material arguments, resource version, policy reason/version, creation/expiry, and digest/reference fields when returned.
- Clearly label generated narrative as secondary. The exact backend-normalized action is the approval subject.
- Present approve and reject as deliberate human choices. Do not preselect a decision, visually pressure the reviewer toward approval, or use model confidence/recommendation as authority.
- Approve or reject only through the decision endpoint. Do not call an execution endpoint from the browser. Do not construct or submit a replacement action payload.
- Disable conflicting decisions after a submission begins, but treat the backend as authoritative. On timeout, reload approval and run state before offering a next step. Handle expired, already-decided, conflict, and revalidation failures explicitly.
- After a decision, refresh approval, run, and event views. Say “decision recorded” unless the backend separately confirms execution.
- Ensure a requester/operator without approval authority cannot see decision controls, while still relying on backend rejection for security.

## Method and research concepts

The workflow is evidence-first human review: a reviewer must inspect the actual action and context before deciding. Bind UI presentation to the backend's exact action digest and revalidation semantics. The paper compendium calls out anti-automation-bias UI as a design implication; use neutral decision presentation and exact action evidence. ASB and OWASP inform the risk of excessive agency and indirect prompt manipulation; NIST AI 600-1 motivates transparent human oversight. These sources do not prove that a human decision is correct.

## Acceptance gate

- Approver can inspect the exact action before decision.
- Approve/reject submits one backend decision and never executes locally.
- Expired, modified, replayed, or conflicting decisions show authoritative backend results.
- UI never describes **APPROVED** as “executed” until the run/action endpoint confirms completion.
- Keyboard and screen-reader names exist for all decision controls; errors are announced.
- Tests prove hidden/disabled controls do not replace backend authorization.

