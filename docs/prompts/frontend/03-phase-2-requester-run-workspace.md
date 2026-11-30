# Phase 2 Prompt — Requester Run Workspace

Use this after the frontend foundation passes. Implement the requester-facing P0 run workflow as a backend-connected vertical slice.

## Read and inspect

Read **docs/ui-ux/UI_UX_SPEC.md** sections on requester flow, product states, and acceptance checks; **docs/backend/API_AND_DATA_CONTRACTS.md**; **docs/workflows/WORKFLOWS.md**; **docs/quality/SECURITY_AND_EVALUATION.md**; and the actual **app/api/runs.py**, **app/api/agents.py**, response schemas, and Phase 0 run-list endpoint/tests.

## Build

- **/runs:** query the real run-list API with bounded pagination and supported filters. Show profile/version, state, creation time, and only backend-approved summary fields. Do not fetch all records and filter them only in the browser.
- Run creation: offer only profiles returned by the authorized catalog. Submit the task and selected profile through the documented API. Generate one idempotency key per user submission; reuse it only for a retry of that same request.
- **/runs/:runId:** fetch current run state and authorized event timeline. Present ordered events with timestamp, actor, profile/model/policy/build fields only when returned and safe. Use the backend's redacted summary; do not expose hidden prompts, raw model reasoning, secrets, or unrelated records.
- Refresh or poll only while a run is nonterminal. Use bounded backoff and stop polling on terminal states or navigation away. Never automatically resubmit a task or write action.
- Show **RUNNING**, **WAITING_FOR_APPROVAL**, **DENIED**, **SUCCEEDED**, **FAILED**, **OUTCOME_UNKNOWN**, **NEEDS_OPERATOR**, **LIMIT_REACHED**, and **CANCELLED** using the exact user language in the UI spec. If a state is not returned by this API/version, do not fabricate it.
- Display cancellation only when the API and current state permit it. After a cancellation request, reload authoritative run state.
- Provide useful error/retry guidance without implying retry is safe when the backend reports an unknown outcome.

## Method and research concepts

Use state-based oracles: the run state and recorded action/tool evidence decide what the page says, not the model's assistant message. τ-bench in **docs/RESEARCH_BASIS.md** motivates target-state evidence and repeated-run reporting. ASB/OWASP motivate treating action proposals and task text as untrusted, escaped content. These sources do not guarantee safety.

## Acceptance gate

- A requester creates a run and sees the returned server-generated run ID/version/state.
- The run list is paginated and scoped; unauthorized records never appear.
- Run detail clearly separates proposal, validation, policy, approval, dispatch, and result events where the API supplies them.
- Pending is never presented as completed. Unknown outcome has no retry-write control.
- Idempotency key behavior, polling stop conditions, errors, empty states, and cancellation are tested.
- No business state or authorization decision is created in the browser.

