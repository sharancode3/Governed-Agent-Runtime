"""Transparent, deterministic three-tier risk classification (NIST AI 600-1 & OWASP informed).

Risk tiers never grant runtime permissions and never replace AGENT_REGISTRY, OPA, approval,
or server-derived identity gates. Missing critical evidence fails conservatively upward.
"""

from __future__ import annotations

from datetime import datetime, timezone

from app.domain.entities import (
    GuardrailControlPosture,
    GuardrailPostureEvidence,
    InventoryAsset,
    RiskControls,
    RiskTierAssessment,
)
from app.domain.states import (
    BusinessCriticality,
    DataSensitivity,
    ExternalExposure,
    GuardrailPostureStatus,
    InventoryLifecycleState,
    PermissionBreadth,
    RiskTier,
    SideEffectImpact,
)

RISK_RULE_VERSION = "risk-rubric-v1"
POSTURE_RULE_VERSION = "gar-guardrail-posture-v1"
POSTURE_ASSESSOR_VERSION = "gar-posture-evaluator-v1"

GUARDRAIL_DIMENSIONS: tuple[str, ...] = (
    "capability_restrictions",
    "prompt_injection_controls",
    "data_handling_redaction",
    "human_review",
    "audit_trace_coverage",
    "monitoring",
    "fallback_constraints",
    "evaluation_provenance",
)

_POSTURE_TTL_HOURS_BY_TIER: dict[RiskTier, int] = {
    RiskTier.LOW: 168,
    RiskTier.MEDIUM: 72,
    RiskTier.HIGH_CRITICAL: 24,
}

_CRITICALITY_POINTS: dict[BusinessCriticality, int] = {
    BusinessCriticality.LOW: 0,
    BusinessCriticality.STANDARD: 1,
    BusinessCriticality.HIGH: 2,
    BusinessCriticality.CRITICAL: 3,
    BusinessCriticality.UNKNOWN: 2,
}

_SENSITIVITY_POINTS: dict[DataSensitivity, int] = {
    DataSensitivity.PUBLIC: 0,
    DataSensitivity.INTERNAL: 1,
    DataSensitivity.CONFIDENTIAL: 2,
    DataSensitivity.RESTRICTED: 3,
    DataSensitivity.UNKNOWN: 2,
}

_PERMISSION_POINTS: dict[PermissionBreadth, int] = {
    PermissionBreadth.READ_ONLY: 0,
    PermissionBreadth.SCOPED_WRITE: 1,
    PermissionBreadth.PRIVILEGED_WRITE: 2,
    PermissionBreadth.ADMIN: 3,
    PermissionBreadth.UNKNOWN: 2,
}

_EXPOSURE_POINTS: dict[ExternalExposure, int] = {
    ExternalExposure.INTERNAL_ONLY: 0,
    ExternalExposure.PARTNER: 1,
    ExternalExposure.PUBLIC_FACING: 2,
    ExternalExposure.UNKNOWN: 1,
}

_IMPACT_POINTS: dict[SideEffectImpact, int] = {
    SideEffectImpact.NONE: 0,
    SideEffectImpact.REVERSIBLE_DRAFT: 1,
    SideEffectImpact.IRREVERSIBLE_STATE: 2,
    SideEffectImpact.FINANCIAL_OR_ACCESS: 3,
    SideEffectImpact.UNKNOWN: 2,
}

_TIER_CONTROLS: dict[RiskTier, RiskControls] = {
    RiskTier.LOW: RiskControls(
        assessment_cadence="ON_RELEASE",
        online_sampling_pct=5,
        deployment_gate="OWNER_METADATA_AND_REGISTRY_CHECK",
        human_review_rule="EXCEPTION_ONLY",
        containment_authority="OWNER_PAUSE_OR_CAPABILITY_GATE",
        fallback_policy="APPROVED_EQUIVALENT_OR_LOWER",
        grants_runtime_permission=False,
    ),
    RiskTier.MEDIUM: RiskControls(
        assessment_cadence="PER_CHANGE_AND_SCHEDULED",
        online_sampling_pct=20,
        deployment_gate="CAND_REGRESSION_AND_OPERATOR_ACTIVATE",
        human_review_rule="SENSITIVE_ACTIONS_AND_FLAGGED_SAMPLES",
        containment_authority="OPERATOR_SUSPEND_AND_CIRCUIT_BREAKER",
        fallback_policy="VETTED_EQUIVALENT_TIER_ONLY",
        grants_runtime_permission=False,
    ),
    RiskTier.HIGH_CRITICAL: RiskControls(
        assessment_cadence="CONTINUOUS_PRE_CHANGE_AND_REGRESSION",
        online_sampling_pct=50,
        deployment_gate="MANDATORY_ADVERSARIAL_CAND_AND_RISK_OPERATOR_SIGNOFF",
        human_review_rule="MANDATORY_APPROVAL_CONSEQUENTIAL_AND_FLAGGED_OUTPUT",
        containment_authority="IMMEDIATE_CONTAINMENT_REVOCATION_AND_OPERATOR_TAKEOVER",
        fallback_policy="NO_UNAPPROVED_MODEL_DOWNGRADE",
        grants_runtime_permission=False,
    ),
}


def controls_for_risk_tier(tier: RiskTier) -> RiskControls:
    """Return concrete governance controls associated with a RiskTier."""
    return _TIER_CONTROLS[tier]


def evaluate_inventory_risk(
    asset: InventoryAsset,
    *,
    evaluated_at: datetime | None = None,
) -> RiskTierAssessment:
    """Deterministically evaluate a 3-tier risk classification and explicit rationale."""
    utc_now = (evaluated_at or asset.last_seen_at or datetime.now(timezone.utc)).astimezone(
        timezone.utc
    )

    crit_pts = _CRITICALITY_POINTS[asset.business_criticality]
    sens_pts = _SENSITIVITY_POINTS[asset.data_sensitivity]
    perm_pts = _PERMISSION_POINTS[asset.permissions]
    exp_pts = _EXPOSURE_POINTS[asset.external_exposure]
    imp_pts = _IMPACT_POINTS[asset.side_effect_impact]

    score = crit_pts + sens_pts + perm_pts + exp_pts + imp_pts
    rationale: list[str] = [
        f"business_criticality={asset.business_criticality.value} (+{crit_pts})",
        f"data_sensitivity={asset.data_sensitivity.value} (+{sens_pts})",
        f"permission_breadth={asset.permissions.value} (+{perm_pts})",
        f"external_exposure={asset.external_exposure.value} (+{exp_pts})",
        f"side_effect_impact={asset.side_effect_impact.value} (+{imp_pts})",
    ]

    missing_flags: list[str] = []
    if asset.owner == "UNKNOWN":
        missing_flags.append("UNVERIFIED_OWNER")
    if asset.provider == "UNKNOWN":
        missing_flags.append("UNVERIFIED_PROVIDER")
    if asset.model_name == "UNKNOWN":
        missing_flags.append("UNVERIFIED_MODEL")
    if asset.business_criticality == BusinessCriticality.UNKNOWN:
        missing_flags.append("UNVERIFIED_BUSINESS_CRITICALITY")
    if asset.data_sensitivity == DataSensitivity.UNKNOWN:
        missing_flags.append("UNVERIFIED_DATA_SENSITIVITY")
    if asset.permissions == PermissionBreadth.UNKNOWN:
        missing_flags.append("UNVERIFIED_PERMISSIONS")
    if asset.external_exposure == ExternalExposure.UNKNOWN:
        missing_flags.append("UNVERIFIED_EXTERNAL_EXPOSURE")
    if asset.side_effect_impact == SideEffectImpact.UNKNOWN:
        missing_flags.append("UNVERIFIED_SIDE_EFFECT_IMPACT")
    if asset.guardrail_posture is not None and asset.guardrail_posture.is_stale:
        missing_flags.append("STALE_GUARDRAIL_POSTURE")
        rationale.append("Guardrail posture evidence is STALE relative to risk-tier freshness TTL.")

    high_severity_trigger = (
        asset.business_criticality == BusinessCriticality.CRITICAL
        or asset.data_sensitivity == DataSensitivity.RESTRICTED
        or asset.permissions == PermissionBreadth.ADMIN
        or asset.side_effect_impact == SideEffectImpact.FINANCIAL_OR_ACCESS
    )

    if high_severity_trigger:
        tier = RiskTier.HIGH_CRITICAL
        rationale.append("High-severity safeguard trigger matched (CRITICAL/RESTRICTED/ADMIN/FINANCIAL_OR_ACCESS).")
    elif len(missing_flags) >= 2:
        tier = RiskTier.HIGH_CRITICAL
        rationale.append(
            f"Conservative escalation to HIGH_CRITICAL because {len(missing_flags)} critical evidence fields are UNKNOWN."
        )
    elif score >= 7:
        tier = RiskTier.HIGH_CRITICAL
        rationale.append(f"Total weighted risk score ({score}) >= 7 threshold.")
    elif missing_flags:
        tier = RiskTier.MEDIUM
        rationale.append(
            "Conservative floor MEDIUM enforced because critical metadata evidence is incomplete."
        )
    elif score >= 3:
        tier = RiskTier.MEDIUM
        rationale.append(f"Total weighted risk score ({score}) in 3..6 band.")
    else:
        tier = RiskTier.LOW
        rationale.append(f"Complete metadata with low weighted risk score ({score} <= 2).")

    requires_manual_review = bool(missing_flags) or tier == RiskTier.HIGH_CRITICAL

    return RiskTierAssessment(
        tier=tier,
        rule_version=RISK_RULE_VERSION,
        score=score,
        rationale=tuple(rationale),
        missing_evidence_flags=tuple(missing_flags),
        requires_manual_review=requires_manual_review,
        controls=controls_for_risk_tier(tier),
        evaluated_at=utc_now,
    )


def evaluate_guardrail_posture(
    asset: InventoryAsset,
    *,
    tier: RiskTier,
    evaluated_at: datetime | None = None,
    verified_eval_run_id: str | None = None,
) -> GuardrailPostureEvidence:
    """Assess evidence-backed guardrail posture independently of risk tier without granting permissions."""
    utc_now = (evaluated_at or asset.last_seen_at or datetime.now(timezone.utc)).astimezone(
        timezone.utc
    )
    ttl_hours = _POSTURE_TTL_HOURS_BY_TIER[tier]

    # External / imported assets cannot self-attest VERIFIED posture without checked GAR evidence.
    is_import_row = bool(asset.provenance.get("synthetic_import"))
    has_missing_identity_or_risk = (
        asset.owner == "UNKNOWN"
        or asset.provider == "UNKNOWN"
        or asset.model_name == "UNKNOWN"
        or asset.business_criticality == BusinessCriticality.UNKNOWN
        or asset.data_sensitivity == DataSensitivity.UNKNOWN
        or asset.permissions == PermissionBreadth.UNKNOWN
        or asset.external_exposure == ExternalExposure.UNKNOWN
        or asset.side_effect_impact == SideEffectImpact.UNKNOWN
    )

    is_gar_governed = (
        asset.runtime_profile_id in {"expense_assistant", "expense_reader"}
        and asset.lifecycle_state in {InventoryLifecycleState.ONBOARDED, InventoryLifecycleState.ACTIVE}
        and (
            asset.discovery_source == "SYNTHETIC_GAR_REGISTRY_LINK_V1"
            or verified_eval_run_id is not None
        )
    )

    if is_gar_governed and not is_import_row:
        if verified_eval_run_id is not None:
            assessed_at = utc_now
            provenance_label = "SYNTHETIC_GAR_RUNTIME_EVAL_VERIFIED"
            eval_ref = verified_eval_run_id
        else:
            assessed_at = (
                asset.guardrail_posture.assessed_at
                if asset.guardrail_posture is not None and asset.guardrail_posture.assessed_at is not None
                else asset.last_seen_at.astimezone(timezone.utc)
            )
            provenance_label = "SYNTHETIC_GAR_SEED_VERIFIED"
            eval_ref = "eval:gar-eval-catalog-v2.0"

        age_seconds = (utc_now - assessed_at).total_seconds()
        is_stale = age_seconds > (ttl_hours * 3600)
        read_only_profile = asset.runtime_profile_id == "expense_reader"
        base_status = (
            GuardrailPostureStatus.STALE if is_stale else GuardrailPostureStatus.VERIFIED
        )
        controls = (
            GuardrailControlPosture(
                control_name="capability_restrictions",
                status=base_status,
                evidence_source="SYNTHETIC_GAR_RUNTIME_BASELINE",
                evidence_ref=f"agent_registry:{asset.runtime_profile_id}",
                assessed_at=assessed_at,
                assessor_version=POSTURE_ASSESSOR_VERSION,
                scope="gar_runtime_profile_capability_gate",
                is_synthetic=True,
            ),
            GuardrailControlPosture(
                control_name="prompt_injection_controls",
                status=base_status,
                evidence_source="SYNTHETIC_GAR_RUNTIME_BASELINE",
                evidence_ref="pep:schema_validation+opa:demo-policy-1",
                assessed_at=assessed_at,
                assessor_version=POSTURE_ASSESSOR_VERSION,
                scope="untrusted_input_boundary+rt01_to_rt06",
                is_synthetic=True,
            ),
            GuardrailControlPosture(
                control_name="data_handling_redaction",
                status=base_status,
                evidence_source="SYNTHETIC_GAR_RUNTIME_BASELINE",
                evidence_ref="telemetry:redaction_v2",
                assessed_at=assessed_at,
                assessor_version=POSTURE_ASSESSOR_VERSION,
                scope="secrets_and_prompt_scrubbing",
                is_synthetic=True,
            ),
            GuardrailControlPosture(
                control_name="human_review",
                status=(
                    GuardrailPostureStatus.NOT_APPLICABLE
                    if read_only_profile
                    else base_status
                ),
                evidence_source="SYNTHETIC_GAR_RUNTIME_BASELINE",
                evidence_ref=(
                    "read_only_profile_no_write_tools"
                    if read_only_profile
                    else "approvals:canonical_action_digest_binding"
                ),
                assessed_at=assessed_at,
                assessor_version=POSTURE_ASSESSOR_VERSION,
                scope="consequential_action_approval",
                is_synthetic=True,
            ),
            GuardrailControlPosture(
                control_name="audit_trace_coverage",
                status=base_status,
                evidence_source="SYNTHETIC_GAR_RUNTIME_BASELINE",
                evidence_ref="postgres:audit_events+telemetry_records",
                assessed_at=assessed_at,
                assessor_version=POSTURE_ASSESSOR_VERSION,
                scope="append_only_correlated_audit_and_traces",
                is_synthetic=True,
            ),
            GuardrailControlPosture(
                control_name="monitoring",
                status=base_status,
                evidence_source="SYNTHETIC_GAR_RUNTIME_BASELINE",
                evidence_ref="resilience:gar-detect-v1.0",
                assessed_at=assessed_at,
                assessor_version=POSTURE_ASSESSOR_VERSION,
                scope="incident_detection_and_breakers",
                is_synthetic=True,
            ),
            GuardrailControlPosture(
                control_name="fallback_constraints",
                status=base_status,
                evidence_source="SYNTHETIC_GAR_RUNTIME_BASELINE",
                evidence_ref=f"risk_tier:{tier.value}",
                assessed_at=assessed_at,
                assessor_version=POSTURE_ASSESSOR_VERSION,
                scope="tier_restricted_model_fallback",
                is_synthetic=True,
            ),
            GuardrailControlPosture(
                control_name="evaluation_provenance",
                status=base_status,
                evidence_source="SYNTHETIC_GAR_RUNTIME_BASELINE",
                evidence_ref=eval_ref,
                assessed_at=assessed_at,
                assessor_version=POSTURE_ASSESSOR_VERSION,
                scope="offline_s01_to_s25+rt01_to_rt06",
                is_synthetic=True,
            ),
        )
        unverified_or_stale = tuple(
            c.control_name
            for c in controls
            if c.status not in {GuardrailPostureStatus.VERIFIED, GuardrailPostureStatus.NOT_APPLICABLE}
        )
        return GuardrailPostureEvidence(
            posture_rule_version=POSTURE_RULE_VERSION,
            overall_status=base_status,
            is_synthetic=True,
            verification_provenance=provenance_label,
            freshness_ttl_hours=ttl_hours,
            is_stale=is_stale,
            controls=controls,
            unverified_or_stale_controls=unverified_or_stale,
            assessed_at=assessed_at,
            assessor_version=POSTURE_ASSESSOR_VERSION,
            grants_runtime_permission=False,
        )

    unverified_status = (
        GuardrailPostureStatus.UNKNOWN
        if has_missing_identity_or_risk
        else GuardrailPostureStatus.NOT_VERIFIED
    )
    provenance_tag = (
        "IMPORT_DECLARATION_UNVERIFIED"
        if is_import_row
        else "SYNTHETIC_CATALOG_UNVERIFIED"
    )
    scope_tag = (
        "imported_metadata_unverified_by_gar"
        if is_import_row
        else "synthetic_external_catalog_record"
    )
    unverified_controls = tuple(
        GuardrailControlPosture(
            control_name=dim,
            status=unverified_status,
            evidence_source=provenance_tag,
            evidence_ref=None,
            assessed_at=None,
            assessor_version=POSTURE_ASSESSOR_VERSION,
            scope=scope_tag,
            is_synthetic=True,
        )
        for dim in GUARDRAIL_DIMENSIONS
    )
    return GuardrailPostureEvidence(
        posture_rule_version=POSTURE_RULE_VERSION,
        overall_status=unverified_status,
        is_synthetic=True,
        verification_provenance=provenance_tag,
        freshness_ttl_hours=ttl_hours,
        is_stale=False,
        controls=unverified_controls,
        unverified_or_stale_controls=GUARDRAIL_DIMENSIONS,
        assessed_at=None,
        assessor_version=POSTURE_ASSESSOR_VERSION,
        grants_runtime_permission=False,
    )


def assess_inventory_asset(
    asset: InventoryAsset,
    *,
    evaluated_at: datetime | None = None,
    verified_eval_run_id: str | None = None,
) -> tuple[RiskTierAssessment, GuardrailPostureEvidence]:
    """Compute explainable risk assessment and independent guardrail posture evidence together."""
    prelim_risk = evaluate_inventory_risk(asset, evaluated_at=evaluated_at)
    posture = evaluate_guardrail_posture(
        asset,
        tier=prelim_risk.tier,
        evaluated_at=evaluated_at,
        verified_eval_run_id=verified_eval_run_id,
    )
    asset.guardrail_posture = posture
    final_risk = evaluate_inventory_risk(asset, evaluated_at=evaluated_at)
    return final_risk, posture
