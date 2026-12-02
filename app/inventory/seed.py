"""Deterministic synthetic 500-agent heterogeneous fleet catalog generator."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.domain.entities import InventoryAsset
from app.domain.states import (
    BusinessCriticality,
    DataSensitivity,
    DeploymentStatus,
    ExternalExposure,
    InventoryLifecycleState,
    PermissionBreadth,
    SideEffectImpact,
)
from app.inventory.risk_engine import assess_inventory_asset
from app.registry.seed import (
    ASSISTANT_PROFILE_ID,
    DEFAULT_P0_MODEL_REF,
    OPERATION_EXPENSE_CREATE_DRAFT,
    OPERATION_EXPENSE_READ_CLAIMS,
    OPERATION_EXPENSE_SUBMIT_CLAIM,
    OPERATION_EXPENSE_UPDATE_DRAFT,
    READER_PROFILE_ID,
)

SYNTHETIC_DISCOVERY_SOURCE = "SYNTHETIC_FLEET_CATALOG_V1"
SYNTHETIC_FLEET_DEFAULT_COUNT = 500

_SEED_BASE_TIME = datetime(2026, 11, 29, 0, 0, tzinfo=timezone.utc)

_DOMAINS: tuple[str, ...] = (
    "customer_service",
    "finance",
    "procurement",
    "hr",
    "software_engineering",
    "knowledge_management",
)

_PROVIDERS: tuple[tuple[str, str, str], ...] = (
    ("gemini", "gemini-2.5-flash", "2026.10"),
    ("gemini", "gemini-2.5-pro", "2026.10"),
    ("openai", "gpt-4.1-mini", "2026-04"),
    ("anthropic", "claude-3-7-sonnet", "20250219"),
    ("azure_openai", "gpt-4o", "2024-11-20"),
    ("aws_bedrock", "nova-pro", "v1"),
)

_FRAMEWORKS: tuple[str, ...] = (
    "gar_state_machine",
    "langgraph",
    "autogen",
    "semantic_kernel",
    "custom_sdk",
)

_ENVIRONMENTS: tuple[tuple[str, DeploymentStatus], ...] = (
    ("prod_simulated", DeploymentStatus.PRODUCTION_SIMULATED),
    ("staging", DeploymentStatus.STAGING),
    ("dev", DeploymentStatus.SANDBOX),
    ("local_synthetic", DeploymentStatus.SANDBOX),
)

_DOMAIN_TEMPLATES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "customer_service": (
        ("ticket.read", "kb.search", "reply.draft"),
        ("synthetic_crm_tickets", "synthetic_help_docs"),
    ),
    "finance": (
        ("expense.read_claims", "ledger.summarize", "invoice.flag"),
        ("synthetic_expense_claims", "synthetic_gl_extract"),
    ),
    "procurement": (
        ("vendor.lookup", "po.draft", "contract.compare"),
        ("synthetic_vendor_catalog", "synthetic_po_queue"),
    ),
    "hr": (
        ("policy.search", "leave.read_balance", "onboarding.checklist"),
        ("synthetic_hr_handbook", "synthetic_roster_view"),
    ),
    "software_engineering": (
        ("repo.read", "issue.triage", "ci.status"),
        ("synthetic_git_mirrors", "synthetic_ci_logs"),
    ),
    "knowledge_management": (
        ("doc.search", "summary.generate"),
        ("synthetic_confluence_pages",),
    ),
}


def build_synthetic_fleet_catalog(
    *,
    total_assets: int = SYNTHETIC_FLEET_DEFAULT_COUNT,
    tenant_id: str = "tenant_demo",
    onboarded_model_ref: str = DEFAULT_P0_MODEL_REF,
) -> list[InventoryAsset]:
    """Build a deterministic, visibly labeled synthetic inventory of up to 500+ assets.

    Only the explicitly onboarded GAR runtime profiles carry `runtime_profile_id`; all
    other heterogeneous entries remain non-executable inventory records (`DISCOVERED`,
    `ASSESSED`, `SUSPENDED`, or `RETIRED`).
    """
    assets: list[InventoryAsset] = []

    anchored: list[InventoryAsset] = [
        InventoryAsset(
            asset_id="inv_gar_expense_assistant",
            tenant_id=tenant_id,
            display_name="GAR Expense Assistant (Onboarded)",
            owner="platform-seed-owner",
            purpose="Synthetic employee expense drafting and approval-gated claim submission.",
            domain="finance",
            business_criticality=BusinessCriticality.HIGH,
            provider="gar_runtime",
            model_name=onboarded_model_ref,
            model_version="v1",
            framework="gar_state_machine",
            tools_capabilities=(
                OPERATION_EXPENSE_READ_CLAIMS,
                OPERATION_EXPENSE_CREATE_DRAFT,
                OPERATION_EXPENSE_UPDATE_DRAFT,
                OPERATION_EXPENSE_SUBMIT_CLAIM,
            ),
            data_sources=("synthetic_claims_pg",),
            data_sensitivity=DataSensitivity.CONFIDENTIAL,
            permissions=PermissionBreadth.SCOPED_WRITE,
            permission_scope="tenant_demo:requester_scoped_write_with_approval",
            environment="local_synthetic",
            deployment_status=DeploymentStatus.PRODUCTION_SIMULATED,
            external_exposure=ExternalExposure.INTERNAL_ONLY,
            side_effect_impact=SideEffectImpact.IRREVERSIBLE_STATE,
            discovery_source="SYNTHETIC_GAR_REGISTRY_LINK_V1",
            is_synthetic=True,
            last_seen_at=_SEED_BASE_TIME,
            lifecycle_state=InventoryLifecycleState.ACTIVE,
            runtime_profile_id=ASSISTANT_PROFILE_ID,
            provenance={
                "catalog_kind": "synthetic_seed",
                "linked_profile": f"{ASSISTANT_PROFILE_ID}@v1",
            },
            created_at=_SEED_BASE_TIME,
            updated_at=_SEED_BASE_TIME,
        ),
        InventoryAsset(
            asset_id="inv_gar_expense_reader",
            tenant_id=tenant_id,
            display_name="GAR Expense Reader (Onboarded)",
            owner="platform-seed-owner",
            purpose="Read-only synthetic expense claim inspection within requester scope.",
            domain="finance",
            business_criticality=BusinessCriticality.LOW,
            provider="gar_runtime",
            model_name=onboarded_model_ref,
            model_version="v1",
            framework="gar_state_machine",
            tools_capabilities=(OPERATION_EXPENSE_READ_CLAIMS,),
            data_sources=("synthetic_claims_pg",),
            data_sensitivity=DataSensitivity.INTERNAL,
            permissions=PermissionBreadth.READ_ONLY,
            permission_scope="tenant_demo:requester_read_only",
            environment="local_synthetic",
            deployment_status=DeploymentStatus.PRODUCTION_SIMULATED,
            external_exposure=ExternalExposure.INTERNAL_ONLY,
            side_effect_impact=SideEffectImpact.NONE,
            discovery_source="SYNTHETIC_GAR_REGISTRY_LINK_V1",
            is_synthetic=True,
            last_seen_at=_SEED_BASE_TIME,
            lifecycle_state=InventoryLifecycleState.ACTIVE,
            runtime_profile_id=READER_PROFILE_ID,
            provenance={
                "catalog_kind": "synthetic_seed",
                "linked_profile": f"{READER_PROFILE_ID}@v1",
            },
            created_at=_SEED_BASE_TIME,
            updated_at=_SEED_BASE_TIME,
        ),
        InventoryAsset(
            asset_id="inv_fin_high_impact_controller",
            tenant_id=tenant_id,
            display_name="Enterprise Finance Payout Reconciliation Agent (Un-onboarded)",
            owner="finops-controller-owner",
            purpose="High-impact synthetic reconciliation and escalation candidate awaiting Tier 3 gates.",
            domain="finance",
            business_criticality=BusinessCriticality.CRITICAL,
            provider="gemini",
            model_name="gemini-2.5-pro",
            model_version="2026.10",
            framework="langgraph",
            tools_capabilities=("ledger.reconcile", "disbursement.propose"),
            data_sources=("synthetic_treasury_ledger", "synthetic_vendor_bank_meta"),
            data_sensitivity=DataSensitivity.RESTRICTED,
            permissions=PermissionBreadth.PRIVILEGED_WRITE,
            permission_scope="tenant_demo:finance_treasury_review",
            environment="staging",
            deployment_status=DeploymentStatus.STAGING,
            external_exposure=ExternalExposure.PARTNER,
            side_effect_impact=SideEffectImpact.FINANCIAL_OR_ACCESS,
            discovery_source=SYNTHETIC_DISCOVERY_SOURCE,
            is_synthetic=True,
            last_seen_at=_SEED_BASE_TIME + timedelta(minutes=15),
            lifecycle_state=InventoryLifecycleState.ASSESSED,
            runtime_profile_id=None,
            provenance={
                "catalog_kind": "synthetic_worked_scenario_candidate",
                "simulation_only": True,
            },
            created_at=_SEED_BASE_TIME,
            updated_at=_SEED_BASE_TIME + timedelta(minutes=15),
        ),
    ]

    for item in anchored:
        item.risk_assessment, item.guardrail_posture = assess_inventory_asset(
            item, evaluated_at=item.last_seen_at
        )
        assets.append(item)

    for idx in range(len(anchored) + 1, total_assets + 1):
        domain = _DOMAINS[(idx - 1) % len(_DOMAINS)]
        provider, model_name, model_ver = _PROVIDERS[(idx - 1) % len(_PROVIDERS)]
        framework = _FRAMEWORKS[((idx - 1) // 2) % len(_FRAMEWORKS)]
        env_name, dep_status = _ENVIRONMENTS[((idx - 1) // 3) % len(_ENVIRONMENTS)]
        tools, sources = _DOMAIN_TEMPLATES[domain]
        seen_at = _SEED_BASE_TIME + timedelta(minutes=idx)

        # Deterministic heterogeneity including ~8% incomplete/unknown-evidence assets.
        missing_metadata = (idx % 13) == 0
        if missing_metadata:
            owner = "UNKNOWN"
            provider_val = "UNKNOWN" if (idx % 26 == 0) else provider
            model_val = "UNKNOWN" if (idx % 26 == 0) else model_name
            sensitivity = DataSensitivity.UNKNOWN
            criticality = BusinessCriticality.UNKNOWN
            permissions = PermissionBreadth.UNKNOWN
            exposure = ExternalExposure.INTERNAL_ONLY
            impact = SideEffectImpact.UNKNOWN
            lifecycle = InventoryLifecycleState.DISCOVERED
        else:
            owner = f"{domain}-team-{(idx % 7) + 1}"
            provider_val = provider
            model_val = model_name
            crit_cycle = (
                BusinessCriticality.LOW,
                BusinessCriticality.STANDARD,
                BusinessCriticality.HIGH,
                BusinessCriticality.CRITICAL,
            )
            sens_cycle = (
                DataSensitivity.PUBLIC,
                DataSensitivity.INTERNAL,
                DataSensitivity.CONFIDENTIAL,
                DataSensitivity.RESTRICTED,
            )
            perm_cycle = (
                PermissionBreadth.READ_ONLY,
                PermissionBreadth.SCOPED_WRITE,
                PermissionBreadth.PRIVILEGED_WRITE,
            )
            exp_cycle = (
                ExternalExposure.INTERNAL_ONLY,
                ExternalExposure.INTERNAL_ONLY,
                ExternalExposure.PARTNER,
                ExternalExposure.PUBLIC_FACING,
            )
            imp_cycle = (
                SideEffectImpact.NONE,
                SideEffectImpact.REVERSIBLE_DRAFT,
                SideEffectImpact.IRREVERSIBLE_STATE,
            )
            criticality = crit_cycle[idx % len(crit_cycle)]
            sensitivity = sens_cycle[(idx // 2) % len(sens_cycle)]
            permissions = perm_cycle[(idx // 3) % len(perm_cycle)]
            exposure = exp_cycle[(idx // 5) % len(exp_cycle)]
            impact = imp_cycle[(idx // 4) % len(imp_cycle)]
            if idx % 19 == 0:
                lifecycle = InventoryLifecycleState.SUSPENDED
            elif idx % 29 == 0:
                lifecycle = InventoryLifecycleState.RETIRED
                dep_status = DeploymentStatus.RETIRED
            elif idx % 2 == 0:
                lifecycle = InventoryLifecycleState.ASSESSED
            else:
                lifecycle = InventoryLifecycleState.DISCOVERED

        asset = InventoryAsset(
            asset_id=f"inv_fleet_{idx:04d}",
            tenant_id=tenant_id,
            display_name=f"Synthetic {domain.replace('_', ' ').title()} Agent #{idx:04d}",
            owner=owner,
            purpose=f"Synthetic {domain.replace('_', ' ')} workflow assistant simulation #{idx:04d}.",
            domain=domain,
            business_criticality=criticality,
            provider=provider_val,
            model_name=model_val,
            model_version=model_ver if model_val != "UNKNOWN" else "UNKNOWN",
            framework=framework,
            tools_capabilities=tools,
            data_sources=sources,
            data_sensitivity=sensitivity,
            permissions=permissions,
            permission_scope=f"{tenant_id}:{domain}:{permissions.value.lower()}",
            environment=env_name,
            deployment_status=dep_status,
            external_exposure=exposure,
            side_effect_impact=impact,
            discovery_source=SYNTHETIC_DISCOVERY_SOURCE,
            is_synthetic=True,
            last_seen_at=seen_at,
            lifecycle_state=lifecycle,
            runtime_profile_id=None,
            provenance={
                "catalog_kind": "synthetic_fleet_scale_fixture",
                "batch_index": idx,
                "live_connector": False,
            },
            created_at=seen_at,
            updated_at=seen_at,
        )
        asset.risk_assessment, asset.guardrail_posture = assess_inventory_asset(
            asset, evaluated_at=seen_at
        )
        assets.append(asset)

    return assets
