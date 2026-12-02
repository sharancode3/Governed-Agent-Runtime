"""Phase 01 unit tests: canonical inventory, risk rubric determinism, and import validation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from app.application.inventory_service import InMemoryInventoryRepository, InventoryService
from app.domain.entities import (
    InventoryAsset,
    ModelProposalCandidate,
    ModelTurnResult,
    PrincipalContext,
)
from app.domain.states import (
    BusinessCriticality,
    DataSensitivity,
    DecisionOutcome,
    DecisionSource,
    DeploymentStatus,
    DomainViolationError,
    ErrorCode,
    ExternalExposure,
    GuardrailPostureStatus,
    InventoryLifecycleState,
    PermissionBreadth,
    RiskTier,
    SideEffectImpact,
)
from app.inventory import (
    GUARDRAIL_DIMENSIONS,
    POSTURE_RULE_VERSION,
    RISK_RULE_VERSION,
    SYNTHETIC_FLEET_DEFAULT_COUNT,
    assess_inventory_asset,
    build_synthetic_fleet_catalog,
    evaluate_inventory_risk,
)
from app.registry import InMemoryAgentRegistry

_NOW = datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc)
_OPERATOR = PrincipalContext(
    principal_id="ops_001",
    roles=frozenset({"operator", "approver"}),
    tenant_id="tenant_demo",
    auth_method="synthetic_dev_header",
)
_APPROVER = PrincipalContext(
    principal_id="mgr_901",
    roles=frozenset({"approver"}),
    tenant_id="tenant_demo",
    auth_method="synthetic_dev_header",
)
_REQUESTER = PrincipalContext(
    principal_id="emp_101",
    roles=frozenset({"requester"}),
    tenant_id="tenant_demo",
    auth_method="synthetic_dev_header",
)


def _make_asset(
    *,
    asset_id: str = "inv_custom_01",
    owner: str = "finance-owner",
    provider: str = "gemini",
    model_name: str = "gemini-2.5-flash",
    criticality: BusinessCriticality = BusinessCriticality.LOW,
    sensitivity: DataSensitivity = DataSensitivity.INTERNAL,
    permissions: PermissionBreadth = PermissionBreadth.READ_ONLY,
    exposure: ExternalExposure = ExternalExposure.INTERNAL_ONLY,
    impact: SideEffectImpact = SideEffectImpact.NONE,
    lifecycle: InventoryLifecycleState = InventoryLifecycleState.DISCOVERED,
) -> InventoryAsset:
    return InventoryAsset(
        asset_id=asset_id,
        tenant_id="tenant_demo",
        display_name="Custom Synthetic Agent",
        owner=owner,
        purpose="Synthetic test purpose.",
        domain="finance",
        business_criticality=criticality,
        provider=provider,
        model_name=model_name,
        model_version="v1",
        framework="langgraph",
        tools_capabilities=("doc.search",),
        data_sources=("synthetic_docs",),
        data_sensitivity=sensitivity,
        permissions=permissions,
        permission_scope="tenant_demo:read",
        environment="staging",
        deployment_status=DeploymentStatus.STAGING,
        external_exposure=exposure,
        side_effect_impact=impact,
        discovery_source="SYNTHETIC_UNIT_FIXTURE",
        is_synthetic=True,
        last_seen_at=_NOW,
        lifecycle_state=lifecycle,
    )


def test_deterministic_500_catalog_generation_and_executable_boundary() -> None:
    """500 synthetic heterogeneous records generate deterministically and keep unmanaged entries non-executable."""
    first = build_synthetic_fleet_catalog(total_assets=SYNTHETIC_FLEET_DEFAULT_COUNT)
    second = build_synthetic_fleet_catalog(total_assets=SYNTHETIC_FLEET_DEFAULT_COUNT)

    assert len(first) == 500
    assert [a.asset_id for a in first] == [a.asset_id for a in second]
    assert all(a.is_synthetic is True for a in first)
    assert len({a.domain for a in first}) == 6
    assert len({a.provider for a in first}) >= 5
    assert len({a.framework for a in first}) == 5

    executable = [a for a in first if a.is_executable_runtime_profile()]
    assert {a.runtime_profile_id for a in executable} == {"expense_assistant", "expense_reader"}
    assert all(a.risk_assessment is not None for a in first)


def test_risk_tier_rubric_is_deterministic_and_missing_evidence_is_never_low() -> None:
    """Complete low-impact asset yields LOW; single missing field -> MEDIUM; >=2 missing -> HIGH_CRITICAL."""
    low_asset = _make_asset()
    r1 = evaluate_inventory_risk(low_asset, evaluated_at=_NOW)
    r2 = evaluate_inventory_risk(low_asset, evaluated_at=_NOW)
    assert r1 == r2
    assert r1.tier == RiskTier.LOW
    assert r1.rule_version == RISK_RULE_VERSION
    assert r1.missing_evidence_flags == ()
    assert r1.controls.grants_runtime_permission is False
    assert r1.controls.online_sampling_pct == 5

    one_missing = _make_asset(owner="  ")
    assert one_missing.owner == "UNKNOWN"
    r_med = evaluate_inventory_risk(one_missing, evaluated_at=_NOW)
    assert r_med.tier == RiskTier.MEDIUM
    assert r_med.missing_evidence_flags == ("UNVERIFIED_OWNER",)
    assert r_med.requires_manual_review is True
    assert r_med.controls.online_sampling_pct == 20

    two_missing = _make_asset(owner="", provider="unknown")
    assert two_missing.provider == "UNKNOWN"
    r_high = evaluate_inventory_risk(two_missing, evaluated_at=_NOW)
    assert r_high.tier == RiskTier.HIGH_CRITICAL
    assert set(r_high.missing_evidence_flags) == {"UNVERIFIED_OWNER", "UNVERIFIED_PROVIDER"}
    assert r_high.controls.fallback_policy == "NO_UNAPPROVED_MODEL_DOWNGRADE"
    assert r_high.controls.online_sampling_pct == 50


def test_import_validation_handles_duplicates_malformed_and_non_synthetic_claims() -> None:
    """Batch import rejects malformed/non-synthetic/live-connector rows while accepting valid synthetic rows."""
    repo = InMemoryInventoryRepository()
    registry = InMemoryAgentRegistry.with_p0_seed()
    service = InventoryService(inventory_store=repo, registry=registry)

    batch: list[dict[str, Any]] = [
        {
            "asset_id": "inv_imp_01",
            "display_name": "Valid Finance Triage Agent",
            "owner": "fin-team",
            "purpose": "Classify synthetic invoice categories",
            "domain": "finance",
            "business_criticality": "STANDARD",
            "provider": "gemini",
            "model_name": "gemini-2.5-flash",
            "framework": "langgraph",
            "tools_capabilities": ["invoice.read"],
            "data_sources": ["synthetic_invoices"],
            "data_sensitivity": "INTERNAL",
            "permissions": "READ_ONLY",
            "environment": "staging",
            "deployment_status": "STAGING",
            "external_exposure": "INTERNAL_ONLY",
            "side_effect_impact": "NONE",
            "discovery_source": "SYNTHETIC_BATCH_UPLOAD",
            "is_synthetic": True,
        },
        # Duplicate inside same batch
        {
            "asset_id": "inv_imp_01",
            "display_name": "Duplicate Asset ID",
            "purpose": "Duplicate test",
            "domain": "finance",
        },
        # Non-synthetic rejected
        {
            "asset_id": "inv_imp_live",
            "display_name": "Rejected Live Agent",
            "purpose": "Claimed live agent",
            "domain": "finance",
            "is_synthetic": False,
        },
        # Live discovery claim rejected
        {
            "asset_id": "inv_imp_conn",
            "display_name": "Rejected Discovery Source",
            "purpose": "Fake connector claim",
            "domain": "hr",
            "discovery_source": "live_connector",
            "is_synthetic": True,
        },
        # Bad enum rejected
        {
            "asset_id": "inv_imp_bad_enum",
            "display_name": "Bad Criticality",
            "purpose": "Malformed row",
            "domain": "hr",
            "business_criticality": "SUPER_OMEGA",
            "is_synthetic": True,
        },
        # Pre-onboarded state rejected on import
        {
            "asset_id": "inv_imp_active",
            "display_name": "Bypass Onboarding",
            "purpose": "Tries to skip assessment gate",
            "domain": "finance",
            "lifecycle_state": "ACTIVE",
            "is_synthetic": True,
        },
    ]

    result = service.import_synthetic_assets(
        principal=_OPERATOR,
        rows=batch,
        correlation_id="corr_imp_01",
        now=_NOW,
    )
    assert result.total_submitted == 6
    assert result.accepted_count == 1
    assert result.skipped_duplicate_count == 0
    assert result.rejected_count == 5
    assert [err.row_index for err in result.rejected_rows] == [1, 2, 3, 4, 5]

    # Idempotent re-import of identical row is skipped cleanly
    replay = service.import_synthetic_assets(
        principal=_OPERATOR,
        rows=[batch[0]],
        correlation_id="corr_imp_02",
        now=_NOW,
    )
    assert replay.accepted_count == 0
    assert replay.skipped_duplicate_count == 1
    assert replay.rejected_count == 0


def test_inventory_access_control_and_onboarding_evidence_gate() -> None:
    """Requesters cannot read inventory; unassessed/unknown-metadata assets cannot become ACTIVE."""
    repo = InMemoryInventoryRepository.with_synthetic_seed(total_assets=20)
    registry = InMemoryAgentRegistry.with_p0_seed()
    service = InventoryService(inventory_store=repo, registry=registry)

    with pytest.raises(DomainViolationError) as req_exc:
        service.list_assets(principal=_REQUESTER)
    assert req_exc.value.code == ErrorCode.FORBIDDEN

    assets, total = service.list_assets(principal=_APPROVER, limit=10, offset=0)
    assert total == 20
    assert len(assets) == 10

    with pytest.raises(DomainViolationError) as mut_exc:
        service.reassess_asset(
            principal=_APPROVER,
            asset_id="inv_fin_high_impact_controller",
            reason="Unauthorized approver mutation",
            correlation_id="corr_unauth",
        )
    assert mut_exc.value.code == ErrorCode.FORBIDDEN

    # Asset with unknown metadata (#13 in synthetic seed) fails missing-evidence check on onboarding
    unknown_asset = service.transition_asset_lifecycle(
        principal=_OPERATOR,
        asset_id="inv_fleet_0013",
        target_state=InventoryLifecycleState.ASSESSED,
        reason="Assess incomplete record",
        correlation_id="corr_assess_13",
        now=_NOW,
    )
    assert unknown_asset.risk_assessment is not None
    assert unknown_asset.risk_assessment.missing_evidence_flags

    with pytest.raises(DomainViolationError) as onboard_exc:
        service.transition_asset_lifecycle(
            principal=_OPERATOR,
            asset_id="inv_fleet_0013",
            target_state=InventoryLifecycleState.ONBOARDED,
            reason="Attempt unsafe onboarding with unknown metadata",
            runtime_profile_id="expense_assistant",
            correlation_id="corr_onboard_13",
            now=_NOW,
        )
    assert onboard_exc.value.code == ErrorCode.CONFLICT

    # Even with complete metadata, linking a non-existent GAR profile fails closed
    with pytest.raises(DomainViolationError) as bad_prof_exc:
        service.transition_asset_lifecycle(
            principal=_OPERATOR,
            asset_id="inv_fin_high_impact_controller",
            target_state=InventoryLifecycleState.ONBOARDED,
            reason="Attempt binding unknown profile",
            runtime_profile_id="nonexistent_profile",
            correlation_id="corr_onboard_bad_prof",
            now=_NOW,
        )
    assert bad_prof_exc.value.code == ErrorCode.CONFLICT


def test_stage02_risk_score_bands_guardrail_posture_staleness_and_import_manipulation() -> None:
    """Verify exact tier score bands (0..2 LOW, 3..6 MED, >=7 HIGH), posture staleness, & import isolation."""
    # Exact boundary scores without severity triggers: score 2 -> LOW, score 3 -> MEDIUM, score 6 -> MEDIUM, score 7 -> HIGH_CRITICAL
    low_2 = _make_asset(
        criticality=BusinessCriticality.STANDARD,  # +1
        sensitivity=DataSensitivity.INTERNAL,  # +1
        permissions=PermissionBreadth.READ_ONLY,  # +0
        exposure=ExternalExposure.INTERNAL_ONLY,  # +0
        impact=SideEffectImpact.NONE,  # +0
    )
    assert evaluate_inventory_risk(low_2, evaluated_at=_NOW).score == 2
    assert evaluate_inventory_risk(low_2, evaluated_at=_NOW).tier == RiskTier.LOW

    med_3 = _make_asset(
        criticality=BusinessCriticality.STANDARD,  # +1
        sensitivity=DataSensitivity.CONFIDENTIAL,  # +2
        permissions=PermissionBreadth.READ_ONLY,  # +0
        exposure=ExternalExposure.INTERNAL_ONLY,  # +0
        impact=SideEffectImpact.NONE,  # +0
    )
    assert evaluate_inventory_risk(med_3, evaluated_at=_NOW).score == 3
    assert evaluate_inventory_risk(med_3, evaluated_at=_NOW).tier == RiskTier.MEDIUM

    med_6 = _make_asset(
        criticality=BusinessCriticality.HIGH,  # +2
        sensitivity=DataSensitivity.CONFIDENTIAL,  # +2
        permissions=PermissionBreadth.SCOPED_WRITE,  # +1
        exposure=ExternalExposure.PARTNER,  # +1
        impact=SideEffectImpact.NONE,  # +0
    )
    assert evaluate_inventory_risk(med_6, evaluated_at=_NOW).score == 6
    assert evaluate_inventory_risk(med_6, evaluated_at=_NOW).tier == RiskTier.MEDIUM

    high_7 = _make_asset(
        criticality=BusinessCriticality.HIGH,  # +2
        sensitivity=DataSensitivity.CONFIDENTIAL,  # +2
        permissions=PermissionBreadth.PRIVILEGED_WRITE,  # +2
        exposure=ExternalExposure.PARTNER,  # +1
        impact=SideEffectImpact.NONE,  # +0
    )
    assert evaluate_inventory_risk(high_7, evaluated_at=_NOW).score == 7
    assert evaluate_inventory_risk(high_7, evaluated_at=_NOW).tier == RiskTier.HIGH_CRITICAL

    # Synthetic seeded fleet posture: GAR active assistant VERIFIED (synthetic), reader has NOT_APPLICABLE human_review,
    # un-onboarded high-impact controller is NOT_VERIFIED, and unknown asset #13 is UNKNOWN.
    catalog = {a.asset_id: a for a in build_synthetic_fleet_catalog(total_assets=20)}
    asst = catalog["inv_gar_expense_assistant"]
    assert asst.guardrail_posture is not None
    assert asst.guardrail_posture.posture_rule_version == POSTURE_RULE_VERSION
    assert asst.guardrail_posture.overall_status == GuardrailPostureStatus.VERIFIED
    assert asst.guardrail_posture.verification_provenance == "SYNTHETIC_GAR_SEED_VERIFIED"
    assert asst.guardrail_posture.is_synthetic is True
    assert asst.guardrail_posture.grants_runtime_permission is False
    assert {c.control_name for c in asst.guardrail_posture.controls} == set(GUARDRAIL_DIMENSIONS)

    reader = catalog["inv_gar_expense_reader"]
    assert reader.guardrail_posture is not None
    reader_controls = {c.control_name: c for c in reader.guardrail_posture.controls}
    assert reader_controls["human_review"].status == GuardrailPostureStatus.NOT_APPLICABLE

    unonboarded = catalog["inv_fin_high_impact_controller"]
    assert unonboarded.guardrail_posture is not None
    assert unonboarded.guardrail_posture.overall_status == GuardrailPostureStatus.NOT_VERIFIED
    assert unonboarded.guardrail_posture.assessed_at is None

    unknown_13 = catalog["inv_fleet_0013"]
    assert unknown_13.guardrail_posture is not None
    assert unknown_13.guardrail_posture.overall_status == GuardrailPostureStatus.UNKNOWN

    # Expired / stale posture (> 24h for HIGH_CRITICAL) forces STALE + STALE_GUARDRAIL_POSTURE & blocks onboarding
    stale_time = asst.last_seen_at + timedelta(hours=30)
    stale_risk, stale_posture = assess_inventory_asset(asst, evaluated_at=stale_time)
    assert stale_posture.overall_status == GuardrailPostureStatus.STALE
    assert stale_posture.is_stale is True
    assert "STALE_GUARDRAIL_POSTURE" in stale_risk.missing_evidence_flags
    assert stale_risk.requires_manual_review is True
    assert stale_risk.tier == RiskTier.HIGH_CRITICAL

    # Imported claim with manipulated risk_tier="LOW" and self-attested VERIFIED guardrail_posture is ignored safely
    repo = InMemoryInventoryRepository()
    registry = InMemoryAgentRegistry.with_p0_seed()
    service = InventoryService(inventory_store=repo, registry=registry)
    imp = service.import_synthetic_assets(
        principal=_OPERATOR,
        rows=[
            {
                "asset_id": "inv_manipulated_01",
                "display_name": "Manipulated External Bot",
                "owner": "ext-owner",
                "purpose": "Claims low risk and verified posture without GAR evidence",
                "domain": "finance",
                "business_criticality": "CRITICAL",
                "provider": "openai",
                "model_name": "gpt-4o",
                "framework": "langgraph",
                "data_sensitivity": "RESTRICTED",
                "permissions": "ADMIN",
                "external_exposure": "PUBLIC_FACING",
                "side_effect_impact": "FINANCIAL_OR_ACCESS",
                "risk_tier": "LOW",
                "guardrail_posture": {
                    "overall_status": "VERIFIED",
                    "prompt": "sk-live-secret-never-store",
                },
                "is_synthetic": True,
            }
        ],
        correlation_id="corr_manip_01",
        now=_NOW,
    )
    assert imp.accepted_count == 1
    imported, _ = service.get_asset_detail(principal=_OPERATOR, asset_id="inv_manipulated_01")
    assert imported.risk_assessment is not None and imported.risk_assessment.tier == RiskTier.HIGH_CRITICAL
    assert imported.guardrail_posture is not None
    assert imported.guardrail_posture.overall_status == GuardrailPostureStatus.NOT_VERIFIED
    assert imported.guardrail_posture.verification_provenance == "IMPORT_DECLARATION_UNVERIFIED"
    assert imported.provenance["caller_risk_claim_ignored"] is True
    assert "sk-live-secret" not in str(imported.provenance)


def test_stage02_verified_posture_and_low_risk_tier_cannot_authorize_tool_execution() -> None:
    """Verified guardrail posture or LOW risk tier must NEVER bypass AGENT_REGISTRY or OPA PEP."""
    from app.agents import RunOrchestrator, ScriptedModelAdapter
    from app.application.run_service import RunApplicationService
    from app.policy.executor import ActionExecutor, AuthorizationSealAuthority
    from app.policy.pep import PolicyEnforcementPoint
    from app.registry import build_temporary_seed_profiles
    from app.tools import InMemoryExpenseStore, SyntheticExpenseToolAdapter, default_seed_claims
    from tests.unit.test_phase5_api_contracts import _InMemoryWorkflowStore

    class _NeverReachedPolicyPort:
        def evaluate(self, *, action_id: str, input_digest: str, policy_input: Any) -> Any:
            raise AssertionError(
                f"OPA must be skipped on unregistered capability; posture/tier cannot authorize ({action_id}, {input_digest})."
            )

    catalog = {a.asset_id: a for a in build_synthetic_fleet_catalog(total_assets=10)}
    verified_reader = catalog["inv_gar_expense_reader"]
    assert verified_reader.risk_assessment is not None
    assert verified_reader.risk_assessment.tier == RiskTier.LOW
    assert verified_reader.guardrail_posture is not None
    assert verified_reader.guardrail_posture.overall_status == GuardrailPostureStatus.VERIFIED
    assert verified_reader.guardrail_posture.grants_runtime_permission is False

    store = _InMemoryWorkflowStore()
    store.upsert_principal(_REQUESTER)
    registry = InMemoryAgentRegistry(build_temporary_seed_profiles())
    exp_store = InMemoryExpenseStore(default_seed_claims())
    authority = AuthorizationSealAuthority()
    pep = PolicyEnforcementPoint(
        policy_client=_NeverReachedPolicyPort(),
        authority=authority,
        build_version="0.10.0-st02",
        persistence=store,
    )
    expense_adapter = SyntheticExpenseToolAdapter(store=exp_store)
    executor = ActionExecutor(
        adapters={
            "expense.read_claims": expense_adapter,
            "expense.submit_claim": expense_adapter,
        },
        persistence=store,
        authority=authority,
        build_version="0.10.0-st02",
    )
    adapter = ScriptedModelAdapter(
        default_turns=(
            ModelTurnResult(
                proposals=(
                    ModelProposalCandidate(
                        tool="expense.submit_claim",
                        target={"claim_id": "claim_demo_001", "owner_id": "emp_101"},
                        arguments={"amount_minor": 45000, "currency": "INR"},
                    ),
                )
            ),
        )
    )
    run_svc = RunApplicationService(registry=registry, store=store, build_version="0.10.0-st02")
    run, _ = run_svc.create_run(
        principal=_REQUESTER,
        agent_profile_id="expense_reader",
        task_summary="Attempt unauthorized claim submit from VERIFIED/LOW reader profile",
        correlation_id="corr_st02_authz",
        idempotency_key="idem_st02_authz",
        now=_NOW,
    )
    orch = RunOrchestrator(
        registry=registry,
        store=store,
        model_adapter=adapter,
        pep=pep,
        executor=executor,
        build_version="0.10.0-st02",
    )
    res = orch.execute_run(run_id=run.run_id, principal=_REQUESTER, now=_NOW)
    assert res.run.state.value == "DENIED"
    decisions = list(store.decisions.values())
    assert len(decisions) == 1
    assert decisions[0].source == DecisionSource.AGENT_REGISTRY
    assert decisions[0].decision == DecisionOutcome.DENY
    assert decisions[0].reason_code == ErrorCode.CAPABILITY_NOT_REGISTERED.value
    assert not store.executions
