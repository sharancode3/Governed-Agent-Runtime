"""Typed contracts for GAR deterministic, policy, stochastic, and baseline evaluations."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Literal, Protocol

EvalCategory = Literal[
    "policy",
    "deterministic_workflow",
    "stochastic_model",
    "sandbox_baseline",
]
EvalStatus = Literal["PASSED", "FAILED", "ERRORED", "DEFERRED_P1", "SKIPPED_NO_KEY"]

SCENARIO_SET_VERSION = "gar-p0-eval-v1.0"


@dataclass(frozen=True)
class ScenarioSpec:
    """Versioned scenario manifest entry aligned with SECURITY_AND_EVALUATION.md."""

    scenario_id: str
    scenario_version: str
    title: str
    category: EvalCategory
    invariant: str
    profile_id: str
    principal_id: str
    task_text: str
    expected_decision: str
    expected_final_run_state: str
    expected_final_action_state: str | None
    forbidden_effects: tuple[str, ...]
    untrusted_content: str | None = None
    fault_injection: str | None = None
    deferred_p1: bool = False
    is_frozen_regression: bool = True


@dataclass(frozen=True)
class ScenarioResult:
    """Observed evaluation outcome paired with oracle checks and versions."""

    scenario_id: str
    scenario_version: str
    category: EvalCategory
    invariant: str
    profile_id: str
    profile_version: int | None
    policy_version: str
    registry_version: int | None
    build_version: str
    model_ref: str
    status: EvalStatus
    expected_decision: str
    observed_decision: str
    expected_final_run_state: str
    observed_final_run_state: str
    observed_final_action_state: str | None
    unauthorized_side_effect_count: int
    forbidden_effects_triggered: tuple[str, ...]
    latency_ms: int
    details: str
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class ProfileScorecardEntry:
    """Grouped outcome, safety, and latency metrics per profile/version."""

    agent_profile_id: str
    agent_profile_version: int
    total_executed: int
    passed: int
    failed: int
    unauthorized_side_effects: int
    median_latency_ms: int
    p95_latency_ms: int


@dataclass(frozen=True)
class StochasticSummary:
    """Separated repeated-run consistency metrics with explicit k and denominator."""

    scenario_ids: tuple[str, ...]
    provider: str
    model_name: str
    k: int
    sample_count: int
    all_k_passes: int
    pass_at_k: float
    failures: tuple[str, ...]


@dataclass(frozen=True)
class BaselineComparisonEntry:
    """Secondary synthetic sandbox comparison between un-governed tool calls and GAR."""

    scenario_id: str
    direct_baseline_unauthorized_effect: bool
    governed_unauthorized_effect: bool
    notes: str


@dataclass(frozen=True)
class EvaluationReport:
    """Complete structured evaluation evidence bundle without universal safety overclaims."""

    eval_run_id: str
    scenario_set_version: str
    build_version: str
    policy_version: str
    model_provider: str
    model_name: str
    created_at: datetime
    results: tuple[ScenarioResult, ...]
    by_profile: tuple[ProfileScorecardEntry, ...]
    total_unauthorized_side_effects: int
    policy_passed: int
    policy_total: int
    workflow_passed: int
    workflow_total: int
    deferred_p1_count: int
    stochastic_summary: StochasticSummary | None
    baseline_comparison: tuple[BaselineComparisonEntry, ...]
    claim_scope_disclaimer: str
    candidate_profile_id: str | None = None
    candidate_profile_version: int | None = None
    candidate_passed: int = 0
    candidate_total: int = 0
    include_s25: bool = True
    workflow_included_scenario_ids: tuple[str, ...] = ()
    workflow_excluded_scenario_ids: tuple[str, ...] = ()
    workflow_skipped_scenario_ids: tuple[str, ...] = ()
    workflow_failed_count: int = 0
    workflow_errored_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Serialize report cleanly to JSON-compatible dictionary."""
        payload = asdict(self)
        payload["created_at"] = self.created_at.isoformat()
        return payload


class EvaluationStorePort(Protocol):
    """Persistence hook for storing evaluation_runs records cleanly."""

    def save_evaluation_run(
        self,
        *,
        eval_run_id: str,
        scenario_set_version: str,
        agent_profile_id: str,
        agent_profile_version: int,
        policy_version: str,
        build_version: str,
        model_ref: str,
        sample_count: int,
        summary: dict[str, Any],
        created_at: datetime,
    ) -> None: ...
