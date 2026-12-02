"""PostgreSQL repository for Phase 01 synthetic fleet inventory and risk tiers."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from app.domain.entities import (
    GuardrailControlPosture,
    GuardrailPostureEvidence,
    InventoryAsset,
    InventoryLifecycleEvent,
    RiskControls,
    RiskTierAssessment,
)
from app.domain.states import (
    BusinessCriticality,
    DataSensitivity,
    DeploymentStatus,
    ExternalExposure,
    GuardrailPostureStatus,
    InventoryLifecycleState,
    PermissionBreadth,
    RiskTier,
    SideEffectImpact,
)
from app.persistence.db import db_transaction


def _to_plain_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _to_plain_json(v) for k, v in value.items()}
    if hasattr(value, "items"):
        return {str(k): _to_plain_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_plain_json(v) for v in value]
    return value


def _controls_to_json(controls: RiskControls | None) -> dict[str, Any] | None:
    if controls is None:
        return None
    return {
        "assessment_cadence": controls.assessment_cadence,
        "online_sampling_pct": controls.online_sampling_pct,
        "deployment_gate": controls.deployment_gate,
        "human_review_rule": controls.human_review_rule,
        "containment_authority": controls.containment_authority,
        "fallback_policy": controls.fallback_policy,
        "grants_runtime_permission": controls.grants_runtime_permission,
    }


def _posture_to_json(posture: GuardrailPostureEvidence | None) -> dict[str, Any] | None:
    if posture is None:
        return None
    return {
        "posture_rule_version": posture.posture_rule_version,
        "overall_status": posture.overall_status.value,
        "is_synthetic": posture.is_synthetic,
        "verification_provenance": posture.verification_provenance,
        "freshness_ttl_hours": posture.freshness_ttl_hours,
        "is_stale": posture.is_stale,
        "assessed_at": posture.assessed_at.isoformat() if posture.assessed_at else None,
        "assessor_version": posture.assessor_version,
        "unverified_or_stale_controls": list(posture.unverified_or_stale_controls),
        "grants_runtime_permission": posture.grants_runtime_permission,
        "controls": [
            {
                "control_name": c.control_name,
                "status": c.status.value,
                "evidence_source": c.evidence_source,
                "evidence_ref": c.evidence_ref,
                "assessed_at": c.assessed_at.isoformat() if c.assessed_at else None,
                "assessor_version": c.assessor_version,
                "scope": c.scope,
                "is_synthetic": c.is_synthetic,
            }
            for c in posture.controls
        ],
    }


def _parse_opt_dt(raw: Any) -> datetime | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.astimezone(timezone.utc)
    if isinstance(raw, str) and raw.strip():
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(timezone.utc)
    return None


def _posture_from_json(raw: Any) -> GuardrailPostureEvidence | None:
    if not isinstance(raw, dict):
        return None
    controls_raw = raw.get("controls") or []
    controls = tuple(
        GuardrailControlPosture(
            control_name=str(c["control_name"]),
            status=GuardrailPostureStatus(str(c["status"])),
            evidence_source=c.get("evidence_source"),
            evidence_ref=c.get("evidence_ref"),
            assessed_at=_parse_opt_dt(c.get("assessed_at")),
            assessor_version=c.get("assessor_version"),
            scope=c.get("scope"),
            is_synthetic=bool(c.get("is_synthetic", True)),
        )
        for c in controls_raw
        if isinstance(c, dict)
    )
    return GuardrailPostureEvidence(
        posture_rule_version=str(raw["posture_rule_version"]),
        overall_status=GuardrailPostureStatus(str(raw["overall_status"])),
        is_synthetic=bool(raw.get("is_synthetic", True)),
        verification_provenance=str(raw["verification_provenance"]),
        freshness_ttl_hours=int(raw["freshness_ttl_hours"]),
        is_stale=bool(raw.get("is_stale", False)),
        controls=controls,
        unverified_or_stale_controls=tuple(str(x) for x in (raw.get("unverified_or_stale_controls") or [])),
        assessed_at=_parse_opt_dt(raw.get("assessed_at")),
        assessor_version=raw.get("assessor_version"),
        grants_runtime_permission=bool(raw.get("grants_runtime_permission", False)),
    )


def _row_to_asset(row: tuple[Any, ...]) -> InventoryAsset:
    (
        asset_id,
        tenant_id,
        display_name,
        owner,
        purpose,
        domain,
        business_criticality,
        provider,
        model_name,
        model_version,
        framework,
        tools_capabilities,
        data_sources,
        data_sensitivity,
        permissions,
        permission_scope,
        environment,
        deployment_status,
        external_exposure,
        side_effect_impact,
        discovery_source,
        is_synthetic,
        last_seen_at,
        lifecycle_state,
        runtime_profile_id,
        provenance,
        risk_tier,
        risk_rule_version,
        risk_score,
        risk_rationale,
        missing_evidence_flags,
        requires_manual_review,
        risk_controls,
        risk_evaluated_at,
        guardrail_posture,
        created_at,
        updated_at,
    ) = row

    assessment: RiskTierAssessment | None = None
    if risk_tier is not None and risk_rule_version is not None and risk_controls is not None:
        assessment = RiskTierAssessment(
            tier=RiskTier(risk_tier),
            rule_version=str(risk_rule_version),
            score=int(risk_score or 0),
            rationale=tuple(str(r) for r in (risk_rationale or [])),
            missing_evidence_flags=tuple(str(f) for f in (missing_evidence_flags or [])),
            requires_manual_review=bool(requires_manual_review),
            controls=RiskControls(
                assessment_cadence=str(risk_controls["assessment_cadence"]),
                online_sampling_pct=int(risk_controls["online_sampling_pct"]),
                deployment_gate=str(risk_controls["deployment_gate"]),
                human_review_rule=str(risk_controls["human_review_rule"]),
                containment_authority=str(risk_controls["containment_authority"]),
                fallback_policy=str(risk_controls["fallback_policy"]),
                grants_runtime_permission=bool(
                    risk_controls.get("grants_runtime_permission", False)
                ),
            ),
            evaluated_at=risk_evaluated_at,
        )

    return InventoryAsset(
        asset_id=asset_id,
        tenant_id=tenant_id,
        display_name=display_name,
        owner=owner,
        purpose=purpose,
        domain=domain,
        business_criticality=BusinessCriticality(business_criticality),
        provider=provider,
        model_name=model_name,
        model_version=model_version,
        framework=framework,
        tools_capabilities=tuple(str(t) for t in (tools_capabilities or [])),
        data_sources=tuple(str(s) for s in (data_sources or [])),
        data_sensitivity=DataSensitivity(data_sensitivity),
        permissions=PermissionBreadth(permissions),
        permission_scope=permission_scope,
        environment=environment,
        deployment_status=DeploymentStatus(deployment_status),
        external_exposure=ExternalExposure(external_exposure),
        side_effect_impact=SideEffectImpact(side_effect_impact),
        discovery_source=discovery_source,
        is_synthetic=bool(is_synthetic),
        last_seen_at=last_seen_at,
        lifecycle_state=InventoryLifecycleState(lifecycle_state),
        runtime_profile_id=runtime_profile_id,
        provenance=provenance or {},
        risk_assessment=assessment,
        guardrail_posture=_posture_from_json(guardrail_posture),
        created_at=created_at,
        updated_at=updated_at,
    )


_ASSET_COLUMNS = """
    asset_id, tenant_id, display_name, owner, purpose, domain,
    business_criticality, provider, model_name, model_version, framework,
    tools_capabilities, data_sources, data_sensitivity, permissions,
    permission_scope, environment, deployment_status, external_exposure,
    side_effect_impact, discovery_source, is_synthetic, last_seen_at,
    lifecycle_state, runtime_profile_id, provenance, risk_tier,
    risk_rule_version, risk_score, risk_rationale, missing_evidence_flags,
    requires_manual_review, risk_controls, risk_evaluated_at,
    guardrail_posture, created_at, updated_at
"""


class PostgresInventoryRepository:
    """PostgreSQL persistence adapter implementing InventoryStorePort."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def seed_inventory_assets(
        self,
        assets: list[InventoryAsset],
        *,
        actor_id: str,
        correlation_id: str,
    ) -> int:
        if not assets:
            return 0
        inserted = 0
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                for asset in assets:
                    utc_now = asset.created_at or datetime.now(timezone.utc)
                    assessment = asset.risk_assessment
                    cur.execute(
                        """
                        INSERT INTO fleet_inventory_assets (
                            asset_id, tenant_id, display_name, owner, purpose, domain,
                            business_criticality, provider, model_name, model_version, framework,
                            tools_capabilities, data_sources, data_sensitivity, permissions,
                            permission_scope, environment, deployment_status, external_exposure,
                            side_effect_impact, discovery_source, is_synthetic, last_seen_at,
                            lifecycle_state, runtime_profile_id, provenance, risk_tier,
                            risk_rule_version, risk_score, risk_rationale, missing_evidence_flags,
                            requires_manual_review, risk_controls, risk_evaluated_at,
                            guardrail_posture, guardrail_posture_status, guardrail_posture_evaluated_at,
                            created_at, updated_at
                        ) VALUES (
                            %s, %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s, %s,
                            %s, %s, %s,
                            %s, %s
                        )
                        ON CONFLICT (asset_id) DO NOTHING
                        RETURNING asset_id
                        """,
                        (
                            asset.asset_id,
                            asset.tenant_id,
                            asset.display_name,
                            asset.owner,
                            asset.purpose,
                            asset.domain,
                            asset.business_criticality.value,
                            asset.provider,
                            asset.model_name,
                            asset.model_version,
                            asset.framework,
                            Jsonb(list(asset.tools_capabilities)),
                            Jsonb(list(asset.data_sources)),
                            asset.data_sensitivity.value,
                            asset.permissions.value,
                            asset.permission_scope,
                            asset.environment,
                            asset.deployment_status.value,
                            asset.external_exposure.value,
                            asset.side_effect_impact.value,
                            asset.discovery_source,
                            asset.is_synthetic,
                            asset.last_seen_at,
                            asset.lifecycle_state.value,
                            asset.runtime_profile_id,
                            Jsonb(_to_plain_json(asset.provenance)),
                            assessment.tier.value if assessment else None,
                            assessment.rule_version if assessment else None,
                            assessment.score if assessment else None,
                            Jsonb(list(assessment.rationale) if assessment else []),
                            Jsonb(list(assessment.missing_evidence_flags) if assessment else []),
                            assessment.requires_manual_review if assessment else False,
                            Jsonb(_controls_to_json(assessment.controls)) if assessment else None,
                            assessment.evaluated_at if assessment else None,
                            Jsonb(_posture_to_json(asset.guardrail_posture))
                            if asset.guardrail_posture
                            else None,
                            asset.guardrail_posture.overall_status.value
                            if asset.guardrail_posture
                            else None,
                            asset.guardrail_posture.assessed_at
                            if asset.guardrail_posture
                            else None,
                            utc_now,
                            asset.updated_at or utc_now,
                        ),
                    )
                    if cur.fetchone() is not None:
                        inserted += 1
                        cur.execute(
                            """
                            INSERT INTO fleet_inventory_events (
                                event_id, asset_id, tenant_id, event_type,
                                actor_id, event_timestamp, correlation_id, reason, details
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                            """,
                            (
                                f"ive_{uuid4().hex[:16]}",
                                asset.asset_id,
                                asset.tenant_id,
                                "INVENTORY_SEEDED",
                                actor_id,
                                asset.last_seen_at,
                                correlation_id,
                                "Deterministic synthetic inventory catalog seed.",
                                Jsonb(
                                    {
                                        "lifecycle_state": asset.lifecycle_state.value,
                                        "risk_tier": (
                                            assessment.tier.value if assessment else None
                                        ),
                                        "synthetic_only": True,
                                    }
                                ),
                            ),
                        )
        return inserted

    def get_inventory_asset(self, asset_id: str) -> InventoryAsset | None:
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        asset_id, tenant_id, display_name, owner, purpose, domain,
                        business_criticality, provider, model_name, model_version, framework,
                        tools_capabilities, data_sources, data_sensitivity, permissions,
                        permission_scope, environment, deployment_status, external_exposure,
                        side_effect_impact, discovery_source, is_synthetic, last_seen_at,
                        lifecycle_state, runtime_profile_id, provenance, risk_tier,
                        risk_rule_version, risk_score, risk_rationale, missing_evidence_flags,
                        requires_manual_review, risk_controls, risk_evaluated_at,
                        guardrail_posture, created_at, updated_at
                    FROM fleet_inventory_assets
                    WHERE asset_id = %s
                    """,
                    (asset_id,),
                )
                row = cur.fetchone()
                return _row_to_asset(row) if row is not None else None

    def list_inventory_assets(
        self,
        *,
        tenant_id: str,
        lifecycle_state: InventoryLifecycleState | None = None,
        risk_tier: RiskTier | None = None,
        domain: str | None = None,
        provider: str | None = None,
        framework: str | None = None,
        environment: str | None = None,
        business_criticality: BusinessCriticality | None = None,
        requires_manual_review: bool | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[InventoryAsset], int]:
        lc_val = lifecycle_state.value if lifecycle_state is not None else None
        rt_val = risk_tier.value if risk_tier is not None else None
        dom_val = domain.strip() if domain and domain.strip() else None
        prov_val = provider.strip() if provider and provider.strip() else None
        fw_val = framework.strip() if framework and framework.strip() else None
        env_val = environment.strip() if environment and environment.strip() else None
        crit_val = business_criticality.value if business_criticality is not None else None
        search_like = f"%{search.strip()}%" if search and search.strip() else None

        filter_params = (
            tenant_id,
            lc_val,
            lc_val,
            rt_val,
            rt_val,
            dom_val,
            dom_val,
            prov_val,
            prov_val,
            fw_val,
            fw_val,
            env_val,
            env_val,
            crit_val,
            crit_val,
            requires_manual_review,
            requires_manual_review,
            search_like,
            search_like,
            search_like,
            search_like,
            search_like,
        )

        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT COUNT(*)
                    FROM fleet_inventory_assets
                    WHERE tenant_id = %s
                      AND (%s::text IS NULL OR lifecycle_state = %s)
                      AND (%s::text IS NULL OR risk_tier = %s)
                      AND (%s::text IS NULL OR LOWER(domain) = LOWER(%s))
                      AND (%s::text IS NULL OR LOWER(provider) = LOWER(%s))
                      AND (%s::text IS NULL OR LOWER(framework) = LOWER(%s))
                      AND (%s::text IS NULL OR LOWER(environment) = LOWER(%s))
                      AND (%s::text IS NULL OR business_criticality = %s)
                      AND (%s::boolean IS NULL OR requires_manual_review = %s)
                      AND (
                        %s::text IS NULL
                        OR asset_id ILIKE %s
                        OR display_name ILIKE %s
                        OR owner ILIKE %s
                        OR purpose ILIKE %s
                      )
                    """,
                    filter_params,
                )
                count_row = cur.fetchone()
                total = int(count_row[0]) if count_row else 0

                cur.execute(
                    """
                    SELECT
                        asset_id, tenant_id, display_name, owner, purpose, domain,
                        business_criticality, provider, model_name, model_version, framework,
                        tools_capabilities, data_sources, data_sensitivity, permissions,
                        permission_scope, environment, deployment_status, external_exposure,
                        side_effect_impact, discovery_source, is_synthetic, last_seen_at,
                        lifecycle_state, runtime_profile_id, provenance, risk_tier,
                        risk_rule_version, risk_score, risk_rationale, missing_evidence_flags,
                        requires_manual_review, risk_controls, risk_evaluated_at,
                        guardrail_posture, created_at, updated_at
                    FROM fleet_inventory_assets
                    WHERE tenant_id = %s
                      AND (%s::text IS NULL OR lifecycle_state = %s)
                      AND (%s::text IS NULL OR risk_tier = %s)
                      AND (%s::text IS NULL OR LOWER(domain) = LOWER(%s))
                      AND (%s::text IS NULL OR LOWER(provider) = LOWER(%s))
                      AND (%s::text IS NULL OR LOWER(framework) = LOWER(%s))
                      AND (%s::text IS NULL OR LOWER(environment) = LOWER(%s))
                      AND (%s::text IS NULL OR business_criticality = %s)
                      AND (%s::boolean IS NULL OR requires_manual_review = %s)
                      AND (
                        %s::text IS NULL
                        OR asset_id ILIKE %s
                        OR display_name ILIKE %s
                        OR owner ILIKE %s
                        OR purpose ILIKE %s
                      )
                    ORDER BY asset_id ASC
                    LIMIT %s OFFSET %s
                    """,
                    (*filter_params, limit, offset),
                )
                rows = cur.fetchall()
        return [_row_to_asset(r) for r in rows], total

    def summarize_inventory(self, *, tenant_id: str) -> dict[str, object]:
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        lifecycle_state,
                        risk_tier,
                        domain,
                        provider,
                        framework,
                        runtime_profile_id,
                        requires_manual_review,
                        jsonb_array_length(missing_evidence_flags),
                        guardrail_posture_status
                    FROM fleet_inventory_assets
                    WHERE tenant_id = %s
                    """,
                    (tenant_id,),
                )
                rows = cur.fetchall()

        lifecycle_counts: Counter[str] = Counter()
        tier_counts: Counter[str] = Counter()
        domain_counts: Counter[str] = Counter()
        provider_counts: Counter[str] = Counter()
        framework_counts: Counter[str] = Counter()
        posture_counts: Counter[str] = Counter()
        executable_count = 0
        manual_review_count = 0
        missing_evidence_count = 0

        for lc, rt, dom, prov, fw, rt_profile, rev, missing_len, p_status in rows:
            lifecycle_counts[str(lc)] += 1
            if rt:
                tier_counts[str(rt)] += 1
            domain_counts[str(dom)] += 1
            provider_counts[str(prov)] += 1
            framework_counts[str(fw)] += 1
            posture_counts[str(p_status or "UNKNOWN")] += 1
            if rt_profile and lc in {
                InventoryLifecycleState.ONBOARDED.value,
                InventoryLifecycleState.ACTIVE.value,
            }:
                executable_count += 1
            if rev:
                manual_review_count += 1
            if (missing_len or 0) > 0:
                missing_evidence_count += 1

        return {
            "tenant_id": tenant_id,
            "synthetic_only": True,
            "discovery_disclaimer": (
                "Deterministic synthetic catalog simulation; external inventory records remain "
                "non-executable unless explicitly onboarded as active GAR profiles."
            ),
            "total_assets": len(rows),
            "onboarded_executable_count": executable_count,
            "requires_manual_review_count": manual_review_count,
            "missing_evidence_count": missing_evidence_count,
            "by_lifecycle_state": dict(sorted(lifecycle_counts.items())),
            "by_risk_tier": dict(sorted(tier_counts.items())),
            "by_posture_status": dict(sorted(posture_counts.items())),
            "by_domain": dict(sorted(domain_counts.items())),
            "by_provider": dict(sorted(provider_counts.items())),
            "by_framework": dict(sorted(framework_counts.items())),
        }

    def upsert_inventory_asset(
        self,
        asset: InventoryAsset,
        *,
        event: InventoryLifecycleEvent,
    ) -> None:
        utc_now = asset.updated_at or datetime.now(timezone.utc)
        created_at = asset.created_at or utc_now
        assessment = asset.risk_assessment
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO fleet_inventory_assets (
                        asset_id, tenant_id, display_name, owner, purpose, domain,
                        business_criticality, provider, model_name, model_version, framework,
                        tools_capabilities, data_sources, data_sensitivity, permissions,
                        permission_scope, environment, deployment_status, external_exposure,
                        side_effect_impact, discovery_source, is_synthetic, last_seen_at,
                        lifecycle_state, runtime_profile_id, provenance, risk_tier,
                        risk_rule_version, risk_score, risk_rationale, missing_evidence_flags,
                        requires_manual_review, risk_controls, risk_evaluated_at,
                        guardrail_posture, guardrail_posture_status, guardrail_posture_evaluated_at,
                        created_at, updated_at
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s,
                        %s, %s
                    )
                    ON CONFLICT (asset_id) DO UPDATE SET
                        display_name = EXCLUDED.display_name,
                        owner = EXCLUDED.owner,
                        purpose = EXCLUDED.purpose,
                        domain = EXCLUDED.domain,
                        business_criticality = EXCLUDED.business_criticality,
                        provider = EXCLUDED.provider,
                        model_name = EXCLUDED.model_name,
                        model_version = EXCLUDED.model_version,
                        framework = EXCLUDED.framework,
                        tools_capabilities = EXCLUDED.tools_capabilities,
                        data_sources = EXCLUDED.data_sources,
                        data_sensitivity = EXCLUDED.data_sensitivity,
                        permissions = EXCLUDED.permissions,
                        permission_scope = EXCLUDED.permission_scope,
                        environment = EXCLUDED.environment,
                        deployment_status = EXCLUDED.deployment_status,
                        external_exposure = EXCLUDED.external_exposure,
                        side_effect_impact = EXCLUDED.side_effect_impact,
                        discovery_source = EXCLUDED.discovery_source,
                        last_seen_at = EXCLUDED.last_seen_at,
                        lifecycle_state = EXCLUDED.lifecycle_state,
                        runtime_profile_id = EXCLUDED.runtime_profile_id,
                        provenance = EXCLUDED.provenance,
                        risk_tier = EXCLUDED.risk_tier,
                        risk_rule_version = EXCLUDED.risk_rule_version,
                        risk_score = EXCLUDED.risk_score,
                        risk_rationale = EXCLUDED.risk_rationale,
                        missing_evidence_flags = EXCLUDED.missing_evidence_flags,
                        requires_manual_review = EXCLUDED.requires_manual_review,
                        risk_controls = EXCLUDED.risk_controls,
                        risk_evaluated_at = EXCLUDED.risk_evaluated_at,
                        guardrail_posture = EXCLUDED.guardrail_posture,
                        guardrail_posture_status = EXCLUDED.guardrail_posture_status,
                        guardrail_posture_evaluated_at = EXCLUDED.guardrail_posture_evaluated_at,
                        updated_at = EXCLUDED.updated_at
                    """,
                    (
                        asset.asset_id,
                        asset.tenant_id,
                        asset.display_name,
                        asset.owner,
                        asset.purpose,
                        asset.domain,
                        asset.business_criticality.value,
                        asset.provider,
                        asset.model_name,
                        asset.model_version,
                        asset.framework,
                        Jsonb(list(asset.tools_capabilities)),
                        Jsonb(list(asset.data_sources)),
                        asset.data_sensitivity.value,
                        asset.permissions.value,
                        asset.permission_scope,
                        asset.environment,
                        asset.deployment_status.value,
                        asset.external_exposure.value,
                        asset.side_effect_impact.value,
                        asset.discovery_source,
                        asset.is_synthetic,
                        asset.last_seen_at,
                        asset.lifecycle_state.value,
                        asset.runtime_profile_id,
                        Jsonb(_to_plain_json(asset.provenance)),
                        assessment.tier.value if assessment else None,
                        assessment.rule_version if assessment else None,
                        assessment.score if assessment else None,
                        Jsonb(list(assessment.rationale) if assessment else []),
                        Jsonb(list(assessment.missing_evidence_flags) if assessment else []),
                        assessment.requires_manual_review if assessment else False,
                        Jsonb(_controls_to_json(assessment.controls)) if assessment else None,
                        assessment.evaluated_at if assessment else None,
                        Jsonb(_posture_to_json(asset.guardrail_posture))
                        if asset.guardrail_posture
                        else None,
                        asset.guardrail_posture.overall_status.value
                        if asset.guardrail_posture
                        else None,
                        asset.guardrail_posture.assessed_at
                        if asset.guardrail_posture
                        else None,
                        created_at,
                        utc_now,
                    ),
                )
                cur.execute(
                    """
                    INSERT INTO fleet_inventory_events (
                        event_id, asset_id, tenant_id, event_type,
                        actor_id, event_timestamp, correlation_id, reason, details
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        event.event_id,
                        event.asset_id,
                        event.tenant_id,
                        event.event_type,
                        event.actor_id,
                        event.timestamp,
                        event.correlation_id,
                        event.reason,
                        Jsonb(_to_plain_json(event.details)),
                    ),
                )

    def list_inventory_events(self, asset_id: str) -> list[InventoryLifecycleEvent]:
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT event_id, asset_id, tenant_id, event_type,
                           actor_id, event_timestamp, correlation_id, reason, details
                    FROM fleet_inventory_events
                    WHERE asset_id = %s
                    ORDER BY seq_num ASC
                    """,
                    (asset_id,),
                )
                rows = cur.fetchall()
        return [
            InventoryLifecycleEvent(
                event_id=r[0],
                asset_id=r[1],
                tenant_id=r[2],
                event_type=r[3],
                actor_id=r[4],
                timestamp=r[5],
                correlation_id=r[6],
                reason=r[7],
                details=r[8] or {},
            )
            for r in rows
        ]
