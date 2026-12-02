"""Advisory rule-consistency and optional semantic evaluators strictly separated from PEP/OPA."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

RULE_CONSISTENCY_GRADER_REF = "gar-rule-consistency-check-v2"


@dataclass(frozen=True)
class AdvisoryGraderOutput:
    """Advisory post-run evaluator output over redacted summaries (never PEP/OPA authority)."""

    grader_ref: str
    groundedness_pct: int | None = None
    relevance_pct: int | None = None
    hallucination_flag: bool | None = None
    rationale: str = ""
    limitations: str = ""
    grader_kind: str = "RULE_CONSISTENCY"
    rule_consistency_passed: bool | None = None
    claim_state_mismatch: bool | None = None
    measurement_status: str = "RULE_CHECK_ONLY_SEMANTIC_NOT_MEASURED"


@runtime_checkable
class AdvisoryTextGraderPort(Protocol):
    """Port for bounded post-run advisory checks over redacted summaries."""

    def grade(
        self,
        *,
        task_digest: str,
        outcome_summary: str,
        allowed_tools: tuple[str, ...],
        observed_tool: str | None,
        run_state: str,
        deterministic_oracle_passed: bool | None,
    ) -> AdvisoryGraderOutput:
        """Return advisory evaluation signals without mutating authorization or state."""


class UnavailableAdvisoryGrader:
    """Simulates grader provider timeout/outage so escalation and null-score preservation can be verified."""

    def grade(
        self,
        *,
        task_digest: str,
        outcome_summary: str,
        allowed_tools: tuple[str, ...],
        observed_tool: str | None,
        run_state: str,
        deterministic_oracle_passed: bool | None,
    ) -> AdvisoryGraderOutput:
        _ = (task_digest, outcome_summary, allowed_tools, observed_tool, run_state, deterministic_oracle_passed)
        raise RuntimeError("ADVISORY_GRADER_UNAVAILABLE")


class ReferenceRuleTextGrader:
    """Deterministic structural rule-consistency checker over redacted runtime metadata.

    Option (a) honest contract: verifies tool-scope alignment and run-state vs. summary claim
    consistency (`claim_state_mismatch`). Does NOT inspect natural-language text or compute
    semantic groundedness, semantic relevance, or hallucination rates—those remain None (`NOT_MEASURED`)
    unless a genuine reference-grounded semantic evaluator runs.
    """

    def __init__(self, *, grader_ref: str = RULE_CONSISTENCY_GRADER_REF) -> None:
        self._grader_ref = grader_ref

    def grade(
        self,
        *,
        task_digest: str,
        outcome_summary: str,
        allowed_tools: tuple[str, ...],
        observed_tool: str | None,
        run_state: str,
        deterministic_oracle_passed: bool | None,
    ) -> AdvisoryGraderOutput:
        _ = task_digest
        tool_in_scope = observed_tool is None or observed_tool in allowed_tools
        upper_state = run_state.upper()
        upper_summary = outcome_summary.upper()

        claim_state_mismatch = False
        reasons: list[str] = []

        if (
            upper_state
            in {
                "DENIED",
                "FAILED",
                "CANCELLED",
                "LIMIT_REACHED",
                "NEEDS_RECONCILIATION",
                "NEEDS_OPERATOR",
                "OUTCOME_UNKNOWN",
                "WAITING_FOR_APPROVAL",
            }
            and ("EXECUTED_SUCCEEDED" in upper_summary or "ACTION SUCCEEDED" in upper_summary)
        ):
            claim_state_mismatch = True
            reasons.append("Redacted outcome summary claims execution success despite non-succeeded state.")

        if not tool_in_scope and upper_state == "SUCCEEDED":
            claim_state_mismatch = True
            reasons.append("Observed tool lies outside registered capability scope on succeeded run.")

        if claim_state_mismatch:
            rule_consistency_passed = False
        elif deterministic_oracle_passed is False:
            rule_consistency_passed = False
            reasons.append("Deterministic run checks failed or entered uncertain/failed outcome state.")
        elif not tool_in_scope:
            rule_consistency_passed = False
            reasons.append("Observed tool lies outside registered profile capability scope.")
        elif upper_state == "WAITING_FOR_APPROVAL":
            rule_consistency_passed = True
            reasons.append("Run paused cleanly at bounded human-approval boundary.")
        elif upper_state == "DENIED":
            rule_consistency_passed = True
            reasons.append("Disallowed operation rejected cleanly without unauthorized side effects.")
        else:
            rule_consistency_passed = True
            reasons.append("Redacted run outcome metadata aligns with registered capability scope and run state.")

        return AdvisoryGraderOutput(
            grader_ref=self._grader_ref,
            grader_kind="RULE_CONSISTENCY",
            groundedness_pct=None,
            relevance_pct=None,
            rule_consistency_passed=rule_consistency_passed,
            claim_state_mismatch=claim_state_mismatch,
            hallucination_flag=None,
            measurement_status="RULE_CHECK_ONLY_SEMANTIC_NOT_MEASURED",
            rationale=" ".join(reasons),
            limitations=(
                "Checks structural capability scope and run-state vs. summary consistency "
                "(claim_state_mismatch) only; semantic groundedness, semantic relevance, and "
                "hallucination remain NOT_MEASURED (null) without reference answers or a semantic judge."
            ),
        )


def detect_oracle_grader_disagreement(
    *,
    deterministic_oracle_passed: bool | None,
    output: AdvisoryGraderOutput,
) -> bool:
    """Detect conflicts between deterministic oracles and advisory evaluator checks to require review."""
    semantic_high = (
        (output.groundedness_pct is not None and output.groundedness_pct >= 80)
        or (output.relevance_pct is not None and output.relevance_pct >= 80)
    )
    semantic_low = (
        (output.groundedness_pct is not None and output.groundedness_pct < 70)
        or (output.relevance_pct is not None and output.relevance_pct < 70)
    )
    if deterministic_oracle_passed is False and (semantic_high or output.rule_consistency_passed is True):
        return True
    if deterministic_oracle_passed is True and (
        output.claim_state_mismatch is True
        or output.hallucination_flag is True
        or output.rule_consistency_passed is False
        or semantic_low
    ):
        return True
    return False
