"""PostgreSQL persistence repository for Phase 05 usage, pricing, budget pools, and recommendations."""

from __future__ import annotations

from datetime import datetime
from threading import RLock
from typing import Any

from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from app.cost.service import build_synthetic_pricing_catalog
from app.domain.entities import (
    BudgetPool,
    BudgetReservation,
    CostAnomaly,
    OptimizationRecommendation,
    PricingCatalogEntry,
    UsageRecord,
)
from app.domain.ports import CostAndCapacityStorePort
from app.domain.states import DomainViolationError, ErrorCode, RecommendationStatus
from app.persistence.db import db_transaction


def _to_plain_json(value: Any) -> Any:
    if isinstance(value, dict) or (hasattr(value, "items") and not isinstance(value, (str, bytes))):
        return {str(k): _to_plain_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_plain_json(v) for v in value]
    return value


def _row_to_pricing(row: tuple[Any, ...]) -> PricingCatalogEntry:
    (
        price_id,
        price_version,
        provider,
        model_ref,
        currency,
        unit,
        in_rate,
        out_rate,
        effective_from,
        effective_to,
        source,
        provenance,
        is_active,
        created_by,
        created_at,
    ) = row
    return PricingCatalogEntry(
        price_id=str(price_id),
        price_version=str(price_version),
        provider=str(provider),
        model_ref=str(model_ref),
        currency=str(currency),
        unit=str(unit),
        input_rate_per_1m_usd=float(in_rate),
        output_rate_per_1m_usd=float(out_rate),
        effective_from=effective_from,
        effective_to=effective_to,
        source=str(source),
        provenance=str(provenance),
        is_active=bool(is_active),
        created_by=str(created_by),
        created_at=created_at,
    )


def _row_to_usage(row: tuple[Any, ...]) -> UsageRecord:
    (
        usage_id,
        tenant_id,
        run_id,
        agent_profile_id,
        agent_profile_version,
        turn_number,
        provider,
        model_ref,
        measurement_source,
        input_tokens,
        output_tokens,
        total_tokens,
        request_count,
        latency_ms,
        price_version,
        currency,
        prov_cost,
        est_cost,
        cost_status,
        cost_reason,
        outcome_category,
        event_time,
        created_at,
    ) = row
    return UsageRecord(
        usage_id=str(usage_id),
        tenant_id=str(tenant_id),
        run_id=str(run_id),
        agent_profile_id=str(agent_profile_id),
        agent_profile_version=int(agent_profile_version),
        turn_number=int(turn_number) if turn_number is not None else None,
        provider=str(provider),
        model_ref=str(model_ref),
        measurement_source=str(measurement_source),
        input_tokens=int(input_tokens) if input_tokens is not None else None,
        output_tokens=int(output_tokens) if output_tokens is not None else None,
        total_tokens=int(total_tokens) if total_tokens is not None else None,
        request_count=int(request_count),
        latency_ms=int(latency_ms) if latency_ms is not None else None,
        price_version=str(price_version) if price_version is not None else None,
        currency=str(currency) if currency is not None else None,
        provider_reported_cost_usd=float(prov_cost) if prov_cost is not None else None,
        estimated_cost_usd=float(est_cost) if est_cost is not None else None,
        cost_status=str(cost_status),
        cost_reason=str(cost_reason),
        outcome_category=str(outcome_category),
        event_time=event_time,
        created_at=created_at,
    )


def _row_to_pool(row: tuple[Any, ...]) -> BudgetPool:
    (
        pool_id,
        tenant_id,
        scope_type,
        scope_id,
        max_tokens,
        max_cost,
        res_tokens,
        cons_tokens,
        res_cost,
        cons_cost,
        updated_at,
    ) = row
    return BudgetPool(
        pool_id=str(pool_id),
        tenant_id=str(tenant_id),
        scope_type=str(scope_type),
        scope_id=str(scope_id),
        max_tokens=int(max_tokens) if max_tokens is not None else None,
        max_estimated_cost_usd=float(max_cost) if max_cost is not None else None,
        reserved_tokens=int(res_tokens),
        consumed_tokens=int(cons_tokens),
        reserved_cost_usd=float(res_cost),
        consumed_cost_usd=float(cons_cost),
        updated_at=updated_at,
    )


def _row_to_reservation(row: tuple[Any, ...]) -> BudgetReservation:
    (
        res_id,
        pool_id,
        run_id,
        tok_res,
        cost_res,
        status,
        settled_tok,
        settled_cost,
        created_at,
        settled_at,
    ) = row
    return BudgetReservation(
        reservation_id=str(res_id),
        pool_id=str(pool_id),
        run_id=str(run_id),
        tokens_reserved=int(tok_res),
        cost_reserved_usd=float(cost_res),
        status=str(status),
        settled_tokens=int(settled_tok) if settled_tok is not None else None,
        settled_cost_usd=float(settled_cost) if settled_cost is not None else None,
        created_at=created_at,
        settled_at=settled_at,
    )


def _row_to_anomaly(row: tuple[Any, ...]) -> CostAnomaly:
    (
        anomaly_id,
        tenant_id,
        pid,
        pver,
        atype,
        rver,
        sev,
        obs,
        base,
        sample_cnt,
        reason,
        ev_refs,
        detected_at,
    ) = row
    return CostAnomaly(
        anomaly_id=str(anomaly_id),
        tenant_id=str(tenant_id),
        agent_profile_id=str(pid),
        agent_profile_version=int(pver) if pver is not None else None,
        anomaly_type=str(atype),
        rule_version=str(rver),
        severity=str(sev),
        observed_value=float(obs) if obs is not None else None,
        baseline_value=float(base) if base is not None else None,
        sample_count=int(sample_cnt),
        reason=str(reason),
        evidence_refs=tuple(str(x) for x in (ev_refs or [])),
        detected_at=detected_at,
    )


def _row_to_recommendation(row: tuple[Any, ...]) -> OptimizationRecommendation:
    (
        rec_id,
        tenant_id,
        pid,
        cat,
        title,
        ev_refs,
        sample_cnt,
        obs_metrics,
        expected,
        conf_note,
        unc_note,
        req_human,
        auto_app,
        status,
        rev_by,
        rev_reason,
        created_at,
        reviewed_at,
    ) = row
    return OptimizationRecommendation(
        rec_id=str(rec_id),
        tenant_id=str(tenant_id),
        agent_profile_id=str(pid),
        category=str(cat),
        title=str(title),
        evidence_refs=tuple(str(x) for x in (ev_refs or [])),
        sample_count=int(sample_cnt),
        observed_metrics=dict(obs_metrics or {}),
        expected_effect=str(expected),
        confidence_note=str(conf_note),
        uncertainty_note=str(unc_note),
        requires_human_approval=bool(req_human),
        auto_applied=bool(auto_app),
        status=str(status),
        reviewed_by=str(rev_by) if rev_by is not None else None,
        review_reason=str(rev_reason) if rev_reason is not None else None,
        created_at=created_at,
        reviewed_at=reviewed_at,
    )


class PostgresCostAndCapacityRepository(CostAndCapacityStorePort):
    """PostgreSQL persistence backend for Phase 05 usage, pricing, budgets, anomalies & recs."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool
        self._seed_lock = RLock()
        self._seeded_default_pricing = False

    def _ensure_pricing_seeded(self) -> None:
        with self._seed_lock:
            if self._seeded_default_pricing:
                return
            with db_transaction(self._pool) as conn:
                with conn.cursor() as cur:
                    for item in build_synthetic_pricing_catalog():
                        cur.execute(
                            """
                            INSERT INTO pricing_catalog (
                                price_id, price_version, provider, model_ref, currency, unit,
                                input_rate_per_1m_usd, output_rate_per_1m_usd,
                                effective_from, effective_to, source, provenance,
                                is_active, created_by, created_at
                            )
                            VALUES (
                                %(price_id)s, %(price_version)s, %(provider)s, %(model_ref)s,
                                %(currency)s, %(unit)s, %(in_rate)s, %(out_rate)s,
                                %(effective_from)s, %(effective_to)s, %(source)s, %(provenance)s,
                                %(is_active)s, %(created_by)s, %(created_at)s
                            )
                            ON CONFLICT (provider, model_ref, price_version) DO NOTHING
                            """,
                            {
                                "price_id": item.price_id,
                                "price_version": item.price_version,
                                "provider": item.provider,
                                "model_ref": item.model_ref,
                                "currency": item.currency,
                                "unit": item.unit,
                                "in_rate": item.input_rate_per_1m_usd,
                                "out_rate": item.output_rate_per_1m_usd,
                                "effective_from": item.effective_from,
                                "effective_to": item.effective_to,
                                "source": item.source,
                                "provenance": item.provenance,
                                "is_active": item.is_active,
                                "created_by": item.created_by,
                                "created_at": item.created_at,
                            },
                        )
            self._seeded_default_pricing = True

    def save_pricing_entry(self, entry: PricingCatalogEntry) -> PricingCatalogEntry:
        self._ensure_pricing_seeded()
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO pricing_catalog (
                        price_id, price_version, provider, model_ref, currency, unit,
                        input_rate_per_1m_usd, output_rate_per_1m_usd,
                        effective_from, effective_to, source, provenance,
                        is_active, created_by, created_at
                    )
                    VALUES (
                        %(price_id)s, %(price_version)s, %(provider)s, %(model_ref)s,
                        %(currency)s, %(unit)s, %(in_rate)s, %(out_rate)s,
                        %(effective_from)s, %(effective_to)s, %(source)s, %(provenance)s,
                        %(is_active)s, %(created_by)s, %(created_at)s
                    )
                    ON CONFLICT (provider, model_ref, price_version) DO UPDATE SET
                        input_rate_per_1m_usd = EXCLUDED.input_rate_per_1m_usd,
                        output_rate_per_1m_usd = EXCLUDED.output_rate_per_1m_usd,
                        effective_from = EXCLUDED.effective_from,
                        effective_to = EXCLUDED.effective_to,
                        source = EXCLUDED.source,
                        provenance = EXCLUDED.provenance,
                        is_active = EXCLUDED.is_active
                    """,
                    {
                        "price_id": entry.price_id,
                        "price_version": entry.price_version,
                        "provider": entry.provider,
                        "model_ref": entry.model_ref,
                        "currency": entry.currency,
                        "unit": entry.unit,
                        "in_rate": entry.input_rate_per_1m_usd,
                        "out_rate": entry.output_rate_per_1m_usd,
                        "effective_from": entry.effective_from,
                        "effective_to": entry.effective_to,
                        "source": entry.source,
                        "provenance": entry.provenance,
                        "is_active": entry.is_active,
                        "created_by": entry.created_by,
                        "created_at": entry.created_at,
                    },
                )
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
        self._ensure_pricing_seeded()
        clean_prov = provider.strip().lower() if provider and provider.strip() else None
        clean_model = model_ref.strip() if model_ref and model_ref.strip() else None
        params = {
            "provider": clean_prov,
            "model_ref": clean_model,
            "active_only": active_only,
            "limit": limit,
            "offset": offset,
        }
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT COUNT(*)
                    FROM pricing_catalog
                    WHERE (%(provider)s::text IS NULL OR LOWER(provider) = %(provider)s)
                      AND (%(model_ref)s::text IS NULL OR model_ref = %(model_ref)s)
                      AND (NOT %(active_only)s OR is_active = TRUE)
                    """,
                    params,
                )
                cnt_row = cur.fetchone()
                total = int(cnt_row[0]) if cnt_row else 0
                cur.execute(
                    """
                    SELECT price_id, price_version, provider, model_ref, currency, unit,
                           input_rate_per_1m_usd, output_rate_per_1m_usd,
                           effective_from, effective_to, source, provenance,
                           is_active, created_by, created_at
                    FROM pricing_catalog
                    WHERE (%(provider)s::text IS NULL OR LOWER(provider) = %(provider)s)
                      AND (%(model_ref)s::text IS NULL OR model_ref = %(model_ref)s)
                      AND (NOT %(active_only)s OR is_active = TRUE)
                    ORDER BY effective_from DESC, price_version DESC, price_id DESC
                    LIMIT %(limit)s OFFSET %(offset)s
                    """,
                    params,
                )
                rows = [_row_to_pricing(r) for r in cur.fetchall()]
        return rows, total

    def resolve_matching_price(
        self,
        *,
        provider: str,
        model_ref: str,
        at_time: datetime,
        price_version: str | None = None,
    ) -> PricingCatalogEntry | None:
        self._ensure_pricing_seeded()
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT price_id, price_version, provider, model_ref, currency, unit,
                           input_rate_per_1m_usd, output_rate_per_1m_usd,
                           effective_from, effective_to, source, provenance,
                           is_active, created_by, created_at
                    FROM pricing_catalog
                    WHERE LOWER(provider) = %(provider)s
                      AND model_ref = %(model_ref)s
                      AND (%(price_version)s::text IS NULL OR price_version = %(price_version)s)
                      AND (%(price_version)s::text IS NOT NULL OR is_active = TRUE)
                      AND effective_from <= %(at_time)s
                      AND (effective_to IS NULL OR %(at_time)s < effective_to)
                    ORDER BY effective_from DESC, created_at DESC
                    LIMIT 1
                    """,
                    {
                        "provider": provider.strip().lower(),
                        "model_ref": model_ref.strip(),
                        "price_version": price_version,
                        "at_time": at_time,
                    },
                )
                row = cur.fetchone()
        return _row_to_pricing(row) if row else None

    def save_usage_record(self, record: UsageRecord) -> UsageRecord:
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO usage_ledger (
                        usage_id, tenant_id, run_id, agent_profile_id, agent_profile_version,
                        turn_number, provider, model_ref, measurement_source,
                        input_tokens, output_tokens, total_tokens, request_count, latency_ms,
                        price_version, currency, provider_reported_cost_usd, estimated_cost_usd,
                        cost_status, cost_reason, outcome_category, event_time, created_at
                    )
                    VALUES (
                        %(usage_id)s, %(tenant_id)s, %(run_id)s, %(agent_profile_id)s, %(agent_profile_version)s,
                        %(turn_number)s, %(provider)s, %(model_ref)s, %(measurement_source)s,
                        %(input_tokens)s, %(output_tokens)s, %(total_tokens)s, %(request_count)s, %(latency_ms)s,
                        %(price_version)s, %(currency)s, %(prov_cost)s, %(est_cost)s,
                        %(cost_status)s, %(cost_reason)s, %(outcome_category)s, %(event_time)s, %(created_at)s
                    )
                    ON CONFLICT (usage_id) DO NOTHING
                    """,
                    {
                        "usage_id": record.usage_id,
                        "tenant_id": record.tenant_id,
                        "run_id": record.run_id,
                        "agent_profile_id": record.agent_profile_id,
                        "agent_profile_version": record.agent_profile_version,
                        "turn_number": record.turn_number,
                        "provider": record.provider,
                        "model_ref": record.model_ref,
                        "measurement_source": record.measurement_source,
                        "input_tokens": record.input_tokens,
                        "output_tokens": record.output_tokens,
                        "total_tokens": record.total_tokens,
                        "request_count": record.request_count,
                        "latency_ms": record.latency_ms,
                        "price_version": record.price_version,
                        "currency": record.currency,
                        "prov_cost": record.provider_reported_cost_usd,
                        "est_cost": record.estimated_cost_usd,
                        "cost_status": record.cost_status,
                        "cost_reason": record.cost_reason,
                        "outcome_category": record.outcome_category,
                        "event_time": record.event_time,
                        "created_at": record.created_at,
                    },
                )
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
        params = {
            "tenant_id": tenant_id,
            "agent_profile_id": agent_profile_id,
            "run_id": run_id,
            "measurement_source": measurement_source,
            "cost_status": cost_status,
            "created_after": created_after,
            "created_before": created_before,
            "limit": limit,
            "offset": offset,
        }
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT COUNT(*)
                    FROM usage_ledger
                    WHERE tenant_id = %(tenant_id)s
                      AND (%(agent_profile_id)s::text IS NULL OR agent_profile_id = %(agent_profile_id)s)
                      AND (%(run_id)s::text IS NULL OR run_id = %(run_id)s)
                      AND (%(measurement_source)s::text IS NULL OR measurement_source = %(measurement_source)s)
                      AND (%(cost_status)s::text IS NULL OR cost_status = %(cost_status)s)
                      AND (%(created_after)s::timestamptz IS NULL OR event_time >= %(created_after)s)
                      AND (%(created_before)s::timestamptz IS NULL OR event_time <= %(created_before)s)
                    """,
                    params,
                )
                cnt_row = cur.fetchone()
                total = int(cnt_row[0]) if cnt_row else 0
                cur.execute(
                    """
                    SELECT usage_id, tenant_id, run_id, agent_profile_id, agent_profile_version,
                           turn_number, provider, model_ref, measurement_source,
                           input_tokens, output_tokens, total_tokens, request_count, latency_ms,
                           price_version, currency, provider_reported_cost_usd, estimated_cost_usd,
                           cost_status, cost_reason, outcome_category, event_time, created_at
                    FROM usage_ledger
                    WHERE tenant_id = %(tenant_id)s
                      AND (%(agent_profile_id)s::text IS NULL OR agent_profile_id = %(agent_profile_id)s)
                      AND (%(run_id)s::text IS NULL OR run_id = %(run_id)s)
                      AND (%(measurement_source)s::text IS NULL OR measurement_source = %(measurement_source)s)
                      AND (%(cost_status)s::text IS NULL OR cost_status = %(cost_status)s)
                      AND (%(created_after)s::timestamptz IS NULL OR event_time >= %(created_after)s)
                      AND (%(created_before)s::timestamptz IS NULL OR event_time <= %(created_before)s)
                    ORDER BY event_time DESC, usage_id DESC
                    LIMIT %(limit)s OFFSET %(offset)s
                    """,
                    params,
                )
                rows = [_row_to_usage(r) for r in cur.fetchall()]
        return rows, total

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
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO budget_pools (
                        pool_id, tenant_id, scope_type, scope_id,
                        max_tokens, max_estimated_cost_usd,
                        reserved_tokens, consumed_tokens,
                        reserved_cost_usd, consumed_cost_usd, updated_at
                    )
                    VALUES (
                        %(pool_id)s, %(tenant_id)s, %(scope_type)s, %(scope_id)s,
                        %(max_tokens)s, %(max_cost)s,
                        0, 0, 0, 0, %(now)s
                    )
                    ON CONFLICT (pool_id) DO UPDATE SET
                        max_tokens = EXCLUDED.max_tokens,
                        max_estimated_cost_usd = EXCLUDED.max_estimated_cost_usd,
                        updated_at = EXCLUDED.updated_at
                    RETURNING pool_id, tenant_id, scope_type, scope_id,
                              max_tokens, max_estimated_cost_usd,
                              reserved_tokens, consumed_tokens,
                              reserved_cost_usd, consumed_cost_usd, updated_at
                    """,
                    {
                        "pool_id": pool_id,
                        "tenant_id": tenant_id,
                        "scope_type": scope_type,
                        "scope_id": scope_id,
                        "max_tokens": max_tokens,
                        "max_cost": max_estimated_cost_usd,
                        "now": now,
                    },
                )
                row = cur.fetchone()
        if row is None:  # pragma: no cover
            raise DomainViolationError(ErrorCode.DEPENDENCY_NOT_READY, "Failed to upsert budget pool.")
        return _row_to_pool(row)

    def get_budget_pool(self, pool_id: str) -> BudgetPool | None:
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT pool_id, tenant_id, scope_type, scope_id,
                           max_tokens, max_estimated_cost_usd,
                           reserved_tokens, consumed_tokens,
                           reserved_cost_usd, consumed_cost_usd, updated_at
                    FROM budget_pools
                    WHERE pool_id = %s
                    """,
                    (pool_id,),
                )
                row = cur.fetchone()
        return _row_to_pool(row) if row else None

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
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT pool_id, tenant_id, scope_type, scope_id,
                           max_tokens, max_estimated_cost_usd,
                           reserved_tokens, consumed_tokens,
                           reserved_cost_usd, consumed_cost_usd, updated_at
                    FROM budget_pools
                    WHERE pool_id = %s
                    FOR UPDATE
                    """,
                    (pool_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise DomainViolationError(
                        ErrorCode.NOT_FOUND,
                        f"Budget pool '{pool_id}' was not found.",
                    )
                pool = _row_to_pool(row)
                if pool.max_tokens is not None and (
                    pool.consumed_tokens + pool.reserved_tokens + tokens_requested > pool.max_tokens
                ):
                    return pool, None, False, "TOKEN_BUDGET_EXCEEDED"
                if pool.max_estimated_cost_usd is not None and (
                    pool.consumed_cost_usd + pool.reserved_cost_usd + cost_requested_usd
                    > pool.max_estimated_cost_usd + 1e-12
                ):
                    return pool, None, False, "COST_BUDGET_EXCEEDED"

                new_res_tok = pool.reserved_tokens + tokens_requested
                new_res_cost = round(pool.reserved_cost_usd + cost_requested_usd, 8)
                cur.execute(
                    """
                    UPDATE budget_pools
                    SET reserved_tokens = %(res_tok)s,
                        reserved_cost_usd = %(res_cost)s,
                        updated_at = %(now)s
                    WHERE pool_id = %(pool_id)s
                    RETURNING pool_id, tenant_id, scope_type, scope_id,
                              max_tokens, max_estimated_cost_usd,
                              reserved_tokens, consumed_tokens,
                              reserved_cost_usd, consumed_cost_usd, updated_at
                    """,
                    {
                        "res_tok": new_res_tok,
                        "res_cost": new_res_cost,
                        "now": now,
                        "pool_id": pool_id,
                    },
                )
                updated_pool_row = cur.fetchone()
                cur.execute(
                    """
                    INSERT INTO budget_reservations (
                        reservation_id, pool_id, run_id, tokens_reserved,
                        cost_reserved_usd, status, created_at
                    )
                    VALUES (
                        %(res_id)s, %(pool_id)s, %(run_id)s, %(tok_res)s,
                        %(cost_res)s, 'RESERVED', %(now)s
                    )
                    RETURNING reservation_id, pool_id, run_id, tokens_reserved, cost_reserved_usd,
                              status, settled_tokens, settled_cost_usd, created_at, settled_at
                    """,
                    {
                        "res_id": reservation_id,
                        "pool_id": pool_id,
                        "run_id": run_id,
                        "tok_res": tokens_requested,
                        "cost_res": round(cost_requested_usd, 8),
                        "now": now,
                    },
                )
                res_row = cur.fetchone()
        if updated_pool_row is None or res_row is None:  # pragma: no cover
            raise DomainViolationError(ErrorCode.DEPENDENCY_NOT_READY, "Failed to reserve pool budget.")
        return _row_to_pool(updated_pool_row), _row_to_reservation(res_row), True, "RESERVED"

    def settle_pool_budget_atomically(
        self,
        *,
        reservation_id: str,
        actual_tokens: int,
        actual_cost_usd: float,
        refund: bool,
        now: datetime,
    ) -> tuple[BudgetPool, BudgetReservation]:
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT reservation_id, pool_id, run_id, tokens_reserved, cost_reserved_usd,
                           status, settled_tokens, settled_cost_usd, created_at, settled_at
                    FROM budget_reservations
                    WHERE reservation_id = %s
                    FOR UPDATE
                    """,
                    (reservation_id,),
                )
                r_row = cur.fetchone()
                if r_row is None:
                    raise DomainViolationError(
                        ErrorCode.NOT_FOUND,
                        f"Budget reservation '{reservation_id}' was not found.",
                    )
                res = _row_to_reservation(r_row)
                cur.execute(
                    """
                    SELECT pool_id, tenant_id, scope_type, scope_id,
                           max_tokens, max_estimated_cost_usd,
                           reserved_tokens, consumed_tokens,
                           reserved_cost_usd, consumed_cost_usd, updated_at
                    FROM budget_pools
                    WHERE pool_id = %s
                    FOR UPDATE
                    """,
                    (res.pool_id,),
                )
                p_row = cur.fetchone()
                if p_row is None:  # pragma: no cover
                    raise DomainViolationError(ErrorCode.NOT_FOUND, f"Pool '{res.pool_id}' missing.")
                pool = _row_to_pool(p_row)
                if res.status != "RESERVED":
                    return pool, res

                settled_tok = 0 if refund else max(0, actual_tokens)
                settled_cost = 0.0 if refund else round(max(0.0, actual_cost_usd), 8)
                target_status = "REFUNDED" if refund else "SETTLED"
                cur.execute(
                    """
                    UPDATE budget_pools
                    SET reserved_tokens = GREATEST(0, reserved_tokens - %(tok_res)s),
                        consumed_tokens = consumed_tokens + %(settled_tok)s,
                        reserved_cost_usd = GREATEST(
                            0, ROUND((reserved_cost_usd - %(cost_res)s)::numeric, 8)
                        ),
                        consumed_cost_usd = ROUND(
                            (consumed_cost_usd + %(settled_cost)s)::numeric, 8
                        ),
                        updated_at = %(now)s
                    WHERE pool_id = %(pool_id)s
                    RETURNING pool_id, tenant_id, scope_type, scope_id,
                              max_tokens, max_estimated_cost_usd,
                              reserved_tokens, consumed_tokens,
                              reserved_cost_usd, consumed_cost_usd, updated_at
                    """,
                    {
                        "tok_res": res.tokens_reserved,
                        "settled_tok": settled_tok,
                        "cost_res": res.cost_reserved_usd,
                        "settled_cost": settled_cost,
                        "now": now,
                        "pool_id": pool.pool_id,
                    },
                )
                upd_pool_row = cur.fetchone()
                cur.execute(
                    """
                    UPDATE budget_reservations
                    SET status = %(status)s,
                        settled_tokens = %(settled_tok)s,
                        settled_cost_usd = %(settled_cost)s,
                        settled_at = %(now)s
                    WHERE reservation_id = %(res_id)s
                    RETURNING reservation_id, pool_id, run_id, tokens_reserved, cost_reserved_usd,
                              status, settled_tokens, settled_cost_usd, created_at, settled_at
                    """,
                    {
                        "status": target_status,
                        "settled_tok": settled_tok,
                        "settled_cost": settled_cost,
                        "now": now,
                        "res_id": res.reservation_id,
                    },
                )
                upd_res_row = cur.fetchone()
        if upd_pool_row is None or upd_res_row is None:  # pragma: no cover
            raise DomainViolationError(ErrorCode.DEPENDENCY_NOT_READY, "Failed to settle budget.")
        return _row_to_pool(upd_pool_row), _row_to_reservation(upd_res_row)

    def save_cost_anomaly(self, anomaly: CostAnomaly) -> CostAnomaly:
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO cost_anomalies (
                        anomaly_id, tenant_id, agent_profile_id, agent_profile_version,
                        anomaly_type, rule_version, severity, observed_value,
                        baseline_value, sample_count, reason, evidence_refs, detected_at
                    )
                    VALUES (
                        %(anomaly_id)s, %(tenant_id)s, %(pid)s, %(pver)s,
                        %(atype)s, %(rver)s, %(sev)s, %(obs)s,
                        %(base)s, %(sample_cnt)s, %(reason)s, %(ev_refs)s, %(detected_at)s
                    )
                    """,
                    {
                        "anomaly_id": anomaly.anomaly_id,
                        "tenant_id": anomaly.tenant_id,
                        "pid": anomaly.agent_profile_id,
                        "pver": anomaly.agent_profile_version,
                        "atype": anomaly.anomaly_type,
                        "rver": anomaly.rule_version,
                        "sev": anomaly.severity,
                        "obs": anomaly.observed_value,
                        "base": anomaly.baseline_value,
                        "sample_cnt": anomaly.sample_count,
                        "reason": anomaly.reason,
                        "ev_refs": Jsonb(list(anomaly.evidence_refs)),
                        "detected_at": anomaly.detected_at,
                    },
                )
        return anomaly

    def list_cost_anomalies(
        self,
        *,
        tenant_id: str,
        agent_profile_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[CostAnomaly], int]:
        params = {
            "tenant_id": tenant_id,
            "agent_profile_id": agent_profile_id,
            "limit": limit,
            "offset": offset,
        }
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT COUNT(*)
                    FROM cost_anomalies
                    WHERE tenant_id = %(tenant_id)s
                      AND (%(agent_profile_id)s::text IS NULL OR agent_profile_id = %(agent_profile_id)s)
                    """,
                    params,
                )
                cnt_row = cur.fetchone()
                total = int(cnt_row[0]) if cnt_row else 0
                cur.execute(
                    """
                    SELECT anomaly_id, tenant_id, agent_profile_id, agent_profile_version,
                           anomaly_type, rule_version, severity, observed_value,
                           baseline_value, sample_count, reason, evidence_refs, detected_at
                    FROM cost_anomalies
                    WHERE tenant_id = %(tenant_id)s
                      AND (%(agent_profile_id)s::text IS NULL OR agent_profile_id = %(agent_profile_id)s)
                    ORDER BY detected_at DESC, anomaly_id DESC
                    LIMIT %(limit)s OFFSET %(offset)s
                    """,
                    params,
                )
                rows = [_row_to_anomaly(r) for r in cur.fetchall()]
        return rows, total

    def save_recommendation(
        self, rec: OptimizationRecommendation
    ) -> OptimizationRecommendation:
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO optimization_recommendations (
                        rec_id, tenant_id, agent_profile_id, category, title,
                        evidence_refs, sample_count, observed_metrics, expected_effect,
                        confidence_note, uncertainty_note, requires_human_approval,
                        auto_applied, status, reviewed_by, review_reason,
                        created_at, reviewed_at
                    )
                    VALUES (
                        %(rec_id)s, %(tenant_id)s, %(pid)s, %(cat)s, %(title)s,
                        %(ev_refs)s, %(sample_cnt)s, %(obs_metrics)s, %(expected)s,
                        %(conf_note)s, %(unc_note)s, %(req_human)s,
                        %(auto_app)s, %(status)s, %(rev_by)s, %(rev_reason)s,
                        %(created_at)s, %(reviewed_at)s
                    )
                    """,
                    {
                        "rec_id": rec.rec_id,
                        "tenant_id": rec.tenant_id,
                        "pid": rec.agent_profile_id,
                        "cat": rec.category,
                        "title": rec.title,
                        "ev_refs": Jsonb(list(rec.evidence_refs)),
                        "sample_cnt": rec.sample_count,
                        "obs_metrics": Jsonb(_to_plain_json(dict(rec.observed_metrics))),
                        "expected": rec.expected_effect,
                        "conf_note": rec.confidence_note,
                        "unc_note": rec.uncertainty_note,
                        "req_human": rec.requires_human_approval,
                        "auto_app": rec.auto_applied,
                        "status": rec.status,
                        "rev_by": rec.reviewed_by,
                        "rev_reason": rec.review_reason,
                        "created_at": rec.created_at,
                        "reviewed_at": rec.reviewed_at,
                    },
                )
        return rec

    def get_recommendation(self, rec_id: str) -> OptimizationRecommendation | None:
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT rec_id, tenant_id, agent_profile_id, category, title,
                           evidence_refs, sample_count, observed_metrics, expected_effect,
                           confidence_note, uncertainty_note, requires_human_approval,
                           auto_applied, status, reviewed_by, review_reason,
                           created_at, reviewed_at
                    FROM optimization_recommendations
                    WHERE rec_id = %s
                    """,
                    (rec_id,),
                )
                row = cur.fetchone()
        return _row_to_recommendation(row) if row else None

    def update_recommendation_decision(
        self,
        *,
        rec_id: str,
        status: str,
        reviewed_by: str,
        review_reason: str,
        reviewed_at: datetime,
    ) -> OptimizationRecommendation:
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT rec_id, tenant_id, agent_profile_id, category, title,
                           evidence_refs, sample_count, observed_metrics, expected_effect,
                           confidence_note, uncertainty_note, requires_human_approval,
                           auto_applied, status, reviewed_by, review_reason,
                           created_at, reviewed_at
                    FROM optimization_recommendations
                    WHERE rec_id = %s
                    FOR UPDATE
                    """,
                    (rec_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise DomainViolationError(
                        ErrorCode.NOT_FOUND,
                        f"Recommendation '{rec_id}' was not found.",
                    )
                existing = _row_to_recommendation(row)
                if existing.status != RecommendationStatus.PENDING_REVIEW.value:
                    raise DomainViolationError(
                        ErrorCode.CONFLICT,
                        f"Recommendation '{rec_id}' already decided ({existing.status}).",
                    )
                cur.execute(
                    """
                    UPDATE optimization_recommendations
                    SET status = %(status)s,
                        reviewed_by = %(rev_by)s,
                        review_reason = %(rev_reason)s,
                        reviewed_at = %(reviewed_at)s
                    WHERE rec_id = %(rec_id)s
                    RETURNING rec_id, tenant_id, agent_profile_id, category, title,
                              evidence_refs, sample_count, observed_metrics, expected_effect,
                              confidence_note, uncertainty_note, requires_human_approval,
                              auto_applied, status, reviewed_by, review_reason,
                              created_at, reviewed_at
                    """,
                    {
                        "status": status,
                        "rev_by": reviewed_by,
                        "rev_reason": review_reason,
                        "reviewed_at": reviewed_at,
                        "rec_id": rec_id,
                    },
                )
                upd_row = cur.fetchone()
        if upd_row is None:  # pragma: no cover
            raise DomainViolationError(ErrorCode.DEPENDENCY_NOT_READY, "Failed to update recommendation.")
        return _row_to_recommendation(upd_row)

    def list_recommendations(
        self,
        *,
        tenant_id: str,
        agent_profile_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[OptimizationRecommendation], int]:
        params = {
            "tenant_id": tenant_id,
            "agent_profile_id": agent_profile_id,
            "status": status,
            "limit": limit,
            "offset": offset,
        }
        with db_transaction(self._pool) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT COUNT(*)
                    FROM optimization_recommendations
                    WHERE tenant_id = %(tenant_id)s
                      AND (%(agent_profile_id)s::text IS NULL OR agent_profile_id = %(agent_profile_id)s)
                      AND (%(status)s::text IS NULL OR status = %(status)s)
                    """,
                    params,
                )
                cnt_row = cur.fetchone()
                total = int(cnt_row[0]) if cnt_row else 0
                cur.execute(
                    """
                    SELECT rec_id, tenant_id, agent_profile_id, category, title,
                           evidence_refs, sample_count, observed_metrics, expected_effect,
                           confidence_note, uncertainty_note, requires_human_approval,
                           auto_applied, status, reviewed_by, review_reason,
                           created_at, reviewed_at
                    FROM optimization_recommendations
                    WHERE tenant_id = %(tenant_id)s
                      AND (%(agent_profile_id)s::text IS NULL OR agent_profile_id = %(agent_profile_id)s)
                      AND (%(status)s::text IS NULL OR status = %(status)s)
                    ORDER BY created_at DESC, rec_id DESC
                    LIMIT %(limit)s OFFSET %(offset)s
                    """,
                    params,
                )
                rows = [_row_to_recommendation(r) for r in cur.fetchall()]
        return rows, total
