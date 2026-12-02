"""Phase 05 Usage, Versioned Pricing Catalog, Concurrent Budget Pools, Anomalies & Recommendations."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from threading import RLock
from typing import Any
from uuid import uuid4

from app.domain.entities import (
    AuditEvent,
    BudgetPool,
    BudgetReservation,
    CostAnomaly,
    OptimizationRecommendation,
    PricingCatalogEntry,
    PrincipalContext,
    UsageRecord,
)
from app.domain.ports import (
    ActionResolutionStorePort,
    AgentRegistryPort,
    CostAndCapacityStorePort,
    InventoryStorePort,
    TelemetryPort,
    WorkflowStorePort,
)
from app.domain.states import (
    CostAnomalyType,
    CostStatus,
    DomainViolationError,
    ErrorCode,
    RecommendationCategory,
    RecommendationStatus,
    RiskTier,
    TelemetryOutcomeCategory,
    UsageMeasurementSource,
)
from app.telemetry import redact_text

PRICE_CATALOG_DEFAULT_VERSION = "price-ref-v1"
COST_DETECTION_RULE_VERSION = "gar-cost-detect-v1.0"


def _require_operator(principal: PrincipalContext) -> None:
    if not (principal.roles & {"operator", "approver"}):
        raise DomainViolationError(
            ErrorCode.FORBIDDEN,
            "Cost and capacity operations require operator or approver role.",
        )


def _require_operator_mutation(principal: PrincipalContext) -> None:
    if "operator" not in principal.roles:
        raise DomainViolationError(
            ErrorCode.FORBIDDEN,
            "Pricing, budget, and capacity mutations require operator role.",
        )


def build_synthetic_pricing_catalog(now: datetime | None = None) -> list[PricingCatalogEntry]:
    """Explicitly labeled synthetic benchmark rate card; scripted/unknown models remain unpriced."""
    utc_now = (now or datetime(2026, 1, 1, tzinfo=timezone.utc)).astimezone(timezone.utc)
    provenance_note = (
        "Synthetic reference benchmark rate card (USD per 1M tokens) for prototype estimation only; "
        "not live vendor billing. Scripted or unlisted models intentionally remain unpriced (null)."
    )
    return [
        PricingCatalogEntry(
            price_id="prc_gemini_flash_v1",
            price_version=PRICE_CATALOG_DEFAULT_VERSION,
            provider="gemini",
            model_ref="gemini-2.5-flash",
            currency="USD",
            unit="PER_1M_TOKENS",
            input_rate_per_1m_usd=0.30,
            output_rate_per_1m_usd=2.50,
            effective_from=utc_now,
            effective_to=None,
            source="synthetic_benchmark_rate_card",
            provenance=provenance_note,
            is_active=True,
            created_by="system_seed",
            created_at=utc_now,
        ),
        PricingCatalogEntry(
            price_id="prc_gemini_pro_v1",
            price_version=PRICE_CATALOG_DEFAULT_VERSION,
            provider="gemini",
            model_ref="gemini-2.5-pro",
            currency="USD",
            unit="PER_1M_TOKENS",
            input_rate_per_1m_usd=1.25,
            output_rate_per_1m_usd=10.00,
            effective_from=utc_now,
            effective_to=None,
            source="synthetic_benchmark_rate_card",
            provenance=provenance_note,
            is_active=True,
            created_by="system_seed",
            created_at=utc_now,
        ),
    ]


def infer_provider_from_model_ref(model_ref: str, explicit_provider: str | None = None) -> str:
    """Resolve provider name conservatively without guessing unlisted external vendors."""
    if explicit_provider and explicit_provider.strip():
        return explicit_provider.strip().lower()
    clean = model_ref.strip().lower()
    if clean.startswith("gemini"):
        return "gemini"
    if clean.startswith(("qwen", "gemma")):
        return "ollama"
    if clean.startswith("scripted"):
        return "scripted"
    return "unknown"


def compute_usage_cost(
    *,
    input_tokens: int | None,
    output_tokens: int | None,
    pricing_entry: PricingCatalogEntry | None,
    provider_reported_cost_usd: float | None = None,
) -> tuple[str | None, str | None, float | None, float | None, str, str]:
    """Compute cost strictly when inputs + matching pinned price exist; unknown stays None."""
    if provider_reported_cost_usd is not None and provider_reported_cost_usd >= 0.0:
        return (
            pricing_entry.price_version if pricing_entry is not None else "provider_supplied",
            pricing_entry.currency if pricing_entry is not None else "USD",
            round(float(provider_reported_cost_usd), 8),
            None,
            CostStatus.PROVIDER_REPORTED.value,
            "PROVIDER_SUPPLIED_COST",
        )

    if input_tokens is None or output_tokens is None:
        return (
            pricing_entry.price_version if pricing_entry is not None else None,
            pricing_entry.currency if pricing_entry is not None else None,
            None,
            None,
            CostStatus.UNKNOWN.value,
            "MISSING_TOKEN_USAGE",
        )

    if pricing_entry is None:
        return (
            None,
            None,
            None,
            None,
            CostStatus.UNKNOWN.value,
            "MISSING_PRICING_RULE",
        )

    est = (input_tokens / 1_000_000.0) * pricing_entry.input_rate_per_1m_usd + (
        output_tokens / 1_000_000.0
    ) * pricing_entry.output_rate_per_1m_usd
    return (
        pricing_entry.price_version,
        pricing_entry.currency,
        None,
        round(est, 8),
        CostStatus.ESTIMATED_FROM_PRICE_CATALOG.value,
        f"COMPUTED_FROM_PRICE_VERSION:{pricing_entry.price_version}:{pricing_entry.source}",
    )


def summarize_usage_records(
    records: list[UsageRecord],
    *,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int, dict[str, Any]]:
    """Aggregate usage per (profile_id, profile_version) preserving missing vs estimated vs reported."""
    groups: dict[tuple[str, int], list[UsageRecord]] = defaultdict(list)
    for rec in records:
        groups[(rec.agent_profile_id, rec.agent_profile_version)].append(rec)

    sorted_keys = sorted(groups.keys(), key=lambda item: (item[0], item[1]))
    rows: list[dict[str, Any]] = []
    for pid, pver in sorted_keys:
        items = groups[(pid, pver)]
        run_ids = {r.run_id for r in items}
        total_calls = sum(r.request_count for r in items)

        prov_in = [
            r.input_tokens
            for r in items
            if r.measurement_source == UsageMeasurementSource.PROVIDER_REPORTED.value
            and r.input_tokens is not None
        ]
        prov_out = [
            r.output_tokens
            for r in items
            if r.measurement_source == UsageMeasurementSource.PROVIDER_REPORTED.value
            and r.output_tokens is not None
        ]
        est_in = [
            r.input_tokens
            for r in items
            if r.measurement_source == UsageMeasurementSource.TOKEN_ESTIMATE.value
            and r.input_tokens is not None
        ]
        est_out = [
            r.output_tokens
            for r in items
            if r.measurement_source == UsageMeasurementSource.TOKEN_ESTIMATE.value
            and r.output_tokens is not None
        ]
        unmeasured_calls = sum(
            r.request_count
            for r in items
            if r.input_tokens is None or r.output_tokens is None
        )

        prov_cost_vals = [
            r.provider_reported_cost_usd
            for r in items
            if r.provider_reported_cost_usd is not None
        ]
        est_cost_vals = [
            r.estimated_cost_usd
            for r in items
            if r.estimated_cost_usd is not None
        ]
        unknown_cost_calls = sum(
            r.request_count
            for r in items
            if r.cost_status == CostStatus.UNKNOWN.value
        )
        latencies = sorted(r.latency_ms for r in items if r.latency_ms is not None)
        median_lat: int | None = latencies[len(latencies) // 2] if latencies else None
        p95_lat: int | None = None
        if latencies:
            p95_idx = max(0, min(len(latencies) - 1, int(0.95 * (len(latencies) - 1))))
            p95_lat = latencies[p95_idx]

        measured_token_calls = max(0, total_calls - unmeasured_calls)
        priced_calls = max(0, total_calls - unknown_cost_calls)
        price_versions = sorted(
            {r.price_version for r in items if r.price_version is not None}
        )
        unknown_reasons = sorted(
            {
                r.cost_reason
                for r in items
                if r.cost_status == CostStatus.UNKNOWN.value
            }
        )
        rows.append(
            {
                "agent_profile_id": pid,
                "agent_profile_version": pver,
                "run_count": len(run_ids),
                "total_calls": total_calls,
                "measured_token_calls": measured_token_calls,
                "unmeasured_token_calls": unmeasured_calls,
                "token_coverage_ratio": round(measured_token_calls / total_calls, 4)
                if total_calls > 0
                else 0.0,
                "provider_reported_input_tokens": sum(prov_in) if prov_in else None,
                "provider_reported_output_tokens": sum(prov_out) if prov_out else None,
                "estimated_input_tokens": sum(est_in) if est_in else None,
                "estimated_output_tokens": sum(est_out) if est_out else None,
                "provider_reported_cost_calls": len(prov_cost_vals),
                "estimated_cost_calls": len(est_cost_vals),
                "unknown_cost_calls": unknown_cost_calls,
                "cost_coverage_ratio": round(priced_calls / total_calls, 4)
                if total_calls > 0
                else 0.0,
                "provider_reported_cost_usd": round(sum(prov_cost_vals), 8)
                if prov_cost_vals
                else None,
                "estimated_cost_usd": round(sum(est_cost_vals), 8)
                if est_cost_vals
                else None,
                "pinned_price_versions": price_versions,
                "unknown_cost_reasons": unknown_reasons,
                "measured_latency_calls": len(latencies),
                "median_latency_ms": median_lat,
                "p95_latency_ms": p95_lat,
            }
        )

    total_profiles = len(rows)
    sliced = rows[offset : offset + limit]
    total_calls_all = sum(r["total_calls"] for r in rows)
    total_unknown_cost = sum(r["unknown_cost_calls"] for r in rows)
    total_unmeasured_tok = sum(r["unmeasured_token_calls"] for r in rows)
    all_prov_cost = [
        float(r["provider_reported_cost_usd"])
        for r in rows
        if r["provider_reported_cost_usd"] is not None
    ]
    all_est_cost = [
        float(r["estimated_cost_usd"])
        for r in rows
        if r["estimated_cost_usd"] is not None
    ]
    disclosures = [
        "Provider-reported usage/cost is strictly separated from catalog-estimated cost and unmeasured/unpriced (null) calls.",
        "Unknown pricing or missing token counts remain null and never fabricate $0.00 cost or speculative savings.",
    ]
    if total_unknown_cost > 0:
        disclosures.append(
            f"{total_unknown_cost} of {total_calls_all} call(s) have UNKNOWN cost due to missing token usage or missing pricing rule."
        )
    if total_unmeasured_tok > 0:
        disclosures.append(
            f"{total_unmeasured_tok} of {total_calls_all} call(s) lack token telemetry from the model provider."
        )
    totals = {
        "total_runs": len({r.run_id for r in records}),
        "total_calls": total_calls_all,
        "provider_reported_cost_usd": round(sum(all_prov_cost), 8) if all_prov_cost else None,
        "estimated_cost_usd": round(sum(all_est_cost), 8) if all_est_cost else None,
        "unknown_cost_calls": total_unknown_cost,
        "unmeasured_token_calls": total_unmeasured_tok,
        "disclosures": disclosures,
    }
    return sliced, total_profiles, totals


class InMemoryCostAndCapacityRepository:
    """Thread-safe in-memory Phase 05 CostAndCapacityStorePort for fast unit tests."""

    def __init__(self, *, seed_pricing: bool = True) -> None:
        self._lock = RLock()
        self.pricing: dict[str, PricingCatalogEntry] = {}
        self.usage: list[UsageRecord] = []
        self.pools: dict[str, BudgetPool] = {}
        self.reservations: dict[str, BudgetReservation] = {}
        self.anomalies: list[CostAnomaly] = []
        self.recommendations: dict[str, OptimizationRecommendation] = {}
        if seed_pricing:
            for item in build_synthetic_pricing_catalog():
                self.pricing[item.price_id] = item

    def save_pricing_entry(self, entry: PricingCatalogEntry) -> PricingCatalogEntry:
        with self._lock:
            self.pricing[entry.price_id] = entry
            return entry

    def list_pricing_entries(
        self,
        *,
        provider: str | None = None,
        model_ref: str | None = None,
        active_only: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[PricingCatalogEntry], int]:
        with self._lock:
            items = list(self.pricing.values())
            if provider:
                p = provider.strip().lower()
                items = [i for i in items if i.provider.lower() == p]
            if model_ref:
                m = model_ref.strip()
                items = [i for i in items if i.model_ref == m]
            if active_only:
                items = [i for i in items if i.is_active]
            items.sort(key=lambda i: (i.effective_from, i.price_version, i.price_id), reverse=True)
            return items[offset : offset + limit], len(items)

    def resolve_matching_price(
        self,
        *,
        provider: str,
        model_ref: str,
        at_time: datetime,
        price_version: str | None = None,
    ) -> PricingCatalogEntry | None:
        with self._lock:
            candidates = [
                e
                for e in self.pricing.values()
                if e.provider.lower() == provider.strip().lower()
                and e.model_ref == model_ref.strip()
                and (price_version is None or e.price_version == price_version)
                and (price_version is not None or e.is_active)
                and e.effective_from <= at_time
                and (e.effective_to is None or at_time < e.effective_to)
            ]
            candidates.sort(key=lambda e: (e.effective_from, e.created_at), reverse=True)
            return candidates[0] if candidates else None

    def save_usage_record(self, record: UsageRecord) -> UsageRecord:
        with self._lock:
            self.usage.append(record)
            return record

    def list_usage_records(
        self,
        *,
        tenant_id: str,
        agent_profile_id: str | None = None,
        run_id: str | None = None,
        measurement_source: str | None = None,
        cost_status: str | None = None,
        created_after: datetime | None = None,
        created_before: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[UsageRecord], int]:
        with self._lock:
            items = [r for r in self.usage if r.tenant_id == tenant_id]
            if agent_profile_id:
                items = [r for r in items if r.agent_profile_id == agent_profile_id]
            if run_id:
                items = [r for r in items if r.run_id == run_id]
            if measurement_source:
                items = [r for r in items if r.measurement_source == measurement_source]
            if cost_status:
                items = [r for r in items if r.cost_status == cost_status]
            if created_after is not None:
                items = [r for r in items if r.event_time >= created_after]
            if created_before is not None:
                items = [r for r in items if r.event_time <= created_before]
            items.sort(key=lambda r: (r.event_time, r.usage_id), reverse=True)
            return items[offset : offset + limit], len(items)

    def upsert_budget_pool(
        self,
        *,
        pool_id: str,
        tenant_id: str,
        scope_type: str,
        scope_id: str,
        max_tokens: int | None,
        max_estimated_cost_usd: float | None,
        now: datetime,
    ) -> BudgetPool:
        with self._lock:
            existing = self.pools.get(pool_id)
            if existing is None:
                pool = BudgetPool(
                    pool_id=pool_id,
                    tenant_id=tenant_id,
                    scope_type=scope_type,
                    scope_id=scope_id,
                    max_tokens=max_tokens,
                    max_estimated_cost_usd=max_estimated_cost_usd,
                    reserved_tokens=0,
                    consumed_tokens=0,
                    reserved_cost_usd=0.0,
                    consumed_cost_usd=0.0,
                    updated_at=now,
                )
            else:
                pool = replace(
                    existing,
                    max_tokens=max_tokens,
                    max_estimated_cost_usd=max_estimated_cost_usd,
                    updated_at=now,
                )
            self.pools[pool_id] = pool
            return pool

    def get_budget_pool(self, pool_id: str) -> BudgetPool | None:
        with self._lock:
            return self.pools.get(pool_id)

    def reserve_pool_budget_atomically(
        self,
        *,
        pool_id: str,
        run_id: str,
        tokens_requested: int,
        cost_requested_usd: float,
        reservation_id: str,
        now: datetime,
    ) -> tuple[BudgetPool, BudgetReservation | None, bool, str]:
        with self._lock:
            pool = self.pools.get(pool_id)
            if pool is None:
                raise DomainViolationError(
                    ErrorCode.NOT_FOUND,
                    f"Budget pool '{pool_id}' was not found.",
                )
            if pool.max_tokens is not None and (
                pool.consumed_tokens + pool.reserved_tokens + tokens_requested > pool.max_tokens
            ):
                return pool, None, False, "TOKEN_BUDGET_EXCEEDED"
            if pool.max_estimated_cost_usd is not None and (
                pool.consumed_cost_usd + pool.reserved_cost_usd + cost_requested_usd
                > pool.max_estimated_cost_usd + 1e-12
            ):
                return pool, None, False, "COST_BUDGET_EXCEEDED"
            updated_pool = replace(
                pool,
                reserved_tokens=pool.reserved_tokens + tokens_requested,
                reserved_cost_usd=round(pool.reserved_cost_usd + cost_requested_usd, 8),
                updated_at=now,
            )
            res = BudgetReservation(
                reservation_id=reservation_id,
                pool_id=pool_id,
                run_id=run_id,
                tokens_reserved=tokens_requested,
                cost_reserved_usd=round(cost_requested_usd, 8),
                status="RESERVED",
                created_at=now,
            )
            self.pools[pool_id] = updated_pool
            self.reservations[reservation_id] = res
            return updated_pool, res, True, "RESERVED"

    def settle_pool_budget_atomically(
        self,
        *,
        reservation_id: str,
        actual_tokens: int,
        actual_cost_usd: float,
        refund: bool,
        now: datetime,
    ) -> tuple[BudgetPool, BudgetReservation]:
        with self._lock:
            res = self.reservations.get(reservation_id)
            if res is None:
                raise DomainViolationError(
                    ErrorCode.NOT_FOUND,
                    f"Budget reservation '{reservation_id}' was not found.",
                )
            pool = self.pools[res.pool_id]
            if res.status != "RESERVED":
                return pool, res
            settled_tok = 0 if refund else max(0, actual_tokens)
            settled_cost = 0.0 if refund else round(max(0.0, actual_cost_usd), 8)
            updated_pool = replace(
                pool,
                reserved_tokens=max(0, pool.reserved_tokens - res.tokens_reserved),
                consumed_tokens=pool.consumed_tokens + settled_tok,
                reserved_cost_usd=max(0.0, round(pool.reserved_cost_usd - res.cost_reserved_usd, 8)),
                consumed_cost_usd=round(pool.consumed_cost_usd + settled_cost, 8),
                updated_at=now,
            )
            updated_res = replace(
                res,
                status="REFUNDED" if refund else "SETTLED",
                settled_tokens=settled_tok,
                settled_cost_usd=settled_cost,
                settled_at=now,
            )
            self.pools[pool.pool_id] = updated_pool
            self.reservations[reservation_id] = updated_res
            return updated_pool, updated_res

    def save_cost_anomaly(self, anomaly: CostAnomaly) -> CostAnomaly:
        with self._lock:
            self.anomalies.append(anomaly)
            return anomaly

    def list_cost_anomalies(
        self,
        *,
        tenant_id: str,
        agent_profile_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[CostAnomaly], int]:
        with self._lock:
            items = [a for a in self.anomalies if a.tenant_id == tenant_id]
            if agent_profile_id:
                items = [a for a in items if a.agent_profile_id == agent_profile_id]
            items.sort(key=lambda a: (a.detected_at, a.anomaly_id), reverse=True)
            return items[offset : offset + limit], len(items)

    def save_recommendation(
        self, rec: OptimizationRecommendation
    ) -> OptimizationRecommendation:
        with self._lock:
            self.recommendations[rec.rec_id] = rec
            return rec

    def get_recommendation(self, rec_id: str) -> OptimizationRecommendation | None:
        with self._lock:
            return self.recommendations.get(rec_id)

    def update_recommendation_decision(
        self,
        *,
        rec_id: str,
        status: str,
        reviewed_by: str,
        review_reason: str,
        reviewed_at: datetime,
    ) -> OptimizationRecommendation:
        with self._lock:
            existing = self.recommendations.get(rec_id)
            if existing is None:
                raise DomainViolationError(
                    ErrorCode.NOT_FOUND,
                    f"Recommendation '{rec_id}' was not found.",
                )
            if existing.status != RecommendationStatus.PENDING_REVIEW.value:
                raise DomainViolationError(
                    ErrorCode.CONFLICT,
                    f"Recommendation '{rec_id}' already decided ({existing.status}).",
                )
            updated = replace(
                existing,
                status=status,
                reviewed_by=reviewed_by,
                review_reason=review_reason,
                reviewed_at=reviewed_at,
            )
            self.recommendations[rec_id] = updated
            return updated

    def list_recommendations(
        self,
        *,
        tenant_id: str,
        agent_profile_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[OptimizationRecommendation], int]:
        with self._lock:
            items = [r for r in self.recommendations.values() if r.tenant_id == tenant_id]
            if agent_profile_id:
                items = [r for r in items if r.agent_profile_id == agent_profile_id]
            if status:
                items = [r for r in items if r.status == status]
            items.sort(key=lambda r: (r.created_at, r.rec_id), reverse=True)
            return items[offset : offset + limit], len(items)


class CostAndCapacityService:
    """Phase 05 Usage, Pricing, Aggregate Cost, Budget Pools, Anomalies, and Optimization Service."""

    def __init__(
        self,
        *,
        store: CostAndCapacityStorePort,
        registry: AgentRegistryPort | None = None,
        inventory_store: InventoryStorePort | None = None,
        workflow_store: WorkflowStorePort | None = None,
        action_store: ActionResolutionStorePort | None = None,
        telemetry: TelemetryPort | None = None,
        build_version: str = "0.10.0",
    ) -> None:
        self._store = store
        self._registry = registry
        self._inventory_store = inventory_store
        self._workflow_store = workflow_store
        self._action_store = action_store
        self._telemetry = telemetry
        self._build_version = build_version

    def record_turn_usage(
        self,
        *,
        tenant_id: str,
        run_id: str,
        agent_profile_id: str,
        agent_profile_version: int,
        turn_number: int | None,
        model_ref: str,
        provider: str | None = None,
        measurement_source: str | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        latency_ms: int | None = None,
        provider_reported_cost_usd: float | None = None,
        outcome_category: str = TelemetryOutcomeCategory.SUCCEEDED.value,
        price_version: str | None = None,
        event_time: datetime | None = None,
    ) -> UsageRecord:
        """Persist normalized usage and pinned pricing without inventing zero when unknown."""
        utc_now = (event_time or datetime.now(timezone.utc)).astimezone(timezone.utc)
        resolved_provider = infer_provider_from_model_ref(model_ref, provider)

        if measurement_source and measurement_source in {
            UsageMeasurementSource.PROVIDER_REPORTED.value,
            UsageMeasurementSource.TOKEN_ESTIMATE.value,
            UsageMeasurementSource.UNMEASURED.value,
        }:
            source_label = measurement_source
        elif input_tokens is not None and output_tokens is not None:
            source_label = (
                UsageMeasurementSource.PROVIDER_REPORTED.value
                if resolved_provider in {"gemini", "ollama"}
                else UsageMeasurementSource.TOKEN_ESTIMATE.value
            )
        else:
            source_label = UsageMeasurementSource.UNMEASURED.value

        total_tokens = (
            (input_tokens or 0) + (output_tokens or 0)
            if input_tokens is not None and output_tokens is not None
            else None
        )
        matched_price = self._store.resolve_matching_price(
            provider=resolved_provider,
            model_ref=model_ref,
            at_time=utc_now,
            price_version=price_version,
        )
        (
            pinned_version,
            currency,
            prov_cost,
            est_cost,
            cost_status,
            cost_reason,
        ) = compute_usage_cost(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            pricing_entry=matched_price,
            provider_reported_cost_usd=provider_reported_cost_usd,
        )
        record = UsageRecord(
            usage_id=f"usg_{uuid4().hex[:16]}",
            tenant_id=tenant_id,
            run_id=run_id,
            agent_profile_id=agent_profile_id,
            agent_profile_version=agent_profile_version,
            turn_number=turn_number,
            provider=resolved_provider,
            model_ref=model_ref,
            measurement_source=source_label,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            request_count=1,
            latency_ms=latency_ms,
            price_version=pinned_version,
            currency=currency,
            provider_reported_cost_usd=prov_cost,
            estimated_cost_usd=est_cost,
            cost_status=cost_status,
            cost_reason=cost_reason,
            outcome_category=outcome_category,
            event_time=utc_now,
            created_at=datetime.now(timezone.utc),
        )
        return self._store.save_usage_record(record)

    def create_pricing_entry(
        self,
        *,
        principal: PrincipalContext,
        price_version: str,
        provider: str,
        model_ref: str,
        input_rate_per_1m_usd: float,
        output_rate_per_1m_usd: float,
        source: str,
        provenance: str,
        currency: str = "USD",
        unit: str = "PER_1M_TOKENS",
        effective_from: datetime | None = None,
        effective_to: datetime | None = None,
        now: datetime | None = None,
    ) -> PricingCatalogEntry:
        """Create an explicitly sourced versioned pricing catalog rule (operator only)."""
        _require_operator_mutation(principal)
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        entry = PricingCatalogEntry(
            price_id=f"prc_{uuid4().hex[:12]}",
            price_version=price_version.strip(),
            provider=provider.strip().lower(),
            model_ref=model_ref.strip(),
            currency=currency.strip().upper(),
            unit=unit.strip().upper(),
            input_rate_per_1m_usd=float(input_rate_per_1m_usd),
            output_rate_per_1m_usd=float(output_rate_per_1m_usd),
            effective_from=(effective_from or utc_now).astimezone(timezone.utc),
            effective_to=effective_to.astimezone(timezone.utc) if effective_to else None,
            source=redact_text(source.strip()),
            provenance=redact_text(provenance.strip()),
            is_active=True,
            created_by=principal.principal_id,
            created_at=utc_now,
        )
        return self._store.save_pricing_entry(entry)

    def list_pricing_entries(
        self,
        *,
        principal: PrincipalContext,
        provider: str | None = None,
        model_ref: str | None = None,
        active_only: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[PricingCatalogEntry], int]:
        _require_operator(principal)
        return self._store.list_pricing_entries(
            provider=provider,
            model_ref=model_ref,
            active_only=active_only,
            limit=limit,
            offset=offset,
        )

    def list_usage(
        self,
        *,
        principal: PrincipalContext,
        agent_profile_id: str | None = None,
        run_id: str | None = None,
        measurement_source: str | None = None,
        cost_status: str | None = None,
        created_after: datetime | None = None,
        created_before: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[UsageRecord], int]:
        _require_operator(principal)
        return self._store.list_usage_records(
            tenant_id=principal.tenant_id,
            agent_profile_id=agent_profile_id,
            run_id=run_id,
            measurement_source=measurement_source,
            cost_status=cost_status,
            created_after=created_after,
            created_before=created_before,
            limit=limit,
            offset=offset,
        )

    def get_cost_summary(
        self,
        *,
        principal: PrincipalContext,
        agent_profile_id: str | None = None,
        created_after: datetime | None = None,
        created_before: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        """Compute separated per-profile usage, pricing coverage, and missing-data disclosures."""
        _require_operator(principal)
        records, _ = self._store.list_usage_records(
            tenant_id=principal.tenant_id,
            agent_profile_id=agent_profile_id,
            created_after=created_after,
            created_before=created_before,
            limit=5000,
            offset=0,
        )
        rows, total_profiles, totals = summarize_usage_records(records, limit=limit, offset=offset)
        return {
            "tenant_id": principal.tenant_id,
            "window_start": created_after,
            "window_end": created_before,
            "items": rows,
            "total": total_profiles,
            "limit": limit,
            "offset": offset,
            **totals,
        }

    def configure_budget_pool(
        self,
        *,
        principal: PrincipalContext,
        pool_id: str,
        scope_type: str,
        scope_id: str,
        max_tokens: int | None,
        max_estimated_cost_usd: float | None,
        now: datetime | None = None,
    ) -> BudgetPool:
        _require_operator_mutation(principal)
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        clean_scope = scope_type.strip().upper()
        if clean_scope not in {"RUN", "PROFILE", "TENANT"}:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "scope_type must be RUN, PROFILE, or TENANT.",
            )
        if max_tokens is None and max_estimated_cost_usd is None:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "At least one of max_tokens or max_estimated_cost_usd must be provided.",
            )
        return self._store.upsert_budget_pool(
            pool_id=pool_id.strip(),
            tenant_id=principal.tenant_id,
            scope_type=clean_scope,
            scope_id=scope_id.strip(),
            max_tokens=max_tokens,
            max_estimated_cost_usd=max_estimated_cost_usd,
            now=utc_now,
        )

    def get_budget_pool(self, *, principal: PrincipalContext, pool_id: str) -> BudgetPool:
        _require_operator(principal)
        pool = self._store.get_budget_pool(pool_id)
        if pool is None or pool.tenant_id != principal.tenant_id:
            raise DomainViolationError(ErrorCode.NOT_FOUND, f"Budget pool '{pool_id}' was not found.")
        return pool

    def reserve_budget(
        self,
        *,
        pool_id: str,
        run_id: str,
        tokens_requested: int,
        cost_requested_usd: float,
        now: datetime | None = None,
    ) -> tuple[BudgetPool, BudgetReservation | None, bool, str]:
        """Pre-call atomic reservation; fails closed without authorizing any action."""
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        return self._store.reserve_pool_budget_atomically(
            pool_id=pool_id,
            run_id=run_id,
            tokens_requested=max(0, tokens_requested),
            cost_requested_usd=max(0.0, cost_requested_usd),
            reservation_id=f"brv_{uuid4().hex[:16]}",
            now=utc_now,
        )

    def settle_or_refund_budget(
        self,
        *,
        reservation_id: str,
        actual_tokens: int,
        actual_cost_usd: float,
        refund: bool = False,
        now: datetime | None = None,
    ) -> tuple[BudgetPool, BudgetReservation]:
        """Post-measurement settlement or failed-call refund (never interrupts durability)."""
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        return self._store.settle_pool_budget_atomically(
            reservation_id=reservation_id,
            actual_tokens=max(0, actual_tokens),
            actual_cost_usd=max(0.0, actual_cost_usd),
            refund=refund,
            now=utc_now,
        )

    def detect_anomalies(
        self,
        *,
        principal: PrincipalContext,
        window_minutes: int = 60,
        token_spike_threshold: int = 4000,
        cost_spike_threshold_usd: float = 0.25,
        failed_call_threshold: int = 3,
        now: datetime | None = None,
    ) -> list[CostAnomaly]:
        """Run deterministic anomaly checks over measured usage without firing fake $0 spikes."""
        _require_operator(principal)
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        window_start = utc_now - timedelta(minutes=max(1, window_minutes))
        records, _ = self._store.list_usage_records(
            tenant_id=principal.tenant_id,
            created_after=window_start,
            created_before=utc_now,
            limit=5000,
            offset=0,
        )
        by_profile: dict[str, list[UsageRecord]] = defaultdict(list)
        for rec in records:
            by_profile[rec.agent_profile_id].append(rec)

        detected: list[CostAnomaly] = []
        for pid, items in sorted(by_profile.items()):
            measured_toks = [r.total_tokens for r in items if r.total_tokens is not None]
            if measured_toks and sum(measured_toks) >= token_spike_threshold:
                anm = CostAnomaly(
                    anomaly_id=f"anm_{uuid4().hex[:16]}",
                    tenant_id=principal.tenant_id,
                    agent_profile_id=pid,
                    agent_profile_version=items[0].agent_profile_version,
                    anomaly_type=CostAnomalyType.TOKEN_SPIKE.value,
                    rule_version=COST_DETECTION_RULE_VERSION,
                    severity="HIGH",
                    observed_value=float(sum(measured_toks)),
                    baseline_value=float(token_spike_threshold),
                    sample_count=len(measured_toks),
                    reason=(
                        f"Measured total_tokens={sum(measured_toks)} across {len(measured_toks)} calls "
                        f"exceeded window threshold {token_spike_threshold}."
                    ),
                    evidence_refs=tuple(r.usage_id for r in items[:5]),
                    detected_at=utc_now,
                )
                detected.append(self._store.save_cost_anomaly(anm))

            priced_costs: list[float] = [
                float(val)
                for val in (
                    r.provider_reported_cost_usd
                    if r.provider_reported_cost_usd is not None
                    else r.estimated_cost_usd
                    for r in items
                )
                if val is not None
            ]
            if priced_costs and sum(priced_costs) >= cost_spike_threshold_usd:
                anm = CostAnomaly(
                    anomaly_id=f"anm_{uuid4().hex[:16]}",
                    tenant_id=principal.tenant_id,
                    agent_profile_id=pid,
                    agent_profile_version=items[0].agent_profile_version,
                    anomaly_type=CostAnomalyType.COST_SPIKE.value,
                    rule_version=COST_DETECTION_RULE_VERSION,
                    severity="HIGH",
                    observed_value=round(sum(priced_costs), 8),
                    baseline_value=cost_spike_threshold_usd,
                    sample_count=len(priced_costs),
                    reason=(
                        f"Measured/catalog USD spend ${sum(priced_costs):.6f} across {len(priced_costs)} "
                        f"priced call(s) exceeded threshold ${cost_spike_threshold_usd:.4f}."
                    ),
                    evidence_refs=tuple(r.usage_id for r in items[:5]),
                    detected_at=utc_now,
                )
                detected.append(self._store.save_cost_anomaly(anm))

            failed_items = [
                r
                for r in items
                if r.outcome_category
                in {
                    TelemetryOutcomeCategory.DEPENDENCY_ERROR.value,
                    TelemetryOutcomeCategory.DENIED.value,
                    TelemetryOutcomeCategory.LIMIT_REACHED.value,
                }
            ]
            if len(failed_items) >= failed_call_threshold:
                anm = CostAnomaly(
                    anomaly_id=f"anm_{uuid4().hex[:16]}",
                    tenant_id=principal.tenant_id,
                    agent_profile_id=pid,
                    agent_profile_version=items[0].agent_profile_version,
                    anomaly_type=CostAnomalyType.REPEATED_FAILED_CALLS.value,
                    rule_version=COST_DETECTION_RULE_VERSION,
                    severity="MEDIUM",
                    observed_value=float(len(failed_items)),
                    baseline_value=float(failed_call_threshold),
                    sample_count=len(items),
                    reason=(
                        f"{len(failed_items)} wasted/failed calls out of {len(items)} observed calls "
                        f"for profile '{pid}'."
                    ),
                    evidence_refs=tuple(r.usage_id for r in failed_items[:5]),
                    detected_at=utc_now,
                )
                detected.append(self._store.save_cost_anomaly(anm))

        return detected

    def list_anomalies(
        self,
        *,
        principal: PrincipalContext,
        agent_profile_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[CostAnomaly], int]:
        _require_operator(principal)
        return self._store.list_cost_anomalies(
            tenant_id=principal.tenant_id,
            agent_profile_id=agent_profile_id,
            limit=limit,
            offset=offset,
        )

    def generate_recommendations(
        self,
        *,
        principal: PrincipalContext,
        agent_profile_id: str | None = None,
        now: datetime | None = None,
    ) -> list[OptimizationRecommendation]:
        """Generate strictly evidence-linked recommendations requiring human review before change."""
        _require_operator(principal)
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        records, _ = self._store.list_usage_records(
            tenant_id=principal.tenant_id,
            agent_profile_id=agent_profile_id,
            limit=5000,
            offset=0,
        )
        by_profile: dict[str, list[UsageRecord]] = defaultdict(list)
        for rec in records:
            by_profile[rec.agent_profile_id].append(rec)

        created: list[OptimizationRecommendation] = []
        for pid, items in sorted(by_profile.items()):
            # Check inventory risk tier if linked
            risk_tier_str: str | None = None
            if self._inventory_store is not None:
                assets, _ = self._inventory_store.list_inventory_assets(
                    tenant_id=principal.tenant_id,
                    limit=500,
                    offset=0,
                )
                linked = next((a for a in assets if a.runtime_profile_id == pid), None)
                if linked is not None and linked.risk_assessment is not None:
                    risk_tier_str = linked.risk_assessment.tier.value

            # 1. Model choice mismatch (e.g., gemini-2.5-pro used on LOW/MEDIUM read workload)
            pro_items = [r for r in items if r.model_ref == "gemini-2.5-pro"]
            if pro_items and risk_tier_str != RiskTier.HIGH_CRITICAL.value:
                est_vals = [r.estimated_cost_usd for r in pro_items if r.estimated_cost_usd is not None]
                cand_rec = OptimizationRecommendation(
                    rec_id=f"rec_{uuid4().hex[:16]}",
                    tenant_id=principal.tenant_id,
                    agent_profile_id=pid,
                    category=RecommendationCategory.MODEL_RIGHT_SIZING.value,
                    title=f"Evaluate lower-cost vetted model for non-HIGH_CRITICAL profile '{pid}'",
                    evidence_refs=tuple(r.usage_id for r in pro_items[:5]),
                    sample_count=len(pro_items),
                    observed_metrics={
                        "current_model_ref": "gemini-2.5-pro",
                        "candidate_model_ref": "gemini-2.5-flash",
                        "observed_pro_calls": len(pro_items),
                        "observed_estimated_cost_usd": round(sum(est_vals), 8) if est_vals else None,
                        "risk_tier": risk_tier_str or "UNLINKED",
                    },
                    expected_effect=(
                        "Lower per-token estimated cost if candidate passes offline S01-S25 + RT01-RT06 gates; "
                        "exact savings depend on post-switch token counts."
                    ),
                    confidence_note=f"Derived from {len(pro_items)} observed usage record(s); requires candidate validation.",
                    uncertainty_note="Does not fabricate savings percentage; requires offline S01-S25 regression verification.",
                    requires_human_approval=True,
                    auto_applied=False,
                    status=RecommendationStatus.PENDING_REVIEW.value,
                    created_at=utc_now,
                )
                created.append(self._store.save_recommendation(cand_rec))

            # 2. Failed or limit-exhausted repeated calls
            wasted = [
                r
                for r in items
                if r.outcome_category
                in {
                    TelemetryOutcomeCategory.DEPENDENCY_ERROR.value,
                    TelemetryOutcomeCategory.DENIED.value,
                    TelemetryOutcomeCategory.LIMIT_REACHED.value,
                }
            ]
            if len(wasted) >= 2:
                cand_rec = OptimizationRecommendation(
                    rec_id=f"rec_{uuid4().hex[:16]}",
                    tenant_id=principal.tenant_id,
                    agent_profile_id=pid,
                    category=RecommendationCategory.FAILED_OR_IDLE_RETRY_REDUCTION.value,
                    title=f"Reduce repeated failed/denied model turns for '{pid}'",
                    evidence_refs=tuple(r.usage_id for r in wasted[:5]),
                    sample_count=len(wasted),
                    observed_metrics={
                        "wasted_call_count": len(wasted),
                        "total_call_count": len(items),
                        "wasted_ratio": round(len(wasted) / len(items), 4),
                    },
                    expected_effect=(
                        "Tighter prompt/capability scoping or lower max_model_turns reduces futile turn spend "
                        "while keeping P0 limits and OPA checks intact."
                    ),
                    confidence_note=f"Measured across {len(wasted)} failed/denied/limit calls out of {len(items)}.",
                    uncertainty_note="Requires operator review before drafting an updated immutable profile version.",
                    requires_human_approval=True,
                    auto_applied=False,
                    status=RecommendationStatus.PENDING_REVIEW.value,
                    created_at=utc_now,
                )
                created.append(self._store.save_recommendation(cand_rec))

            # 3. Cacheable synthetic reads on repeated read-heavy runs
            read_heavy_runs = len({r.run_id for r in items if "read" in pid})
            if len(items) >= 3 and read_heavy_runs >= 2:
                cand_rec = OptimizationRecommendation(
                    rec_id=f"rec_{uuid4().hex[:16]}",
                    tenant_id=principal.tenant_id,
                    agent_profile_id=pid,
                    category=RecommendationCategory.CACHEABLE_SYNTHETIC_READ.value,
                    title=f"Review short-TTL read caching for repeated synthetic read calls on '{pid}'",
                    evidence_refs=tuple(r.usage_id for r in items[:5]),
                    sample_count=len(items),
                    observed_metrics={
                        "read_profile_call_count": len(items),
                        "distinct_run_count": read_heavy_runs,
                    },
                    expected_effect=(
                        "Read-only principal-scoped synthetic queries may avoid duplicate turns without altering authorization checks."
                    ),
                    confidence_note=f"Observed {len(items)} calls across {read_heavy_runs} distinct runs.",
                    uncertainty_note="Caching must still preserve principal scoping and must never cache write/approval outcomes.",
                    requires_human_approval=True,
                    auto_applied=False,
                    status=RecommendationStatus.PENDING_REVIEW.value,
                    created_at=utc_now,
                )
                created.append(self._store.save_recommendation(cand_rec))

            # 4. Pricing or unmeasured telemetry hygiene
            unknown_items = [r for r in items if r.cost_status == CostStatus.UNKNOWN.value]
            if unknown_items:
                cand_rec = OptimizationRecommendation(
                    rec_id=f"rec_{uuid4().hex[:16]}",
                    tenant_id=principal.tenant_id,
                    agent_profile_id=pid,
                    category=RecommendationCategory.RISK_TIER_OR_PRICING_HYGIENE.value,
                    title=f"Close usage/pricing observability gap for '{pid}' ({len(unknown_items)} unpriced calls)",
                    evidence_refs=tuple(r.usage_id for r in unknown_items[:5]),
                    sample_count=len(unknown_items),
                    observed_metrics={
                        "unknown_cost_calls": len(unknown_items),
                        "total_calls": len(items),
                        "reasons": sorted({r.cost_reason for r in unknown_items}),
                    },
                    expected_effect=(
                        "Registering an explicit pricing rule or enabling provider token reporting replaces UNKNOWN cost attribution without fabricating numbers."
                    ),
                    confidence_note=f"Direct count of {len(unknown_items)} UNKNOWN cost call(s).",
                    uncertainty_note="Scripted deterministic adapters intentionally report UNMEASURED/unpriced unless explicitly configured.",
                    requires_human_approval=True,
                    auto_applied=False,
                    status=RecommendationStatus.PENDING_REVIEW.value,
                    created_at=utc_now,
                )
                created.append(self._store.save_recommendation(cand_rec))

        return created

    def decide_recommendation(
        self,
        *,
        principal: PrincipalContext,
        rec_id: str,
        approve: bool,
        reason: str,
        correlation_id: str = "corr-cost-rec",
        now: datetime | None = None,
    ) -> OptimizationRecommendation:
        """Record human review decision; NEVER auto-applies changes to agent_registry or OPA."""
        _require_operator_mutation(principal)
        clean_reason = redact_text(reason.strip())
        if len(clean_reason) < 5:
            raise DomainViolationError(
                ErrorCode.VALIDATION_ERROR,
                "reason (>= 5 chars) is required to approve or reject a recommendation.",
            )
        rec = self._store.get_recommendation(rec_id)
        if rec is None or rec.tenant_id != principal.tenant_id:
            raise DomainViolationError(
                ErrorCode.NOT_FOUND,
                f"Recommendation '{rec_id}' was not found.",
            )
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        target_status = (
            RecommendationStatus.APPROVED_FOR_MANUAL_CHANGE.value
            if approve
            else RecommendationStatus.REJECTED.value
        )
        updated = self._store.update_recommendation_decision(
            rec_id=rec_id,
            status=target_status,
            reviewed_by=principal.principal_id,
            review_reason=clean_reason,
            reviewed_at=utc_now,
        )
        if self._telemetry is not None:
            self._telemetry.record_event(
                AuditEvent(
                    event_id=f"evt_{uuid4().hex[:16]}",
                    run_id="__cost_ops__",
                    event_type="OPTIMIZATION_RECOMMENDATION_REVIEWED",
                    actor_type="principal",
                    actor_id=principal.principal_id,
                    timestamp=utc_now,
                    correlation_id=correlation_id,
                    build_version=self._build_version,
                    details={
                        "rec_id": updated.rec_id,
                        "status": updated.status,
                        "auto_applied": False,
                        "agent_profile_id": updated.agent_profile_id,
                    },
                )
            )
        return updated

    def list_recommendations(
        self,
        *,
        principal: PrincipalContext,
        agent_profile_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[OptimizationRecommendation], int]:
        _require_operator(principal)
        return self._store.list_recommendations(
            tenant_id=principal.tenant_id,
            agent_profile_id=agent_profile_id,
            status=status,
            limit=limit,
            offset=offset,
        )
