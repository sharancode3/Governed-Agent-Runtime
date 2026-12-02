"""Phase 01 Fleet Inventory & Risk Tier application service and in-memory store."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from enum import Enum
from typing import Any, TypeVar
from uuid import uuid4

from app.configuration.settings import DEFAULT_BUILD_VERSION
from app.domain.entities import (
    AuditEvent,
    InventoryAsset,
    InventoryLifecycleEvent,
    PrincipalContext,
    canonical_sha256,
)
from app.domain.ports import AgentRegistryPort, InventoryStorePort, TelemetryPort
from app.domain.states import (
    BusinessCriticality,
    DataSensitivity,
    DeploymentStatus,
    DomainViolationError,
    ErrorCode,
    ExternalExposure,
    InventoryLifecycleState,
    PermissionBreadth,
    RiskTier,
    SideEffectImpact,
)
from app.inventory.risk_engine import assess_inventory_asset
from app.inventory.seed import SYNTHETIC_DISCOVERY_SOURCE, build_synthetic_fleet_catalog
from app.telemetry import redact_mapping, redact_text

_ALLOWED_READ_ROLES = frozenset({"operator", "approver"})
_FORBIDDEN_DISCOVERY_SOURCES = frozenset(
    {"live_connector", "prod_auto_discovery", "production_discovery"}
)
_MAX_IMPORT_BATCH_SIZE = 600


def _require_inventory_reader(principal: PrincipalContext) -> None:
    if not (principal.roles & _ALLOWED_READ_ROLES):
        raise DomainViolationError(
            ErrorCode.FORBIDDEN,
            "Operator or approver role is required to inspect the fleet inventory.",
        )


def _require_operator(principal: PrincipalContext) -> None:
    if "operator" not in principal.roles:
        raise DomainViolationError(
            ErrorCode.FORBIDDEN,
            "Operator role is required for fleet inventory mutations.",
        )


_EnumT = TypeVar("_EnumT", bound=Enum)


def _parse_enum(
    raw: object,
    enum_cls: type[_EnumT],
    field_name: str,
    default: _EnumT | None = None,
) -> _EnumT:
    if raw is None:
        if default is not None:
            return default
        raise DomainViolationError(ErrorCode.VALIDATION_ERROR, f"{field_name} is required.")
    if isinstance(raw, enum_cls):
        return raw
    if not isinstance(raw, str) or not raw.strip():
        raise DomainViolationError(
            ErrorCode.VALIDATION_ERROR,
            f"{field_name} must be a valid string for {enum_cls.__name__}.",
        )
    normalized = raw.strip().upper()
    try:
        return enum_cls(normalized)
    except ValueError as exc:
        raise DomainViolationError(
            ErrorCode.VALIDATION_ERROR,
            f"Unsupported value '{raw}' for {field_name}.",
        ) from exc


def _opt_str_or_unknown(raw: Mapping[str, Any], key: str) -> str:
    val = raw.get(key)
    return val if isinstance(val, str) else "UNKNOWN"


def _asset_fingerprint(asset: InventoryAsset) -> str:
    return canonical_sha256(
        {
            "asset_id": asset.asset_id,
            "tenant_id": asset.tenant_id,
            "display_name": asset.display_name,
            "owner": asset.owner,
            "purpose": asset.purpose,
            "domain": asset.domain,
            "business_criticality": asset.business_criticality.value,
            "provider": asset.provider,
            "model_name": asset.model_name,
            "model_version": asset.model_version,
            "framework": asset.framework,
            "tools_capabilities": list(asset.tools_capabilities),
            "data_sources": list(asset.data_sources),
            "data_sensitivity": asset.data_sensitivity.value,
            "permissions": asset.permissions.value,
            "permission_scope": asset.permission_scope,
            "environment": asset.environment,
            "deployment_status": asset.deployment_status.value,
            "external_exposure": asset.external_exposure.value,
            "side_effect_impact": asset.side_effect_impact.value,
            "discovery_source": asset.discovery_source,
            "lifecycle_state": asset.lifecycle_state.value,
            "runtime_profile_id": asset.runtime_profile_id,
        }
    )


@dataclass(frozen=True)
class ImportRowError:
    """Validation or conflict diagnostic for a rejected synthetic import row."""

    row_index: int
    asset_id: str | None
    code: str
    message: str


@dataclass(frozen=True)
class InventoryImportResult:
    """Reviewable batch result covering accepted, idempotent skipped, and rejected rows."""

    batch_id: str
    total_submitted: int
    accepted_count: int
    skipped_duplicate_count: int
    rejected_count: int
    rejected_rows: tuple[ImportRowError, ...]
    synthetic_only: bool = True


class InMemoryInventoryRepository:
    """In-memory InventoryStorePort implementation for unit and service testing."""

    def __init__(self) -> None:
        self._assets: dict[str, InventoryAsset] = {}
        self._events: dict[str, list[InventoryLifecycleEvent]] = {}

    @classmethod
    def with_synthetic_seed(cls, *, total_assets: int = 500) -> InMemoryInventoryRepository:
        repo = cls()
        repo.seed_inventory_assets(
            build_synthetic_fleet_catalog(total_assets=total_assets),
            actor_id="SYSTEM_SEED",
            correlation_id="seed_inventory_v1",
        )
        return repo

    def seed_inventory_assets(
        self,
        assets: list[InventoryAsset],
        *,
        actor_id: str,
        correlation_id: str,
    ) -> int:
        inserted = 0
        for asset in assets:
            if asset.asset_id in self._assets:
                continue
            self._assets[asset.asset_id] = asset
            self._events.setdefault(asset.asset_id, []).append(
                InventoryLifecycleEvent(
                    event_id=f"ive_{uuid4().hex[:16]}",
                    asset_id=asset.asset_id,
                    tenant_id=asset.tenant_id,
                    event_type="INVENTORY_SEEDED",
                    actor_id=actor_id,
                    timestamp=asset.last_seen_at,
                    correlation_id=correlation_id,
                    reason="Deterministic synthetic inventory catalog seed.",
                    details={
                        "lifecycle_state": asset.lifecycle_state.value,
                        "risk_tier": asset.risk_assessment.tier.value if asset.risk_assessment else None,
                    },
                )
            )
            inserted += 1
        return inserted

    def get_inventory_asset(self, asset_id: str) -> InventoryAsset | None:
        return self._assets.get(asset_id)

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
        items = [a for a in self._assets.values() if a.tenant_id == tenant_id]
        if lifecycle_state is not None:
            items = [a for a in items if a.lifecycle_state == lifecycle_state]
        if risk_tier is not None:
            items = [a for a in items if a.risk_assessment and a.risk_assessment.tier == risk_tier]
        if domain:
            d_norm = domain.strip().lower()
            items = [a for a in items if a.domain.lower() == d_norm]
        if provider:
            p_norm = provider.strip().lower()
            items = [a for a in items if a.provider.lower() == p_norm]
        if framework:
            f_norm = framework.strip().lower()
            items = [a for a in items if a.framework.lower() == f_norm]
        if environment:
            e_norm = environment.strip().lower()
            items = [a for a in items if a.environment.lower() == e_norm]
        if business_criticality is not None:
            items = [a for a in items if a.business_criticality == business_criticality]
        if requires_manual_review is not None:
            items = [
                a
                for a in items
                if a.risk_assessment is not None
                and a.risk_assessment.requires_manual_review == requires_manual_review
            ]
        if search and search.strip():
            needle = search.strip().lower()
            items = [
                a
                for a in items
                if needle in a.asset_id.lower()
                or needle in a.display_name.lower()
                or needle in a.owner.lower()
                or needle in a.purpose.lower()
            ]
        items.sort(key=lambda a: a.asset_id)
        total = len(items)
        return items[offset : offset + limit], total

    def summarize_inventory(self, *, tenant_id: str) -> dict[str, object]:
        items = [a for a in self._assets.values() if a.tenant_id == tenant_id]
        lifecycle_counts = Counter(a.lifecycle_state.value for a in items)
        tier_counts = Counter(a.risk_assessment.tier.value for a in items if a.risk_assessment)
        domain_counts = Counter(a.domain for a in items)
        provider_counts = Counter(a.provider for a in items)
        framework_counts = Counter(a.framework for a in items)
        posture_counts = Counter(
            a.guardrail_posture.overall_status.value if a.guardrail_posture else "UNKNOWN"
            for a in items
        )
        return {
            "tenant_id": tenant_id,
            "synthetic_only": True,
            "discovery_disclaimer": (
                "Deterministic synthetic catalog simulation; external inventory records remain "
                "non-executable unless explicitly onboarded as active GAR profiles."
            ),
            "total_assets": len(items),
            "onboarded_executable_count": sum(
                1 for a in items if a.is_executable_runtime_profile()
            ),
            "requires_manual_review_count": sum(
                1 for a in items if a.risk_assessment and a.risk_assessment.requires_manual_review
            ),
            "missing_evidence_count": sum(
                1
                for a in items
                if a.risk_assessment and len(a.risk_assessment.missing_evidence_flags) > 0
            ),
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
        self._assets[asset.asset_id] = asset
        self._events.setdefault(asset.asset_id, []).append(event)

    def list_inventory_events(self, asset_id: str) -> list[InventoryLifecycleEvent]:
        return list(self._events.get(asset_id, []))


class InventoryService:
    """Role-scoped service for synthetic fleet inventory, import validation, and risk tiers."""

    def __init__(
        self,
        *,
        inventory_store: InventoryStorePort,
        registry: AgentRegistryPort,
        build_version: str = DEFAULT_BUILD_VERSION,
        telemetry: TelemetryPort | None = None,
    ) -> None:
        self._store = inventory_store
        self._registry = registry
        self._build_version = build_version
        self._telemetry = telemetry

    def list_assets(
        self,
        *,
        principal: PrincipalContext,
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
        _require_inventory_reader(principal)
        return self._store.list_inventory_assets(
            tenant_id=principal.tenant_id,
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

    def get_summary(self, *, principal: PrincipalContext) -> dict[str, object]:
        _require_inventory_reader(principal)
        return self._store.summarize_inventory(tenant_id=principal.tenant_id)

    def get_asset_detail(
        self,
        *,
        principal: PrincipalContext,
        asset_id: str,
    ) -> tuple[InventoryAsset, list[InventoryLifecycleEvent]]:
        _require_inventory_reader(principal)
        asset = self._store.get_inventory_asset(asset_id.strip())
        if asset is None:
            raise DomainViolationError(
                ErrorCode.NOT_FOUND,
                f"Inventory asset '{asset_id}' was not found.",
            )
        if asset.tenant_id != principal.tenant_id:
            raise DomainViolationError(
                ErrorCode.FORBIDDEN,
                "Inventory asset belongs to another tenant scope.",
            )
        return asset, self._store.list_inventory_events(asset.asset_id)

    def import_synthetic_assets(
        self,
        *,
        principal: PrincipalContext,
        rows: Sequence[Mapping[str, Any]],
        correlation_id: str,
        now: datetime | None = None,
    ) -> InventoryImportResult:
        """Validate and import synthetic inventory records with partial-import reporting."""
        _require_operator(principal)
        if len(rows) > _MAX_IMPORT_BATCH_SIZE:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                f"Import batch exceeds maximum size ({_MAX_IMPORT_BATCH_SIZE}).",
            )
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        batch_id = f"imp_{uuid4().hex[:12]}"
        seen_in_batch: set[str] = set()
        accepted = 0
        skipped = 0
        rejected: list[ImportRowError] = []

        for idx, raw in enumerate(rows):
            raw_asset_id = raw.get("asset_id")
            asset_id_str = str(raw_asset_id).strip() if isinstance(raw_asset_id, str) else None
            try:
                asset = self._build_asset_from_raw(
                    raw=raw,
                    tenant_id=principal.tenant_id,
                    batch_id=batch_id,
                    utc_now=utc_now,
                )
            except DomainViolationError as exc:
                rejected.append(
                    ImportRowError(
                        row_index=idx,
                        asset_id=asset_id_str,
                        code=exc.code.value,
                        message=str(exc),
                    )
                )
                continue

            if asset.asset_id in seen_in_batch:
                rejected.append(
                    ImportRowError(
                        row_index=idx,
                        asset_id=asset.asset_id,
                        code=ErrorCode.CONFLICT.value,
                        message=f"Duplicate asset_id '{asset.asset_id}' inside import batch.",
                    )
                )
                continue
            seen_in_batch.add(asset.asset_id)

            existing = self._store.get_inventory_asset(asset.asset_id)
            if existing is not None:
                if existing.tenant_id != principal.tenant_id:
                    rejected.append(
                        ImportRowError(
                            row_index=idx,
                            asset_id=asset.asset_id,
                            code=ErrorCode.FORBIDDEN.value,
                            message="Asset ID belongs to another tenant scope.",
                        )
                    )
                    continue
                if _asset_fingerprint(existing) == _asset_fingerprint(asset):
                    skipped += 1
                    continue
                rejected.append(
                    ImportRowError(
                        row_index=idx,
                        asset_id=asset.asset_id,
                        code=ErrorCode.CONFLICT.value,
                        message=(
                            f"Inventory asset '{asset.asset_id}' already exists with different attributes."
                        ),
                    )
                )
                continue

            evt = InventoryLifecycleEvent(
                event_id=f"ive_{uuid4().hex[:16]}",
                asset_id=asset.asset_id,
                tenant_id=principal.tenant_id,
                event_type="INVENTORY_IMPORTED",
                actor_id=principal.principal_id,
                timestamp=utc_now,
                correlation_id=correlation_id,
                reason=f"Synthetic batch import ({batch_id}).",
                details={
                    "batch_id": batch_id,
                    "lifecycle_state": asset.lifecycle_state.value,
                    "risk_tier": asset.risk_assessment.tier.value if asset.risk_assessment else None,
                    "synthetic_only": True,
                },
            )
            self._store.upsert_inventory_asset(asset, event=evt)
            accepted += 1

        return InventoryImportResult(
            batch_id=batch_id,
            total_submitted=len(rows),
            accepted_count=accepted,
            skipped_duplicate_count=skipped,
            rejected_count=len(rejected),
            rejected_rows=tuple(rejected),
            synthetic_only=True,
        )

    def _build_asset_from_raw(
        self,
        *,
        raw: Mapping[str, Any],
        tenant_id: str,
        batch_id: str,
        utc_now: datetime,
    ) -> InventoryAsset:
        is_synthetic = raw.get("is_synthetic", True)
        if is_synthetic is not True:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Non-synthetic inventory imports are rejected; this prototype is synthetic-only.",
            )
        source_raw = str(raw.get("discovery_source") or SYNTHETIC_DISCOVERY_SOURCE).strip()
        if source_raw.lower() in _FORBIDDEN_DISCOVERY_SOURCES:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Live vendor discovery sources are not supported in this prototype.",
            )
        lifecycle_raw = raw.get("lifecycle_state", InventoryLifecycleState.DISCOVERED.value)
        lifecycle = _parse_enum(lifecycle_raw, InventoryLifecycleState, "lifecycle_state")
        if lifecycle in {InventoryLifecycleState.ONBOARDED, InventoryLifecycleState.ACTIVE}:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "Imported assets must start in DISCOVERED/ASSESSED/SUSPENDED/RETIRED and onboard separately.",
            )

        tools_raw = raw.get("tools_capabilities") or ()
        if not isinstance(tools_raw, (list, tuple)):
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "tools_capabilities must be a list of operation strings.",
            )
        sources_raw = raw.get("data_sources") or ()
        if not isinstance(sources_raw, (list, tuple)):
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "data_sources must be a list of strings.",
            )

        last_seen_raw = raw.get("last_seen_at")
        if last_seen_raw is None:
            last_seen = utc_now
        elif isinstance(last_seen_raw, datetime):
            last_seen = last_seen_raw
        elif isinstance(last_seen_raw, str):
            try:
                last_seen = datetime.fromisoformat(last_seen_raw.replace("Z", "+00:00"))
            except ValueError as exc:
                raise DomainViolationError(
                    ErrorCode.VALIDATION_ERROR,
                    "last_seen_at must be an ISO-8601 timestamp.",
                ) from exc
        else:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "last_seen_at must be an ISO-8601 string or datetime.",
            )

        provenance_meta: dict[str, Any] = {"batch_id": batch_id, "synthetic_import": True}
        if "risk_tier" in raw or "risk_assessment" in raw:
            provenance_meta["caller_risk_claim_ignored"] = True
        raw_posture = raw.get("guardrail_posture")
        if isinstance(raw_posture, Mapping):
            sanitized_posture = redact_mapping(raw_posture)
            provenance_meta["caller_posture_declaration_unverified"] = True
            declared = sanitized_posture.get("overall_status")
            if isinstance(declared, str):
                provenance_meta["declared_posture_status_ignored"] = redact_text(declared[:32])

        asset = InventoryAsset(
            asset_id=str(raw.get("asset_id") or ""),
            tenant_id=tenant_id,
            display_name=str(raw.get("display_name") or ""),
            owner=_opt_str_or_unknown(raw, "owner"),
            purpose=str(raw.get("purpose") or ""),
            domain=str(raw.get("domain") or ""),
            business_criticality=_parse_enum(
                raw.get("business_criticality"),
                BusinessCriticality,
                "business_criticality",
                default=BusinessCriticality.UNKNOWN,
            ),
            provider=_opt_str_or_unknown(raw, "provider"),
            model_name=_opt_str_or_unknown(raw, "model_name"),
            model_version=_opt_str_or_unknown(raw, "model_version"),
            framework=_opt_str_or_unknown(raw, "framework"),
            tools_capabilities=tuple(str(t) for t in tools_raw),
            data_sources=tuple(str(s) for s in sources_raw),
            data_sensitivity=_parse_enum(
                raw.get("data_sensitivity"),
                DataSensitivity,
                "data_sensitivity",
                default=DataSensitivity.UNKNOWN,
            ),
            permissions=_parse_enum(
                raw.get("permissions"),
                PermissionBreadth,
                "permissions",
                default=PermissionBreadth.UNKNOWN,
            ),
            permission_scope=_opt_str_or_unknown(raw, "permission_scope"),
            environment=_opt_str_or_unknown(raw, "environment"),
            deployment_status=_parse_enum(
                raw.get("deployment_status"),
                DeploymentStatus,
                "deployment_status",
                default=DeploymentStatus.UNKNOWN,
            ),
            external_exposure=_parse_enum(
                raw.get("external_exposure"),
                ExternalExposure,
                "external_exposure",
                default=ExternalExposure.UNKNOWN,
            ),
            side_effect_impact=_parse_enum(
                raw.get("side_effect_impact"),
                SideEffectImpact,
                "side_effect_impact",
                default=SideEffectImpact.UNKNOWN,
            ),
            discovery_source=source_raw,
            is_synthetic=True,
            last_seen_at=last_seen,
            lifecycle_state=lifecycle,
            runtime_profile_id=None,
            provenance=provenance_meta,
            created_at=utc_now,
            updated_at=utc_now,
        )
        asset.risk_assessment, asset.guardrail_posture = assess_inventory_asset(
            asset, evaluated_at=utc_now
        )
        return asset

    def reassess_asset(
        self,
        *,
        principal: PrincipalContext,
        asset_id: str,
        reason: str,
        correlation_id: str,
        now: datetime | None = None,
    ) -> InventoryAsset:
        """Re-compute deterministic 3-tier risk classification and record provenance."""
        _require_operator(principal)
        clean_reason = redact_text(reason.strip())
        if len(clean_reason) < 3:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "reason must explain the risk assessment trigger.",
            )
        asset, _ = self.get_asset_detail(principal=principal, asset_id=asset_id)
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        candidate = replace(asset)
        assessment, posture = assess_inventory_asset(candidate, evaluated_at=utc_now)
        updated = replace(
            candidate,
            risk_assessment=assessment,
            guardrail_posture=posture,
            updated_at=utc_now,
        )
        if updated.lifecycle_state == InventoryLifecycleState.DISCOVERED:
            updated.transition_to(InventoryLifecycleState.ASSESSED, now=utc_now)

        evt = InventoryLifecycleEvent(
            event_id=f"ive_{uuid4().hex[:16]}",
            asset_id=updated.asset_id,
            tenant_id=updated.tenant_id,
            event_type="INVENTORY_ASSESSED",
            actor_id=principal.principal_id,
            timestamp=utc_now,
            correlation_id=correlation_id,
            reason=clean_reason,
            details={
                "risk_tier": assessment.tier.value,
                "rule_version": assessment.rule_version,
                "score": assessment.score,
                "requires_manual_review": assessment.requires_manual_review,
            },
        )
        self._store.upsert_inventory_asset(updated, event=evt)
        self._emit_inventory_telemetry(
            asset=updated,
            event=evt,
            extra_details={"outcome": "SUCCEEDED"},
        )
        return updated

    def _emit_inventory_telemetry(
        self,
        *,
        asset: InventoryAsset,
        event: InventoryLifecycleEvent,
        extra_details: Mapping[str, Any] | None = None,
    ) -> None:
        if self._telemetry is None:
            return
        details: dict[str, Any] = {
            "tenant_id": asset.tenant_id,
            "asset_id": asset.asset_id,
            "agent_profile_id": asset.runtime_profile_id,
            "risk_tier": asset.risk_assessment.tier.value if asset.risk_assessment else None,
            "rule_version": (
                asset.risk_assessment.rule_version if asset.risk_assessment else None
            ),
            "discovery_source": asset.discovery_source,
            "lifecycle_state": asset.lifecycle_state.value,
        }
        details.update(event.details)
        if extra_details:
            details.update(extra_details)
        audit_evt = AuditEvent(
            event_id=event.event_id,
            run_id="__inventory__",
            action_id=None,
            event_type=event.event_type,
            actor_type="principal",
            actor_id=event.actor_id,
            timestamp=event.timestamp,
            correlation_id=event.correlation_id,
            build_version=self._build_version,
            registry_version=0,
            policy_version=None,
            details=details,
        )
        self._telemetry.record_event(audit_evt)

    def transition_asset_lifecycle(
        self,
        *,
        principal: PrincipalContext,
        asset_id: str,
        target_state: InventoryLifecycleState,
        reason: str,
        correlation_id: str,
        runtime_profile_id: str | None = None,
        now: datetime | None = None,
    ) -> InventoryAsset:
        """Apply validated inventory lifecycle transition, verifying profile onboarding."""
        _require_operator(principal)
        clean_reason = redact_text(reason.strip())
        if len(clean_reason) < 3:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "reason must explain the inventory lifecycle transition.",
            )
        asset, _ = self.get_asset_detail(principal=principal, asset_id=asset_id)
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)

        if target_state in {InventoryLifecycleState.ONBOARDED, InventoryLifecycleState.ACTIVE}:
            if (
                asset.risk_assessment is not None
                and asset.risk_assessment.missing_evidence_flags
            ):
                raise DomainViolationError(
                    ErrorCode.CONFLICT,
                    (
                        "Inventory asset cannot advance to ONBOARDED/ACTIVE while critical "
                        "metadata evidence is UNKNOWN: "
                        + ", ".join(asset.risk_assessment.missing_evidence_flags)
                    ),
                )
            candidate_profile_id = (
                runtime_profile_id.strip()
                if runtime_profile_id is not None and runtime_profile_id.strip()
                else asset.runtime_profile_id
            )
            if not candidate_profile_id:
                raise DomainViolationError(
                    ErrorCode.VALIDATION_ERROR,
                    f"Transitioning to {target_state.value} requires an existing agent_registry runtime_profile_id.",
                )
            registered = self._registry.get_profile(candidate_profile_id)
            if registered is None or not registered.enabled:
                raise DomainViolationError(
                    ErrorCode.CONFLICT,
                    f"Runtime profile '{candidate_profile_id}' is not an active, enabled GAR profile.",
                )
        else:
            candidate_profile_id = asset.runtime_profile_id

        updated = replace(asset)
        updated.transition_to(
            target_state,
            runtime_profile_id=candidate_profile_id,
            now=utc_now,
        )
        updated.risk_assessment, updated.guardrail_posture = assess_inventory_asset(
            updated, evaluated_at=utc_now
        )

        evt = InventoryLifecycleEvent(
            event_id=f"ive_{uuid4().hex[:16]}",
            asset_id=updated.asset_id,
            tenant_id=updated.tenant_id,
            event_type="INVENTORY_LIFECYCLE_CHANGED",
            actor_id=principal.principal_id,
            timestamp=utc_now,
            correlation_id=correlation_id,
            reason=clean_reason,
            details={
                "from_state": asset.lifecycle_state.value,
                "to_state": updated.lifecycle_state.value,
                "runtime_profile_id": updated.runtime_profile_id,
                "risk_tier": (
                    updated.risk_assessment.tier.value if updated.risk_assessment else None
                ),
            },
        )
        self._store.upsert_inventory_asset(updated, event=evt)
        self._emit_inventory_telemetry(
            asset=updated,
            event=evt,
            extra_details={"outcome": "SUCCEEDED"},
        )
        return updated
