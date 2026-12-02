"""Phase 03 dual-lane evaluation, sampled online assurance, and Assessment Report endpoints."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from app.api.dependencies import CurrentPrincipal, CurrentRuntime
from app.api.errors import resolve_correlation_id
from app.api.schemas import (
    AssessmentReportResponse,
    GenerateAssessmentReportRequest,
    OfflineEvaluationRunItem,
    OfflineEvaluationRunsResponse,
    OnlineEvalSampleItem,
    OnlineEvalSampleListResponse,
    OnlineSamplingTriggerResponse,
    ReviewOnlineSampleRequest,
    RunOfflineEvaluationRequest,
    SampleOnlineEvalRequest,
)
from app.domain.entities import AgentAssessmentReportRecord, OnlineEvalSample
from app.domain.states import DomainViolationError, ErrorCode

router = APIRouter(prefix="/v1", tags=["evaluation"])


def _unfreeze(value: Any) -> Any:
    if isinstance(value, dict) or hasattr(value, "items"):
        return {str(k): _unfreeze(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_unfreeze(v) for v in value]
    return value


def _to_sample_item(sample: OnlineEvalSample) -> OnlineEvalSampleItem:
    return OnlineEvalSampleItem(
        sample_id=sample.sample_id,
        eval_version=sample.eval_version,
        dataset_id=sample.dataset_id,
        tenant_id=sample.tenant_id,
        run_id=sample.run_id,
        agent_profile_id=sample.agent_profile_id,
        agent_profile_version=sample.agent_profile_version,
        risk_tier=sample.risk_tier,
        sampling_rate_pct=sample.sampling_rate_pct,
        sampling_reason=sample.sampling_reason,
        redacted_task_digest=sample.redacted_task_digest,
        redacted_outcome_summary=sample.redacted_outcome_summary,
        deterministic_oracle_passed=sample.deterministic_oracle_passed,
        deterministic_signals=_unfreeze(sample.deterministic_signals),
        advisory_grader_ref=sample.advisory_grader_ref,
        advisory_groundedness_pct=sample.advisory_groundedness_pct,
        advisory_relevance_pct=sample.advisory_relevance_pct,
        advisory_hallucination_flag=sample.advisory_hallucination_flag,
        advisory_rationale=sample.advisory_rationale,
        advisory_disagreement=sample.advisory_disagreement,
        grader_kind=sample.grader_kind,
        rule_consistency_passed=sample.rule_consistency_passed,
        claim_state_mismatch=sample.claim_state_mismatch,
        measurement_status=sample.measurement_status,
        human_review_rubric_version=sample.human_review_rubric_version,
        grader_status=sample.grader_status.value,
        human_review_required=sample.human_review_required,
        human_review_status=sample.human_review_status.value,
        human_reviewer_id=sample.human_reviewer_id,
        human_review_notes=sample.human_review_notes,
        reviewed_at=sample.reviewed_at,
        retention_expires_at=sample.retention_expires_at,
        created_at=sample.created_at,
    )


def _to_report_response(record: AgentAssessmentReportRecord) -> AssessmentReportResponse:
    return AssessmentReportResponse(
        report_id=record.report_id,
        tenant_id=record.tenant_id,
        agent_profile_id=record.agent_profile_id,
        agent_profile_version=record.agent_profile_version,
        asset_id=record.asset_id,
        risk_tier=record.risk_tier,
        risk_rule_version=record.risk_rule_version,
        eval_run_id=record.eval_run_id,
        dataset_catalog_version=record.dataset_catalog_version,
        generator_version=record.generator_version,
        source_git_sha=record.source_git_sha,
        source_git_dirty=record.source_git_dirty,
        summary_payload=_unfreeze(record.summary_payload),
        report_markdown=record.report_markdown,
        created_by=record.created_by,
        created_at=record.created_at,
    )


@router.get("/evaluation/catalog")
def get_evaluation_catalog(
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> dict[str, Any]:
    """Return versioned evaluation datasets, metric contracts, calibration rules, and tier schedules."""
    if runtime.assurance_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Evaluation assurance service is not configured.",
        )
    return runtime.assurance_service.get_catalog(principal=principal)


@router.get("/evaluation/runs", response_model=OfflineEvaluationRunsResponse)
def list_offline_evaluation_runs(
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    agent_profile_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> OfflineEvaluationRunsResponse:
    """List persisted offline evaluation runs separated cleanly from online samples."""
    if runtime.assurance_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Evaluation assurance service is not configured.",
        )
    rows = runtime.assurance_service.list_offline_runs(
        principal=principal,
        agent_profile_id=agent_profile_id,
        limit=limit,
    )
    items = [OfflineEvaluationRunItem.model_validate(r) for r in rows]
    return OfflineEvaluationRunsResponse(total=len(items), runs=items)


@router.post(
    "/evaluation/runs",
    response_model=OfflineEvaluationRunItem,
    status_code=status.HTTP_201_CREATED,
)
def run_offline_evaluation(
    payload: RunOfflineEvaluationRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> OfflineEvaluationRunItem:
    """Execute reproducible offline deterministic S01-S25 + red-team RT01-RT06 checks."""
    if runtime.assurance_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Evaluation assurance service is not configured.",
        )
    correlation_id = resolve_correlation_id(getattr(request.state, "correlation_id", None))
    created = runtime.assurance_service.run_offline_assurance(
        principal=principal,
        include_red_team=payload.include_red_team,
        include_s25=payload.include_s25,
        stochastic_k=payload.stochastic_k,
        stochastic_samples=payload.stochastic_samples,
        include_baseline_comparison=payload.include_baseline_comparison,
        agent_profile_id=payload.agent_profile_id,
        explicit_risk_tier=payload.risk_tier,
        correlation_id=correlation_id,
    )
    return OfflineEvaluationRunItem.model_validate(created)


@router.get("/evaluation/online-samples", response_model=OnlineEvalSampleListResponse)
def list_online_evaluation_samples(
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    agent_profile_id: str | None = None,
    risk_tier: str | None = None,
    human_review_status: str | None = None,
    human_review_required: bool | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> OnlineEvalSampleListResponse:
    """List paginated redacted sampled online evaluation records and review queue entries."""
    if runtime.assurance_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Evaluation assurance service is not configured.",
        )
    samples, total = runtime.assurance_service.list_online_samples(
        principal=principal,
        agent_profile_id=agent_profile_id,
        risk_tier=risk_tier,
        human_review_status=human_review_status,
        human_review_required=human_review_required,
        limit=limit,
        offset=offset,
    )
    return OnlineEvalSampleListResponse(
        total=total,
        limit=limit,
        offset=offset,
        samples=[_to_sample_item(s) for s in samples],
    )


@router.post(
    "/evaluation/online-samples",
    response_model=OnlineSamplingTriggerResponse,
    status_code=status.HTTP_201_CREATED,
)
def trigger_online_sampling(
    payload: SampleOnlineEvalRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> OnlineSamplingTriggerResponse:
    """Run risk-tier deterministic sampling + bounded advisory grading for an opted-in run."""
    if runtime.assurance_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Evaluation assurance service is not configured.",
        )
    correlation_id = resolve_correlation_id(getattr(request.state, "correlation_id", None))
    result = runtime.assurance_service.sample_run_for_online_eval(
        principal=principal,
        run_id=payload.run_id,
        opt_in_eligible=payload.opt_in_eligible,
        force_sample=payload.force_sample,
        correlation_id=correlation_id,
    )
    sample_obj = result["sample"]
    return OnlineSamplingTriggerResponse(
        sampled=bool(result["sampled"]),
        run_id=str(result["run_id"]),
        risk_tier=str(result["risk_tier"]),
        sampling_rate_pct=int(result["sampling_rate_pct"]),
        deterministic_bucket=int(result["deterministic_bucket"]),
        reason=str(result["reason"]),
        sample=_to_sample_item(sample_obj) if isinstance(sample_obj, OnlineEvalSample) else None,
    )


@router.post(
    "/evaluation/samples/{sample_id}/review",
    response_model=OnlineEvalSampleItem,
)
def review_online_sample(
    sample_id: str,
    payload: ReviewOnlineSampleRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> OnlineEvalSampleItem:
    """Record operator/approver human review resolution for an escalated or flagged sample."""
    if runtime.assurance_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Evaluation assurance service is not configured.",
        )
    correlation_id = resolve_correlation_id(getattr(request.state, "correlation_id", None))
    updated = runtime.assurance_service.review_online_sample(
        principal=principal,
        sample_id=sample_id,
        decision=payload.decision,
        notes=payload.notes,
        correlation_id=correlation_id,
    )
    return _to_sample_item(updated)


class SubmitSemanticAnnotationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    groundedness_score: int = Field(ge=1, le=5)
    relevance_score: int = Field(ge=1, le=5)
    hallucination_flag: bool
    notes: str | None = Field(default=None, max_length=1000)
    rubric_version: str = Field(default="gar-semantic-rubric-v1", min_length=3, max_length=64)


class SemanticAnnotationItem(BaseModel):
    annotation_id: str
    sample_id: str
    rubric_version: str
    reviewer_id: str
    groundedness_score: int | None = None
    relevance_score: int | None = None
    hallucination_flag: bool | None = None
    redacted_notes: str | None = None
    blinded: bool = False
    created_at: str


class SemanticAdjudicationItem(BaseModel):
    adjudication_id: str
    sample_id: str | None = None
    adjudicator_id: str
    reviewer_count: int
    final_groundedness_pct: int
    final_relevance_pct: int
    final_hallucination_flag: bool
    hallucination_cohens_kappa: float | None = None
    groundedness_exact_agreement: float | None = None
    redacted_notes: str | None = None
    adjudicated_at: str
    is_active: bool = True
    supersedes_adjudication_id: str | None = None


class SemanticAnnotationListResponse(BaseModel):
    sample_id: str
    sample_provenance: str = "RUNTIME"
    rubric_version: str
    reviewer_count: int
    ready_for_adjudication: bool
    unblinded: bool
    annotations: list[SemanticAnnotationItem]
    adjudication: SemanticAdjudicationItem | None = None
    adjudication_history: list[SemanticAdjudicationItem] = Field(default_factory=list)


class AdjudicateSemanticSampleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notes: str | None = Field(default=None, max_length=1000)
    final_groundedness_pct: int | None = Field(default=None, ge=0, le=100)
    final_relevance_pct: int | None = Field(default=None, ge=0, le=100)
    final_hallucination_flag: bool | None = None
    rubric_version: str = Field(default="gar-semantic-rubric-v1", min_length=3, max_length=64)


@router.post(
    "/evaluation/samples/{sample_id}/semantic-annotations",
    response_model=SemanticAnnotationItem,
    status_code=status.HTTP_201_CREATED,
)
def submit_semantic_annotation(
    sample_id: str,
    payload: SubmitSemanticAnnotationRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> SemanticAnnotationItem:
    """Record a blinded independent human semantic rubric annotation for an online sample."""
    if runtime.assurance_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Evaluation assurance service is not configured.",
        )
    correlation_id = resolve_correlation_id(getattr(request.state, "correlation_id", None))
    ann = runtime.assurance_service.submit_semantic_annotation(
        principal=principal,
        sample_id=sample_id,
        groundedness_score=payload.groundedness_score,
        relevance_score=payload.relevance_score,
        hallucination_flag=payload.hallucination_flag,
        notes=payload.notes,
        rubric_version=payload.rubric_version,
        correlation_id=correlation_id,
    )
    return SemanticAnnotationItem(
        annotation_id=ann.annotation_id,
        sample_id=ann.sample_id,
        rubric_version=ann.rubric_version,
        reviewer_id=ann.reviewer_id,
        groundedness_score=ann.groundedness_score,
        relevance_score=ann.relevance_score,
        hallucination_flag=ann.hallucination_flag,
        redacted_notes=ann.redacted_notes,
        blinded=False,
        created_at=ann.created_at.isoformat(),
    )


@router.get(
    "/evaluation/samples/{sample_id}/semantic-annotations",
    response_model=SemanticAnnotationListResponse,
)
def list_semantic_annotations(
    sample_id: str,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> SemanticAnnotationListResponse:
    """List semantic annotations for an online sample (blinded while <2 reviewers exist)."""
    if runtime.assurance_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Evaluation assurance service is not configured.",
        )
    data = runtime.assurance_service.list_semantic_annotations(
        principal=principal,
        sample_id=sample_id,
    )
    return SemanticAnnotationListResponse.model_validate(data)


@router.post(
    "/evaluation/samples/{sample_id}/semantic-adjudicate",
    response_model=SemanticAdjudicationItem,
)
def adjudicate_semantic_annotations(
    sample_id: str,
    payload: AdjudicateSemanticSampleRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> SemanticAdjudicationItem:
    """Adjudicate >=2 independent semantic annotations and compute inter-rater agreement."""
    if runtime.assurance_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Evaluation assurance service is not configured.",
        )
    correlation_id = resolve_correlation_id(getattr(request.state, "correlation_id", None))
    adj = runtime.assurance_service.adjudicate_semantic_annotations(
        principal=principal,
        sample_id=sample_id,
        notes=payload.notes,
        final_groundedness_pct=payload.final_groundedness_pct,
        final_relevance_pct=payload.final_relevance_pct,
        final_hallucination_flag=payload.final_hallucination_flag,
        rubric_version=payload.rubric_version,
        correlation_id=correlation_id,
    )
    return SemanticAdjudicationItem(
        adjudication_id=adj.adjudication_id,
        sample_id=adj.sample_id,
        adjudicator_id=adj.adjudicator_id,
        reviewer_count=adj.reviewer_count,
        final_groundedness_pct=adj.final_groundedness_pct,
        final_relevance_pct=adj.final_relevance_pct,
        final_hallucination_flag=adj.final_hallucination_flag,
        hallucination_cohens_kappa=adj.hallucination_cohens_kappa,
        groundedness_exact_agreement=adj.groundedness_exact_agreement,
        redacted_notes=adj.redacted_notes,
        adjudicated_at=adj.adjudicated_at.isoformat(),
        is_active=adj.is_active,
        supersedes_adjudication_id=adj.supersedes_adjudication_id,
    )


@router.get("/reports/agents/{profile_id}/assessment", response_model=AssessmentReportResponse)
def get_agent_assessment_report(
    profile_id: str,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    report_id: str | None = None,
) -> AssessmentReportResponse:
    """Fetch the latest persisted Sample Agent Assessment Report (or generate one if absent)."""
    if runtime.assurance_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Evaluation assurance service is not configured.",
        )
    record = runtime.assurance_service.get_latest_or_generate_report(
        principal=principal,
        agent_profile_id=profile_id,
        report_id=report_id,
    )
    return _to_report_response(record)


@router.post(
    "/reports/agents/{profile_id}/assessment",
    response_model=AssessmentReportResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_agent_assessment_report(
    profile_id: str,
    payload: GenerateAssessmentReportRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> AssessmentReportResponse:
    """Generate and persist a fresh point-in-time Sample Agent Assessment Report."""
    if runtime.assurance_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Evaluation assurance service is not configured.",
        )
    correlation_id = resolve_correlation_id(getattr(request.state, "correlation_id", None))
    record = runtime.assurance_service.generate_assessment_report(
        principal=principal,
        agent_profile_id=profile_id,
        version=payload.version,
        telemetry_window_hours=payload.telemetry_window_hours,
        persist=True,
        correlation_id=correlation_id,
    )
    return _to_report_response(record)
