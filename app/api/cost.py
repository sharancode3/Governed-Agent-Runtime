"""Phase 05 Cost, Pricing Catalog, Budgets, Anomalies, Recommendations, and Capacity API routes."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Request, status

from app.api.dependencies import CurrentPrincipal, CurrentRuntime
from app.api.errors import resolve_correlation_id
from app.api.schemas import (
    BudgetPoolResponse,
    CapacityBenchmarkRequest,
    CapacityBenchmarkResponse,
    ConfigureBudgetPoolRequest,
    CostAnomalyItem,
    CostAnomalyListResponse,
    CostProfileSummaryItem,
    CostSummaryResponse,
    CreatePricingCatalogRequest,
    DecideRecommendationRequest,
    DetectCostAnomaliesRequest,
    GenerateRecommendationsRequest,
    OptimizationRecommendationItem,
    PricingCatalogItem,
    PricingCatalogResponse,
    RecommendationListResponse,
    UsageListResponse,
    UsageRecordItem,
)
from app.domain.entities import (
    BudgetPool,
    CostAnomaly,
    OptimizationRecommendation,
    PricingCatalogEntry,
    UsageRecord,
)
from app.domain.states import DomainViolationError, ErrorCode

router = APIRouter(prefix="/v1", tags=["cost-and-capacity"])


def _to_pricing_item(entry: PricingCatalogEntry) -> PricingCatalogItem:
    return PricingCatalogItem(
        price_id=entry.price_id,
        price_version=entry.price_version,
        provider=entry.provider,
        model_ref=entry.model_ref,
        currency=entry.currency,
        unit=entry.unit,
        input_rate_per_1m_usd=entry.input_rate_per_1m_usd,
        output_rate_per_1m_usd=entry.output_rate_per_1m_usd,
        effective_from=entry.effective_from,
        effective_to=entry.effective_to,
        source=entry.source,
        provenance=entry.provenance,
        is_active=entry.is_active,
        created_by=entry.created_by,
        created_at=entry.created_at,
    )


def _to_usage_item(rec: UsageRecord) -> UsageRecordItem:
    return UsageRecordItem(
        usage_id=rec.usage_id,
        tenant_id=rec.tenant_id,
        run_id=rec.run_id,
        agent_profile_id=rec.agent_profile_id,
        agent_profile_version=rec.agent_profile_version,
        turn_number=rec.turn_number,
        provider=rec.provider,
        model_ref=rec.model_ref,
        measurement_source=rec.measurement_source,
        input_tokens=rec.input_tokens,
        output_tokens=rec.output_tokens,
        total_tokens=rec.total_tokens,
        request_count=rec.request_count,
        latency_ms=rec.latency_ms,
        price_version=rec.price_version,
        currency=rec.currency,
        provider_reported_cost_usd=rec.provider_reported_cost_usd,
        estimated_cost_usd=rec.estimated_cost_usd,
        cost_status=rec.cost_status,
        cost_reason=rec.cost_reason,
        outcome_category=rec.outcome_category,
        event_time=rec.event_time,
        created_at=rec.created_at,
    )


def _to_pool_response(pool: BudgetPool) -> BudgetPoolResponse:
    return BudgetPoolResponse(
        pool_id=pool.pool_id,
        tenant_id=pool.tenant_id,
        scope_type=pool.scope_type,
        scope_id=pool.scope_id,
        max_tokens=pool.max_tokens,
        max_estimated_cost_usd=pool.max_estimated_cost_usd,
        reserved_tokens=pool.reserved_tokens,
        consumed_tokens=pool.consumed_tokens,
        reserved_cost_usd=pool.reserved_cost_usd,
        consumed_cost_usd=pool.consumed_cost_usd,
        updated_at=pool.updated_at,
    )


def _to_anomaly_item(anm: CostAnomaly) -> CostAnomalyItem:
    return CostAnomalyItem(
        anomaly_id=anm.anomaly_id,
        tenant_id=anm.tenant_id,
        agent_profile_id=anm.agent_profile_id,
        agent_profile_version=anm.agent_profile_version,
        anomaly_type=anm.anomaly_type,
        rule_version=anm.rule_version,
        severity=anm.severity,
        observed_value=anm.observed_value,
        baseline_value=anm.baseline_value,
        sample_count=anm.sample_count,
        reason=anm.reason,
        evidence_refs=list(anm.evidence_refs),
        detected_at=anm.detected_at,
    )


def _to_rec_item(rec: OptimizationRecommendation) -> OptimizationRecommendationItem:
    return OptimizationRecommendationItem(
        rec_id=rec.rec_id,
        tenant_id=rec.tenant_id,
        agent_profile_id=rec.agent_profile_id,
        category=rec.category,
        title=rec.title,
        evidence_refs=list(rec.evidence_refs),
        sample_count=rec.sample_count,
        observed_metrics=dict(rec.observed_metrics),
        expected_effect=rec.expected_effect,
        confidence_note=rec.confidence_note,
        uncertainty_note=rec.uncertainty_note,
        requires_human_approval=rec.requires_human_approval,
        auto_applied=rec.auto_applied,
        status=rec.status,
        reviewed_by=rec.reviewed_by,
        review_reason=rec.review_reason,
        created_at=rec.created_at,
        reviewed_at=rec.reviewed_at,
    )


@router.get("/cost/pricing", response_model=PricingCatalogResponse)
def list_pricing_catalog(
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    provider: Annotated[str | None, Query()] = None,
    model_ref: Annotated[str | None, Query()] = None,
    active_only: Annotated[bool, Query()] = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PricingCatalogResponse:
    """List versioned pricing catalog entries (unknown/unlisted models remain null)."""
    if runtime.cost_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Cost and capacity service is not configured.",
        )
    items, total = runtime.cost_service.list_pricing_entries(
        principal=principal,
        provider=provider,
        model_ref=model_ref,
        active_only=active_only,
        limit=limit,
        offset=offset,
    )
    return PricingCatalogResponse(
        items=[_to_pricing_item(i) for i in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/cost/pricing", response_model=PricingCatalogItem, status_code=status.HTTP_201_CREATED)
def create_pricing_catalog_entry(
    payload: CreatePricingCatalogRequest,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> PricingCatalogItem:
    """Create or update an explicitly sourced pinned pricing rule (operator only)."""
    if runtime.cost_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Cost and capacity service is not configured.",
        )
    created = runtime.cost_service.create_pricing_entry(
        principal=principal,
        price_version=payload.price_version,
        provider=payload.provider,
        model_ref=payload.model_ref,
        currency=payload.currency,
        unit=payload.unit,
        input_rate_per_1m_usd=payload.input_rate_per_1m_usd,
        output_rate_per_1m_usd=payload.output_rate_per_1m_usd,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        source=payload.source,
        provenance=payload.provenance,
    )
    return _to_pricing_item(created)


@router.get("/cost/usage", response_model=UsageListResponse)
def list_usage_records(
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    agent_profile_id: Annotated[str | None, Query()] = None,
    run_id: Annotated[str | None, Query()] = None,
    measurement_source: Annotated[str | None, Query()] = None,
    cost_status: Annotated[str | None, Query()] = None,
    created_after: Annotated[datetime | None, Query()] = None,
    created_before: Annotated[datetime | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> UsageListResponse:
    """List normalized usage and cost attribution rows with filtering & pagination."""
    if runtime.cost_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Cost and capacity service is not configured.",
        )
    items, total = runtime.cost_service.list_usage(
        principal=principal,
        agent_profile_id=agent_profile_id,
        run_id=run_id,
        measurement_source=measurement_source,
        cost_status=cost_status,
        created_after=created_after,
        created_before=created_before,
        limit=limit,
        offset=offset,
    )
    return UsageListResponse(
        items=[_to_usage_item(i) for i in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/cost/summary", response_model=CostSummaryResponse)
def get_cost_summary(
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    agent_profile_id: Annotated[str | None, Query()] = None,
    created_after: Annotated[datetime | None, Query()] = None,
    created_before: Annotated[datetime | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CostSummaryResponse:
    """Return per-profile/version time-windowed aggregates with missing-data coverage."""
    if runtime.cost_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Cost and capacity service is not configured.",
        )
    summary = runtime.cost_service.get_cost_summary(
        principal=principal,
        agent_profile_id=agent_profile_id,
        created_after=created_after,
        created_before=created_before,
        limit=limit,
        offset=offset,
    )
    return CostSummaryResponse(
        tenant_id=str(summary["tenant_id"]),
        window_start=summary.get("window_start"),
        window_end=summary.get("window_end"),
        items=[CostProfileSummaryItem(**item) for item in summary["items"]],
        total=int(summary["total"]),
        limit=int(summary["limit"]),
        offset=int(summary["offset"]),
        total_runs=int(summary["total_runs"]),
        total_calls=int(summary["total_calls"]),
        provider_reported_cost_usd=summary.get("provider_reported_cost_usd"),
        estimated_cost_usd=summary.get("estimated_cost_usd"),
        unknown_cost_calls=int(summary["unknown_cost_calls"]),
        unmeasured_token_calls=int(summary["unmeasured_token_calls"]),
        disclosures=[str(d) for d in summary["disclosures"]],
    )


@router.post("/cost/budgets", response_model=BudgetPoolResponse)
def configure_budget_pool(
    payload: ConfigureBudgetPoolRequest,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> BudgetPoolResponse:
    """Create or update a concurrency-safe hard budget pool."""
    if runtime.cost_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Cost and capacity service is not configured.",
        )
    pool = runtime.cost_service.configure_budget_pool(
        principal=principal,
        pool_id=payload.pool_id,
        scope_type=payload.scope_type,
        scope_id=payload.scope_id,
        max_tokens=payload.max_tokens,
        max_estimated_cost_usd=payload.max_estimated_cost_usd,
    )
    return _to_pool_response(pool)


@router.get("/cost/budgets/{pool_id}", response_model=BudgetPoolResponse)
def get_budget_pool(
    pool_id: str,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> BudgetPoolResponse:
    """Read reservation and consumption counters for one hard budget pool."""
    if runtime.cost_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Cost and capacity service is not configured.",
        )
    pool = runtime.cost_service.get_budget_pool(principal=principal, pool_id=pool_id)
    return _to_pool_response(pool)


@router.get("/cost/anomalies", response_model=CostAnomalyListResponse)
def list_cost_anomalies(
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    agent_profile_id: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CostAnomalyListResponse:
    """List persisted abnormal token, cost, or failed-call anomalies."""
    if runtime.cost_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Cost and capacity service is not configured.",
        )
    items, total = runtime.cost_service.list_anomalies(
        principal=principal,
        agent_profile_id=agent_profile_id,
        limit=limit,
        offset=offset,
    )
    return CostAnomalyListResponse(
        items=[_to_anomaly_item(a) for a in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/cost/anomalies/detect", response_model=CostAnomalyListResponse)
def detect_cost_anomalies(
    payload: DetectCostAnomaliesRequest,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> CostAnomalyListResponse:
    """Execute deterministic consumption anomaly detection against measured ledger history."""
    if runtime.cost_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Cost and capacity service is not configured.",
        )
    detected = runtime.cost_service.detect_anomalies(
        principal=principal,
        window_minutes=payload.window_minutes,
        token_spike_threshold=payload.token_spike_threshold,
        cost_spike_threshold_usd=payload.cost_spike_threshold_usd,
        failed_call_threshold=payload.failed_call_threshold,
    )
    return CostAnomalyListResponse(
        items=[_to_anomaly_item(a) for a in detected],
        total=len(detected),
        limit=len(detected) or 50,
        offset=0,
    )


@router.get("/cost/recommendations", response_model=RecommendationListResponse)
def list_recommendations(
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    agent_profile_id: Annotated[str | None, Query()] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RecommendationListResponse:
    """List evidence-linked cost optimization recommendations requiring human review."""
    if runtime.cost_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Cost and capacity service is not configured.",
        )
    items, total = runtime.cost_service.list_recommendations(
        principal=principal,
        agent_profile_id=agent_profile_id,
        status=status_filter,
        limit=limit,
        offset=offset,
    )
    return RecommendationListResponse(
        items=[_to_rec_item(r) for r in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/cost/recommendations/generate", response_model=RecommendationListResponse)
def generate_recommendations(
    payload: GenerateRecommendationsRequest,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> RecommendationListResponse:
    """Generate human-reviewed recommendations strictly from observed usage evidence."""
    if runtime.cost_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Cost and capacity service is not configured.",
        )
    items = runtime.cost_service.generate_recommendations(
        principal=principal,
        agent_profile_id=payload.agent_profile_id,
    )
    return RecommendationListResponse(
        items=[_to_rec_item(r) for r in items],
        total=len(items),
        limit=len(items) or 50,
        offset=0,
    )


@router.post("/cost/recommendations/{rec_id}/decision", response_model=OptimizationRecommendationItem)
def decide_recommendation(
    rec_id: str,
    payload: DecideRecommendationRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> OptimizationRecommendationItem:
    """Approve or reject a recommendation (audit only; never auto-changes model or policy)."""
    if runtime.cost_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Cost and capacity service is not configured.",
        )
    correlation_id = resolve_correlation_id(getattr(request.state, "correlation_id", None))
    updated = runtime.cost_service.decide_recommendation(
        principal=principal,
        rec_id=rec_id,
        approve=payload.approve,
        reason=payload.reason,
        correlation_id=correlation_id,
    )
    return _to_rec_item(updated)


@router.post("/capacity/benchmark", response_model=CapacityBenchmarkResponse)
def run_capacity_scale_benchmark(
    payload: CapacityBenchmarkRequest,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> CapacityBenchmarkResponse:
    """Run repeatable 500-agent synthetic scale latency + PostgreSQL EXPLAIN check (operator only)."""
    if "operator" not in principal.roles:
        raise DomainViolationError(
            ErrorCode.FORBIDDEN,
            "Capacity benchmark execution requires operator role.",
        )
    if runtime.capacity_benchmark_fn is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Capacity benchmark runner is not configured.",
        )
    result = runtime.capacity_benchmark_fn(
        principal,
        payload.repeats,
        payload.seed_scale_data,
        payload.telemetry_event_count,
        payload.usage_event_count,
    )
    return CapacityBenchmarkResponse.model_validate(result)
