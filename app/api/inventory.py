"""Phase 01 versioned routes (/v1/inventory) for fleet catalog & explainable risk tiers."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Request, status

from app.api.dependencies import CurrentPrincipal, CurrentRuntime
from app.api.errors import get_correlation_id
from app.api.schemas import (
    GuardrailControlPostureItem,
    GuardrailPostureResponse,
    ImportRowErrorItem,
    InventoryAssetDetailResponse,
    InventoryAssetsListResponse,
    InventoryAssetSummaryItem,
    InventoryImportRequest,
    InventoryImportResponse,
    InventoryLifecycleEventItem,
    InventorySummaryResponse,
    ReassessInventoryRequest,
    RiskControlsResponse,
    RiskTierAssessmentResponse,
    TransitionInventoryLifecycleRequest,
)
from app.domain.entities import InventoryAsset
from app.domain.states import (
    BusinessCriticality,
    DomainViolationError,
    ErrorCode,
    InventoryLifecycleState,
    RiskTier,
)
from app.telemetry import redact_mapping

router = APIRouter(prefix="/v1/inventory", tags=["inventory-and-risk"])


def _to_asset_item(asset: InventoryAsset) -> InventoryAssetSummaryItem:
    assessment_item: RiskTierAssessmentResponse | None = None
    if asset.risk_assessment is not None:
        a = asset.risk_assessment
        assessment_item = RiskTierAssessmentResponse(
            tier=a.tier.value,
            rule_version=a.rule_version,
            score=a.score,
            rationale=list(a.rationale),
            missing_evidence_flags=list(a.missing_evidence_flags),
            requires_manual_review=a.requires_manual_review,
            controls=RiskControlsResponse(
                assessment_cadence=a.controls.assessment_cadence,
                online_sampling_pct=a.controls.online_sampling_pct,
                deployment_gate=a.controls.deployment_gate,
                human_review_rule=a.controls.human_review_rule,
                containment_authority=a.controls.containment_authority,
                fallback_policy=a.controls.fallback_policy,
                grants_runtime_permission=a.controls.grants_runtime_permission,
            ),
            evaluated_at=a.evaluated_at,
        )

    posture_item: GuardrailPostureResponse | None = None
    if asset.guardrail_posture is not None:
        gp = asset.guardrail_posture
        posture_item = GuardrailPostureResponse(
            posture_rule_version=gp.posture_rule_version,
            overall_status=gp.overall_status.value,
            is_synthetic=gp.is_synthetic,
            verification_provenance=gp.verification_provenance,
            freshness_ttl_hours=gp.freshness_ttl_hours,
            is_stale=gp.is_stale,
            assessed_at=gp.assessed_at,
            assessor_version=gp.assessor_version,
            unverified_or_stale_controls=list(gp.unverified_or_stale_controls),
            controls=[
                GuardrailControlPostureItem(
                    control_name=c.control_name,
                    status=c.status.value,
                    evidence_source=c.evidence_source,
                    evidence_ref=c.evidence_ref,
                    assessed_at=c.assessed_at,
                    assessor_version=c.assessor_version,
                    scope=c.scope,
                    is_synthetic=c.is_synthetic,
                )
                for c in gp.controls
            ],
            grants_runtime_permission=gp.grants_runtime_permission,
        )

    return InventoryAssetSummaryItem(
        asset_id=asset.asset_id,
        tenant_id=asset.tenant_id,
        display_name=asset.display_name,
        owner=asset.owner,
        purpose=asset.purpose,
        domain=asset.domain,
        business_criticality=asset.business_criticality.value,
        provider=asset.provider,
        model_name=asset.model_name,
        model_version=asset.model_version,
        framework=asset.framework,
        tools_capabilities=list(asset.tools_capabilities),
        data_sources=list(asset.data_sources),
        data_sensitivity=asset.data_sensitivity.value,
        permissions=asset.permissions.value,
        permission_scope=asset.permission_scope,
        environment=asset.environment,
        deployment_status=asset.deployment_status.value,
        external_exposure=asset.external_exposure.value,
        side_effect_impact=asset.side_effect_impact.value,
        discovery_source=asset.discovery_source,
        is_synthetic=asset.is_synthetic,
        last_seen_at=asset.last_seen_at,
        lifecycle_state=asset.lifecycle_state.value,
        runtime_profile_id=asset.runtime_profile_id,
        executable_in_gar=asset.is_executable_runtime_profile(),
        provenance=redact_mapping(asset.provenance),
        risk_assessment=assessment_item,
        guardrail_posture=posture_item,
        created_at=asset.created_at,
        updated_at=asset.updated_at,
    )


@router.get("/agents", response_model=InventoryAssetsListResponse)
def list_inventory_agents(
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
    lifecycle_state: InventoryLifecycleState | None = None,
    risk_tier: RiskTier | None = None,
    domain: str | None = None,
    provider: str | None = None,
    framework: str | None = None,
    environment: str | None = None,
    business_criticality: BusinessCriticality | None = None,
    requires_manual_review: bool | None = None,
    search: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> InventoryAssetsListResponse:
    """List paginated, filtered synthetic fleet inventory records within caller tenant scope."""
    if runtime.inventory_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Fleet inventory service is unavailable.",
        )
    assets, total = runtime.inventory_service.list_assets(
        principal=principal,
        lifecycle_state=lifecycle_state,
        risk_tier=risk_tier,
        domain=domain,
        provider=provider,
        framework=framework,
        environment=environment,
        business_criticality=business_criticality,
        requires_manual_review=requires_manual_review,
        search=search,
        limit=limit,
        offset=offset,
    )
    return InventoryAssetsListResponse(
        assets=[_to_asset_item(a) for a in assets],
        total=total,
        limit=limit,
        offset=offset,
        synthetic_only=True,
    )


@router.get("/summary", response_model=InventorySummaryResponse)
def get_inventory_summary(
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> InventorySummaryResponse:
    """Summarize synthetic fleet distribution by lifecycle, risk tier, domain, provider, and framework."""
    if runtime.inventory_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Fleet inventory service is unavailable.",
        )
    summary = runtime.inventory_service.get_summary(principal=principal)
    return InventorySummaryResponse.model_validate(summary)


@router.get("/agents/{asset_id}", response_model=InventoryAssetDetailResponse)
def get_inventory_agent_detail(
    asset_id: str,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> InventoryAssetDetailResponse:
    """Inspect a single inventory asset, explainable risk assessment, and audit history."""
    if runtime.inventory_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Fleet inventory service is unavailable.",
        )
    asset, events = runtime.inventory_service.get_asset_detail(
        principal=principal,
        asset_id=asset_id,
    )
    return InventoryAssetDetailResponse(
        asset=_to_asset_item(asset),
        lifecycle_events=[
            InventoryLifecycleEventItem(
                event_id=e.event_id,
                asset_id=e.asset_id,
                tenant_id=e.tenant_id,
                event_type=e.event_type,
                actor_id=e.actor_id,
                timestamp=e.timestamp,
                correlation_id=e.correlation_id,
                reason=e.reason,
                details=redact_mapping(e.details),
            )
            for e in events
        ],
    )


@router.post(
    "/import",
    response_model=InventoryImportResponse,
    status_code=status.HTTP_200_OK,
)
def import_synthetic_inventory(
    payload: InventoryImportRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> InventoryImportResponse:
    """Operator-only validated synthetic batch import with duplicate/error reporting."""
    if runtime.inventory_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Fleet inventory service is unavailable.",
        )
    result = runtime.inventory_service.import_synthetic_assets(
        principal=principal,
        rows=payload.assets,
        correlation_id=get_correlation_id(request),
    )
    return InventoryImportResponse(
        batch_id=result.batch_id,
        total_submitted=result.total_submitted,
        accepted_count=result.accepted_count,
        skipped_duplicate_count=result.skipped_duplicate_count,
        rejected_count=result.rejected_count,
        rejected_rows=[
            ImportRowErrorItem(
                row_index=err.row_index,
                asset_id=err.asset_id,
                code=err.code,
                message=err.message,
            )
            for err in result.rejected_rows
        ],
        synthetic_only=result.synthetic_only,
    )


@router.post("/agents/{asset_id}/assess", response_model=InventoryAssetSummaryItem)
def reassess_inventory_agent(
    asset_id: str,
    payload: ReassessInventoryRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> InventoryAssetSummaryItem:
    """Operator-only deterministic risk re-evaluation preserving rationale and provenance."""
    if runtime.inventory_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Fleet inventory service is unavailable.",
        )
    updated = runtime.inventory_service.reassess_asset(
        principal=principal,
        asset_id=asset_id,
        reason=payload.reason,
        correlation_id=get_correlation_id(request),
    )
    return _to_asset_item(updated)


@router.post("/agents/{asset_id}/lifecycle", response_model=InventoryAssetSummaryItem)
def transition_inventory_agent_lifecycle(
    asset_id: str,
    payload: TransitionInventoryLifecycleRequest,
    request: Request,
    principal: CurrentPrincipal,
    runtime: CurrentRuntime,
) -> InventoryAssetSummaryItem:
    """Operator-only inventory lifecycle transition enforcing runtime profile linkage."""
    if runtime.inventory_service is None:
        raise DomainViolationError(
            ErrorCode.DEPENDENCY_NOT_READY,
            "Fleet inventory service is unavailable.",
        )
    try:
        target = InventoryLifecycleState(payload.target_state.strip().upper())
    except ValueError as exc:
        raise DomainViolationError(
            ErrorCode.VALIDATION_ERROR,
            f"Unsupported target_state '{payload.target_state}'.",
        ) from exc

    updated = runtime.inventory_service.transition_asset_lifecycle(
        principal=principal,
        asset_id=asset_id,
        target_state=target,
        reason=payload.reason,
        runtime_profile_id=payload.runtime_profile_id,
        correlation_id=get_correlation_id(request),
    )
    return _to_asset_item(updated)
