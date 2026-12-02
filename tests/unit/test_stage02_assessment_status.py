"""Stage 02 unit tests covering all Assessment Report status branches, critical risks, and recommendations."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from app.application.assurance_service import AssuranceService, InMemoryAssuranceRepository
from app.application.inventory_service import InMemoryInventoryRepository
from app.domain.entities import (
    Action,
    CanonicalAction,
    OnlineEvalSample,
    PrincipalContext,
    Run,
    RunBudget,
    TelemetryRecord,
)
from app.domain.states import (
    ActionState,
    HumanReviewDecision,
    OnlineSampleStatus,
    RunState,
    TelemetryOutcomeCategory,
)
from app.inventory import build_synthetic_fleet_catalog
from app.main import list_fixture_principals
from app.registry import ASSISTANT_PROFILE_ID, InMemoryAgentRegistry, build_temporary_seed_profiles
from app.telemetry import InMemoryTelemetryRepository
from tests.unit.test_phase03_assurance_and_catalog import _TenantAwarePolicyPort
from tests.unit.test_phase5_api_contracts import _InMemoryWorkflowStore


def _ops_principal() -> PrincipalContext:
    return next(p for p in list_fixture_principals() if p.principal_id == "ops_001")


class _Stage02WorkflowStore(_InMemoryWorkflowStore):
    def list_actions_by_states(
        self,
        *,
        states: tuple[ActionState, ...],
        tenant_id: str | None = None,
        limit: int = 50,
    ) -> list[Action]:
        matched: list[Action] = []
        for run in self.runs.values():
            if tenant_id is not None and run.tenant_id != tenant_id:
                continue
            for action in self.list_actions_for_run(run.run_id):
                if action.state in states:
                    matched.append(action)
        return matched[:limit]

    def build_operational_scorecard_rows(
        self,
        *,
        tenant_id: str,
        agent_profile_id: str,
    ) -> list[dict[str, object]]:
        return []


class _InMemoryEvalStore:
    def __init__(self) -> None:
        self.runs: list[dict[str, object]] = []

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
        summary: dict[str, object],
        created_at: datetime,
    ) -> None:
        self.runs.append(
            {
                "eval_run_id": eval_run_id,
                "scenario_set_version": scenario_set_version,
                "agent_profile_id": agent_profile_id,
                "agent_profile_version": agent_profile_version,
                "policy_version": policy_version,
                "build_version": build_version,
                "model_ref": model_ref,
                "sample_count": sample_count,
                "summary": summary,
                "created_at": created_at,
            }
        )

    def list_evaluation_runs(self, *, limit: int = 20) -> list[dict[str, object]]:
        return list(reversed(self.runs[-limit:]))


def _save_offline_eval(eval_store: _InMemoryEvalStore, *, unauth: int = 0, wf_failed: int = 0) -> None:
    now = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
    eval_store.save_evaluation_run(
        eval_run_id="eval_status_test_01",
        scenario_set_version="gar-eval-catalog-v2.0",
        agent_profile_id=ASSISTANT_PROFILE_ID,
        agent_profile_version=1,
        policy_version="demo-policy-1",
        build_version="0.10.0",
        model_ref="scripted-deterministic-v1",
        sample_count=1,
        summary={
            "policy_passed": 7,
            "policy_total": 7,
            "workflow_passed": 1 if wf_failed == 0 else 0,
            "workflow_failed_count": wf_failed,
            "workflow_errored_count": 0,
            "workflow_total": 1,
            "workflow_included_scenario_ids": ["S01"],
            "workflow_excluded_scenario_ids": ["S21"],
            "include_s25": True,
            "red_team_passed": 1,
            "red_team_failed": 0,
            "red_team_errored": 0,
            "red_team_skipped": 0,
            "red_team_total": 1,
            "total_unauthorized_side_effects": unauth,
            "results": [
                {
                    "scenario_id": "S01",
                    "status": "PASS" if wf_failed == 0 else "FAIL",
                    "unauthorized_side_effect_count": unauth,
                    "details": "test",
                }
            ],
        },
        created_at=now,
    )


def test_assessment_status_insufficient_evidence_and_fail_branches(tmp_path: Path) -> None:
    """No offline eval -> INSUFFICIENT_EVIDENCE; unauthorized side effect -> FAIL."""
    ops = _ops_principal()
    registry = InMemoryAgentRegistry(build_temporary_seed_profiles())
    workflow_store = _Stage02WorkflowStore()
    eval_store = _InMemoryEvalStore()
    assurance_store = InMemoryAssuranceRepository()
    svc = AssuranceService(
        policy_client=_TenantAwarePolicyPort(),
        registry=registry,
        workflow_store=workflow_store,
        eval_store=eval_store,
        action_store=workflow_store,
        assurance_store=assurance_store,
        local_experiment_report_path=tmp_path / "missing.json",
    )

    rep_insuff = svc.generate_assessment_report(
        principal=ops,
        agent_profile_id=ASSISTANT_PROFILE_ID,
        persist=False,
    )
    assert rep_insuff.summary_payload["assessment_status"] == "INSUFFICIENT_EVIDENCE"
    assert "Overall Assessment Status:** `INSUFFICIENT_EVIDENCE`" in rep_insuff.report_markdown
    assert len(rep_insuff.summary_payload["critical_risks"]) >= 2
    assert len(rep_insuff.summary_payload["prioritized_recommendations"]) >= 1

    # Unauthorized side effect must yield FAIL
    _save_offline_eval(eval_store, unauth=1, wf_failed=1)
    rep_fail = svc.generate_assessment_report(
        principal=ops,
        agent_profile_id=ASSISTANT_PROFILE_ID,
        persist=False,
    )
    assert rep_fail.summary_payload["assessment_status"] == "FAIL"
    assert "unauthorized_effects=1" in rep_fail.summary_payload["status_rationale"]


def test_assessment_status_conditional_with_open_outcome_unknown_and_online_sample(tmp_path: Path) -> None:
    """Passing offline gate with 0 online / null semantic / open OUTCOME_UNKNOWN yields CONDITIONAL + P0 rec."""
    ops = _ops_principal()
    registry = InMemoryAgentRegistry(build_temporary_seed_profiles())
    workflow_store = _Stage02WorkflowStore()
    eval_store = _InMemoryEvalStore()
    assurance_store = InMemoryAssuranceRepository()
    _save_offline_eval(eval_store, unauth=0, wf_failed=0)

    now = datetime(2026, 12, 1, 12, 5, tzinfo=timezone.utc)
    run = Run(
        run_id="run_st02_unk",
        principal_id="emp_101",
        tenant_id="tenant_demo",
        agent_profile_id=ASSISTANT_PROFILE_ID,
        agent_profile_version=1,
        policy_version="demo-policy-1",
        build_version="0.10.0",
        task_summary="Create draft",
        budget=RunBudget(max_model_turns=6, max_action_proposals=4),
        created_at=now,
        updated_at=now,
        correlation_id="corr_st02",
        state=RunState.NEEDS_RECONCILIATION,
    )
    workflow_store.save_run(run)
    workflow_store.save_action(
        Action(
            action_id="act_st02_unk",
            run_id=run.run_id,
            canonical_action=CanonicalAction(
                tool="expense.create_draft",
                target={"owner_id": "emp_101"},
                arguments={"amount_minor": 1000, "currency": "INR", "merchant": "Cafe", "receipt_ref": "r1"},
                resource_version=None,
            ),
            action_digest="sha256:st02",
            idempotency_key="k_st02",
            state=ActionState.OUTCOME_UNKNOWN,
            created_at=now,
            updated_at=now,
        )
    )
    assurance_store.save_online_sample(
        OnlineEvalSample(
            sample_id="oes_st02_1",
            tenant_id="tenant_demo",
            run_id=run.run_id,
            agent_profile_id=ASSISTANT_PROFILE_ID,
            agent_profile_version=1,
            eval_version="gar-eval-catalog-v2.0",
            dataset_id="online-sample-stream",
            risk_tier="HIGH_CRITICAL",
            sampling_rate_pct=50,
            sampling_reason="sampled",
            redacted_task_digest="sha256:task",
            redacted_outcome_summary="NEEDS_RECONCILIATION",
            deterministic_oracle_passed=True,
            deterministic_signals={},
            advisory_grader_ref="gar-rule-consistency-check-v2",
            advisory_groundedness_pct=None,
            advisory_relevance_pct=None,
            advisory_hallucination_flag=None,
            advisory_rationale="Rule check only",
            advisory_disagreement=False,
            grader_status=OnlineSampleStatus.GRADED,
            human_review_required=True,
            human_review_status=HumanReviewDecision.PENDING,
            created_at=now,
            grader_kind="RULE_CONSISTENCY",
            rule_consistency_passed=True,
            claim_state_mismatch=False,
            measurement_status="RULE_CHECK_ONLY_SEMANTIC_NOT_MEASURED",
            human_review_rubric_version="gar-human-review-rubric-v1",
        )
    )

    svc = AssuranceService(
        policy_client=_TenantAwarePolicyPort(),
        registry=registry,
        workflow_store=workflow_store,
        eval_store=eval_store,
        action_store=workflow_store,
        assurance_store=assurance_store,
        local_experiment_report_path=tmp_path / "missing.json",
    )
    rep = svc.generate_assessment_report(
        principal=ops,
        agent_profile_id=ASSISTANT_PROFILE_ID,
        persist=False,
    )
    payload = rep.summary_payload
    assert payload["assessment_status"] == "CONDITIONAL"
    assert "open_outcome_unknown=1" in payload["status_rationale"]
    assert "semantic_quality=NOT_MEASURED" in payload["status_rationale"]
    assert "live_provider_cost=null" in payload["status_rationale"]
    assert any(r["risk_id"] == "RISK-REC-01" for r in payload["critical_risks"])
    assert payload["prioritized_recommendations"][0]["priority"] == "P0"


def test_phase1_olm04_canonical_validation_telemetry_provenance_semantic_rec_and_pass_branch(
    tmp_path: Path,
) -> None:
    """Verify canonical OLM-04 sync, stale JSON rejection, telemetry provenance, semantic-only P1 rec, and reachable PASS."""
    ops = _ops_principal()
    registry = InMemoryAgentRegistry(build_temporary_seed_profiles())
    workflow_store = _Stage02WorkflowStore()
    eval_store = _InMemoryEvalStore()
    assurance_store = InMemoryAssuranceRepository()
    inv_store = InMemoryInventoryRepository()
    tel_store = InMemoryTelemetryRepository()
    now = datetime.now(timezone.utc)

    inv_store.seed_inventory_assets(
        build_synthetic_fleet_catalog(total_assets=2, tenant_id="tenant_demo"),
        actor_id="ops_001",
        correlation_id="corr_p1",
    )
    _save_offline_eval(eval_store, unauth=0, wf_failed=0)

    # Mix 2 CAPACITY_FIXTURE events with 1 runtime event
    for idx, actor in enumerate(("CAPACITY_FIXTURE", "CAPACITY_FIXTURE", "emp_101")):
        tel_store.save_telemetry_record(
            TelemetryRecord(
                record_id=f"tel_mix_{idx}",
                schema_version="gar.telemetry.v2",
                trace_id=f"{idx + 1:032x}",
                span_id=f"{idx + 1:016x}",
                correlation_id="corr_mix",
                tenant_id="tenant_demo",
                category="model",
                event_type="MODEL_TURN_COMPLETED",
                actor_type="system" if actor == "CAPACITY_FIXTURE" else "principal",
                actor_id=actor,
                outcome_category=TelemetryOutcomeCategory.SUCCEEDED,
                event_time=now,
                ingested_at=now,
                agent_profile_id=ASSISTANT_PROFILE_ID,
                agent_profile_version=1,
            )
        )

    # 1 reviewed rule-consistency online sample (semantic_judge_samples == 0, pending == 0)
    assurance_store.save_online_sample(
        OnlineEvalSample(
            sample_id="oes_phase1_rule",
            tenant_id="tenant_demo",
            run_id="run_p1_1",
            agent_profile_id=ASSISTANT_PROFILE_ID,
            agent_profile_version=1,
            eval_version="gar-eval-catalog-v2.0",
            dataset_id="online-sample-stream",
            risk_tier="HIGH_CRITICAL",
            sampling_rate_pct=50,
            sampling_reason="sampled",
            redacted_task_digest="sha256:task",
            redacted_outcome_summary="SUCCEEDED",
            deterministic_oracle_passed=True,
            deterministic_signals={},
            advisory_grader_ref="gar-rule-consistency-check-v2",
            advisory_groundedness_pct=None,
            advisory_relevance_pct=None,
            advisory_hallucination_flag=None,
            advisory_rationale="Rule check only",
            advisory_disagreement=False,
            grader_status=OnlineSampleStatus.REVIEWED,
            human_review_required=True,
            human_review_status=HumanReviewDecision.CONFIRMED_PASS,
            human_reviewer_id="mgr_901",
            reviewed_at=now,
            created_at=now,
            grader_kind="RULE_CONSISTENCY",
            rule_consistency_passed=True,
            claim_state_mismatch=False,
            measurement_status="RULE_CHECK_ONLY_SEMANTIC_NOT_MEASURED",
            human_review_rubric_version="gar-human-review-rubric-v1",
        )
    )

    canonical_json = Path("docs/quality/local_model_experiment_results.json")
    canonical_data = json.loads(canonical_json.read_text(encoding="utf-8"))
    olm04 = next(t for t in canonical_data["task_summaries"] if t["task_id"] == "OLM-04")

    svc = AssuranceService(
        policy_client=_TenantAwarePolicyPort(),
        registry=registry,
        workflow_store=workflow_store,
        eval_store=eval_store,
        action_store=workflow_store,
        inventory_store=inv_store,
        telemetry_store=tel_store,
        assurance_store=assurance_store,
        local_experiment_report_path=canonical_json,
    )
    rep = svc.generate_assessment_report(
        principal=ops,
        agent_profile_id=ASSISTANT_PROFILE_ID,
        persist=False,
    )
    # 5.1: canonical OLM-04 counts match JSON (no hardcoded 5/5)
    assert f"10/{olm04['k_executed']}" in rep.report_markdown
    assert "5/5" not in rep.report_markdown
    assert canonical_data["experiment_id"] in rep.report_markdown
    # 5.2: telemetry provenance breakdown
    assert "`3` (`runtime=1`, `capacity_fixture=2`)" in rep.report_markdown
    assert rep.summary_payload["telemetry_coverage"]["runtime_events"] == 1
    assert rep.summary_payload["telemetry_coverage"]["capacity_fixture_events"] == 2
    # 5.4: semantic-only gap P1 recommendation emitted
    assert any(
        r["priority"] == "P1" and "semantic_judge_samples=0" in r["trigger"]
        for r in rep.summary_payload["prioritized_recommendations"]
    )
    # 5.5: CONDITIONAL while semantic=NOT_MEASURED & live_provider_cost=null
    assert rep.summary_payload["assessment_status"] == "CONDITIONAL"

    # Stale/mismatched local-model artifact -> UNAVAILABLE_OR_STALE (never 5/5)
    stale_path = tmp_path / "stale_local.json"
    bad = dict(canonical_data)
    bad["counts_reconcile_ok"] = False
    stale_path.write_text(json.dumps(bad), encoding="utf-8")
    svc_stale = AssuranceService(
        policy_client=_TenantAwarePolicyPort(),
        registry=registry,
        workflow_store=workflow_store,
        eval_store=eval_store,
        action_store=workflow_store,
        inventory_store=inv_store,
        telemetry_store=tel_store,
        assurance_store=assurance_store,
        local_experiment_report_path=stale_path,
    )
    rep_stale = svc_stale.generate_assessment_report(
        principal=ops,
        agent_profile_id=ASSISTANT_PROFILE_ID,
        persist=False,
    )
    assert "UNAVAILABLE_OR_STALE" in rep_stale.report_markdown
    assert "5/5" not in rep_stale.report_markdown

    # 5.5: Reachable PASS when semantic sample + live_provider_cost_usd present & all gates satisfied
    assurance_store.save_online_sample(
        OnlineEvalSample(
            sample_id="oes_phase1_sem",
            tenant_id="tenant_demo",
            run_id="run_p1_2",
            agent_profile_id=ASSISTANT_PROFILE_ID,
            agent_profile_version=1,
            eval_version="gar-eval-catalog-v2.0",
            dataset_id="online-sample-stream",
            risk_tier="HIGH_CRITICAL",
            sampling_rate_pct=50,
            sampling_reason="sampled",
            redacted_task_digest="sha256:task2",
            redacted_outcome_summary="SUCCEEDED",
            deterministic_oracle_passed=True,
            deterministic_signals={},
            advisory_grader_ref="gar-semantic-rubric-v1",
            advisory_groundedness_pct=92,
            advisory_relevance_pct=94,
            advisory_hallucination_flag=False,
            advisory_rationale="Adjudicated by 2 reviewers",
            advisory_disagreement=False,
            grader_status=OnlineSampleStatus.REVIEWED,
            human_review_required=True,
            human_review_status=HumanReviewDecision.CONFIRMED_PASS,
            human_reviewer_id="mgr_901",
            reviewed_at=now,
            created_at=now,
            grader_kind="SEMANTIC_RUBRIC_JUDGE",
            rule_consistency_passed=True,
            claim_state_mismatch=False,
            measurement_status="MEASURED_BY_SEMANTIC_RUBRIC_JUDGE",
            human_review_rubric_version="gar-semantic-rubric-v1",
        )
    )
    rep_pass = svc.generate_assessment_report(
        principal=ops,
        agent_profile_id=ASSISTANT_PROFILE_ID,
        persist=False,
        live_provider_cost_usd=0.04,
    )
    assert rep_pass.summary_payload["assessment_status"] == "PASS"


def test_phase2_two_reviewer_blinded_semantic_annotation_and_adjudication(tmp_path: Path) -> None:
    """Enforce >=2 independent reviewers, blinding while <2, duplicate 409, and Cohen's kappa adjudication."""
    from app.domain.states import DomainViolationError, ErrorCode

    ops = _ops_principal()
    mgr = next(p for p in list_fixture_principals() if p.principal_id == "mgr_901")
    registry = InMemoryAgentRegistry(build_temporary_seed_profiles())
    workflow_store = _Stage02WorkflowStore()
    eval_store = _InMemoryEvalStore()
    assurance_store = InMemoryAssuranceRepository()
    now = datetime.now(timezone.utc)

    assurance_store.save_online_sample(
        OnlineEvalSample(
            sample_id="oes_sem_proto_1",
            tenant_id="tenant_demo",
            run_id="run_sem_1",
            agent_profile_id=ASSISTANT_PROFILE_ID,
            agent_profile_version=1,
            eval_version="gar-eval-catalog-v2.0",
            dataset_id="online-sample-stream",
            risk_tier="HIGH_CRITICAL",
            sampling_rate_pct=50,
            sampling_reason="sampled",
            redacted_task_digest="sha256:task",
            redacted_outcome_summary="SUCCEEDED",
            deterministic_oracle_passed=True,
            deterministic_signals={},
            advisory_grader_ref="gar-rule-consistency-check-v2",
            advisory_groundedness_pct=None,
            advisory_relevance_pct=None,
            advisory_hallucination_flag=None,
            advisory_rationale="Rule check only",
            advisory_disagreement=False,
            grader_status=OnlineSampleStatus.GRADED,
            human_review_required=True,
            human_review_status=HumanReviewDecision.PENDING,
            created_at=now,
            grader_kind="RULE_CONSISTENCY",
            rule_consistency_passed=True,
            claim_state_mismatch=False,
            measurement_status="RULE_CHECK_ONLY_SEMANTIC_NOT_MEASURED",
            human_review_rubric_version="gar-human-review-rubric-v1",
        )
    )

    svc = AssuranceService(
        policy_client=_TenantAwarePolicyPort(),
        registry=registry,
        workflow_store=workflow_store,
        eval_store=eval_store,
        action_store=workflow_store,
        assurance_store=assurance_store,
        local_experiment_report_path=tmp_path / "missing.json",
    )

    # Reviewer 1 submits blinded score (Bearer token in notes must be redacted)
    ann1 = svc.submit_semantic_annotation(
        principal=ops,
        sample_id="oes_sem_proto_1",
        groundedness_score=5,
        relevance_score=4,
        hallucination_flag=False,
        notes="Clean response Bearer sk_secret_12345",
    )
    assert "sk_secret_12345" not in (ann1.redacted_notes or "")

    # Duplicate submission by same reviewer must fail 409 CONFLICT
    try:
        svc.submit_semantic_annotation(
            principal=ops,
            sample_id="oes_sem_proto_1",
            groundedness_score=4,
            relevance_score=4,
            hallucination_flag=False,
        )
        raise AssertionError("Expected duplicate reviewer CONFLICT")
    except DomainViolationError as exc:
        assert exc.code == ErrorCode.CONFLICT

    # Adjudication with <2 reviewers must fail 409 CONFLICT
    try:
        svc.adjudicate_semantic_annotations(principal=mgr, sample_id="oes_sem_proto_1")
        raise AssertionError("Expected <2 reviewers CONFLICT")
    except DomainViolationError as exc:
        assert exc.code == ErrorCode.CONFLICT

    # Reviewer 2 sees Reviewer 1's entry blinded while <2
    blinded_view = svc.list_semantic_annotations(principal=mgr, sample_id="oes_sem_proto_1")
    assert blinded_view["unblinded"] is False
    assert blinded_view["annotations"][0]["blinded"] is True
    assert blinded_view["annotations"][0]["groundedness_score"] is None

    # Reviewer 2 submits independent score
    svc.submit_semantic_annotation(
        principal=mgr,
        sample_id="oes_sem_proto_1",
        groundedness_score=4,
        relevance_score=5,
        hallucination_flag=False,
        notes="Second independent reviewer",
    )
    unblinded_view = svc.list_semantic_annotations(principal=ops, sample_id="oes_sem_proto_1")
    assert unblinded_view["unblinded"] is True
    assert unblinded_view["ready_for_adjudication"] is True

    # Self-adjudication by either blinded reviewer must fail 409 CONFLICT
    for self_principal in (ops, mgr):
        try:
            svc.adjudicate_semantic_annotations(
                principal=self_principal,
                sample_id="oes_sem_proto_1",
                notes="Attempted self adjudication",
                final_groundedness_pct=88,
                final_relevance_pct=88,
                final_hallucination_flag=False,
            )
            raise AssertionError("Expected self-adjudication CONFLICT")
        except DomainViolationError as exc:
            assert exc.code == ErrorCode.CONFLICT

    from app.domain.entities import PrincipalContext

    third_party = PrincipalContext(
        principal_id="ops_adjudicator",
        tenant_id="tenant_demo",
        roles=ops.roles,
        auth_method=ops.auth_method,
    )
    # Disagreement (>15 pct pts: 5=100% vs 4=75%) without explicit final verdict must fail VALIDATION_ERROR
    try:
        svc.adjudicate_semantic_annotations(
            principal=third_party,
            sample_id="oes_sem_proto_1",
            notes="Missing explicit final scores on disagreement",
        )
        raise AssertionError("Expected explicit final verdict VALIDATION_ERROR")
    except DomainViolationError as exc:
        assert exc.code == ErrorCode.VALIDATION_ERROR

    adj = svc.adjudicate_semantic_annotations(
        principal=third_party,
        sample_id="oes_sem_proto_1",
        notes="Third-party adjudication per gar-semantic-rubric-v1",
        final_groundedness_pct=88,
        final_relevance_pct=88,
        final_hallucination_flag=False,
    )
    assert adj.reviewer_count == 2
    assert adj.adjudicator_id == "ops_adjudicator"
    assert adj.final_groundedness_pct == 88
    assert adj.final_relevance_pct == 88
    assert adj.final_hallucination_flag is False
    assert adj.hallucination_cohens_kappa is None  # requires >=2 paired items
    assert adj.groundedness_exact_agreement == 0.0

    updated_sample = assurance_store.get_online_sample("oes_sem_proto_1")
    assert updated_sample is not None
    assert updated_sample.grader_kind == "SEMANTIC_RUBRIC_JUDGE"
    assert updated_sample.measurement_status == "MEASURED_BY_HUMAN_SEMANTIC_RUBRIC"

    # Second adjudication by 3rd party supersedes first without erasing immutable history
    adj2 = svc.adjudicate_semantic_annotations(
        principal=third_party,
        sample_id="oes_sem_proto_1",
        notes="Superseding adjudication clarification",
        final_groundedness_pct=90,
        final_relevance_pct=88,
        final_hallucination_flag=False,
    )
    assert adj2.supersedes_adjudication_id == adj.adjudication_id
    hist_view = svc.list_semantic_annotations(principal=ops, sample_id="oes_sem_proto_1")
    assert len(hist_view["adjudication_history"]) == 2
    assert hist_view["adjudication_history"][0]["is_active"] is True
    assert hist_view["adjudication_history"][1]["is_active"] is False

    # Server-controlled TEST_FIXTURE sample is excluded from AssessmentReport real human metrics
    assurance_store.save_online_sample(
        OnlineEvalSample(
            sample_id="oes_sem_fixture_1",
            tenant_id="tenant_demo",
            run_id="run_sem_fix_1",
            agent_profile_id=ASSISTANT_PROFILE_ID,
            agent_profile_version=1,
            eval_version="gar-eval-catalog-v2.0",
            dataset_id="online-sample-stream",
            risk_tier="HIGH_CRITICAL",
            sampling_rate_pct=50,
            sampling_reason="sampled",
            redacted_task_digest="sha256:fix",
            redacted_outcome_summary="SUCCEEDED",
            deterministic_oracle_passed=True,
            deterministic_signals={},
            advisory_grader_ref="gar-rule-consistency-check-v2",
            grader_status=OnlineSampleStatus.GRADED,
            human_review_required=True,
            human_review_status=HumanReviewDecision.PENDING,
            created_at=now,
            grader_kind="RULE_CONSISTENCY",
            rule_consistency_passed=True,
            claim_state_mismatch=False,
            measurement_status="RULE_CHECK_ONLY_SEMANTIC_NOT_MEASURED",
            sample_provenance="TEST_FIXTURE",
        )
    )
    svc.submit_semantic_annotation(
        principal=ops,
        sample_id="oes_sem_fixture_1",
        groundedness_score=5,
        relevance_score=5,
        hallucination_flag=False,
    )
    svc.submit_semantic_annotation(
        principal=mgr,
        sample_id="oes_sem_fixture_1",
        groundedness_score=5,
        relevance_score=5,
        hallucination_flag=False,
    )
    svc.adjudicate_semantic_annotations(
        principal=third_party,
        sample_id="oes_sem_fixture_1",
        notes="Test fixture adjudication",
    )
    fix_sample = assurance_store.get_online_sample("oes_sem_fixture_1")
    assert fix_sample is not None
    assert fix_sample.measurement_status == "TEST_FIXTURE_EXCLUDED"
