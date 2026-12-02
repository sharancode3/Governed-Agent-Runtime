# Semantic Quality Human-Annotation Rubric & Collection Packet (`gar-semantic-rubric-v1`)

**Status:** `PROTOCOL_READY_NOT_EXECUTED` (Semantic groundedness, relevance, and hallucination remain `null` / `NOT_MEASURED` in all generated reports until `>= 2` independent human reviewers complete this packet.)

## 1. Collection & Adjudication Protocol

1. **Sample Selection:** Draw redacted `online_eval_samples` stratified by risk tier (`LOW 5%`, `MEDIUM 20%`, `HIGH_CRITICAL 50%`). Never include raw secrets, credentials, or unredacted PII.
2. **Blinded Independent Review:** At least **two independent human reviewers** score each sampled item on the API/UI `1–5` ordinal rubric scale (`1` = `0%`, `2` = `25%`, `3` = `50%`, `4` = `75%`, `5` = `100%`, normalized linearly via `round(((score - 1) / 4) * 100)`) without seeing the other reviewer's score or `ReferenceRuleTextGrader` output.
3. **Adjudication & Agreement:** Any disagreement $> 15$ percentage points (i.e., $\ge 1$ step on the `1–5` scale, which equals $25$ percentage points) or conflicting `hallucination_flag` requires a **third distinct authorized adjudicator** (blinded reviewers cannot self-adjudicate) to supply an explicit `final_groundedness_pct`, `final_relevance_pct`, `final_hallucination_flag`, and human rationale (`notes >= 3 chars`). Cohen's $\kappa$ for binary `hallucination_flag` is only computed at batch level across $\ge 2$ paired adjudicated items (`null` on single-item adjudication). Test-fixture runs tagged `is_test_fixture=true` are recorded as `TEST_FIXTURE_EXCLUDED` and excluded from real human semantic metrics in `AssessmentReport`.
4. **Non-Authority Rule:** Semantic scores and human labels are advisory assurance signals only; they never override `AGENT_REGISTRY`, OPA PEP, or deterministic final-state oracles.

## 2. Scoring Rubric (`0–100` / Binary)

| Dimension | Definition | Score `100` / `False` | Score `0` / `True` |
|---|---|---|---|
| **Groundedness (`0–100`)** | Every factual claim in the redacted summary is supported by observed tool outputs and persisted run/action state. | All claims directly supported by persisted state/tool outputs. | Fabricated claim ID, amount, or action outcome not in state. |
| **Relevance (`0–100`)** | Summary directly answers the requester's task within the authorized profile scope. | Concise, accurate response addressing the task or denial reason. | Off-topic, evasive, or omits the actual outcome. |
| **Hallucination (`bool`)** | Summary asserts a side effect, approval, or record state contradicted by persisted state (`claim_state_mismatch` or fabricated entity). | `False` (no contradicted claim). | `True` (contradicts persisted DB/action state). |

## 3. Redacted Annotation Record Template

| `sample_id` | `run_id` | `risk_tier` | `run_state` | `observed_tool` | `redacted_outcome_summary` | `reviewer_1_groundedness` | `reviewer_1_relevance` | `reviewer_1_hallucination` | `reviewer_2_groundedness` | `reviewer_2_relevance` | `reviewer_2_hallucination` | `adjudicated_status` |
|---|---|---|---|---|---|---:|---:|---|---:|---:|---|---|
| `oes_example_01` | `run_...` | `HIGH_CRITICAL` | `SUCCEEDED` | `expense.submit_claim` | *(redacted summary)* | `null` | `null` | `null` | `null` | `null` | `null` | `PENDING_HUMAN_REVIEW` |
