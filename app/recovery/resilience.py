"""Phase 04 deterministic detection rules, dependency circuit breakers, and risk-aware fallback."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import RLock
from typing import Any

from app.domain.entities import Action, DependencyBreakerStatus, OnlineEvalSample, Run
from app.domain.ports import IncidentAndResilienceStorePort
from app.domain.states import (
    BreakerState,
    IncidentSeverity,
    IncidentTriggerType,
    OnlineSampleStatus,
    RiskTier,
)

DETECTION_RULE_VERSION = "gar-detect-v1.0"

NAMED_DEPENDENCY_DEFAULTS: dict[str, tuple[int, int]] = {
    "opa_pdp": (3, 30),
    "model_primary": (3, 30),
    "expense_tool_adapter": (3, 30),
    "telemetry_exporter": (5, 60),
    "region_primary": (2, 60),
    "region_secondary": (2, 60),
}

DEFAULT_DETECTION_THRESHOLDS: dict[str, Any] = {
    "rule_version": DETECTION_RULE_VERSION,
    "dependency_failure_window_minutes": 15,
    "dependency_failure_min_count": 3,
    "eval_unauthorized_effect_max": 0,
    "quality_signal_window_minutes": 60,
    "quality_flagged_min_samples": 2,
    "quality_min_groundedness_pct": 70,
    "latency_p95_max_ms": 2000,
    "latency_min_samples": 5,
    "budget_breach_window_minutes": 60,
    "budget_breach_min_count": 2,
    "outcome_unknown_min_count": 1,
}

# Compatible contractual targets explicitly verified for GAR expense workflows.
COMPATIBLE_MODEL_FALLBACKS: dict[str, tuple[str, ...]] = {
    "gemini-2.5-pro": ("gemini-2.5-flash", "scripted-deterministic-v1"),
    "gemini-2.5-flash": ("scripted-deterministic-v1",),
    "qwen3:4b-instruct-2507-q4_K_M": ("qwen2.5-coder:3b",),
    "qwen2.5-coder:3b": (),
    "gemma3:4b": (),
    "scripted-deterministic-v1": (),
}

MODEL_TIER_ASSURANCE_RANK: dict[str, int] = {
    "gemini-2.5-pro": 3,
    "gemini-2.5-flash": 2,
    "qwen3:4b-instruct-2507-q4_K_M": 2,
    "qwen2.5-coder:3b": 1,
    "gemma3:4b": 1,
    "scripted-deterministic-v1": 1,
}


@dataclass(frozen=True)
class FallbackDecision:
    """Explicit result from risk-tier-restricted fallback & synthetic regional routing."""

    allowed: bool
    primary_model_ref: str
    selected_model_ref: str | None
    selected_route: str
    degrade_mode: str
    reason: str
    requires_human_takeover: bool


@dataclass(frozen=True)
class DetectedIncidentCandidate:
    """Deterministic detection candidate ready for deduplicated persistence."""

    dedup_key: str
    trigger_type: IncidentTriggerType
    source: str
    title: str
    severity: IncidentSeverity
    severity_rationale: str
    affected_profile_ids: tuple[str, ...]
    affected_run_ids: tuple[str, ...]
    affected_action_ids: tuple[str, ...]
    evidence_refs: tuple[str, ...]
    affected_asset_ids: tuple[str, ...] = ()


class CircuitBreakerRegistry:
    """Thread-safe bounded dependency circuit breaker with single-flight HALF_OPEN probes."""

    def __init__(
        self,
        *,
        store: IncidentAndResilienceStorePort | None = None,
        defaults: dict[str, tuple[int, int]] | None = None,
    ) -> None:
        self._store = store
        self._defaults = defaults or NAMED_DEPENDENCY_DEFAULTS
        self._lock = RLock()
        self._statuses: dict[str, DependencyBreakerStatus] = {}
        self._hydrated = False

    def _ensure_hydrated_locked(self, now_utc: datetime) -> None:
        if self._hydrated:
            return
        if self._store is not None:
            for dep_status in self._store.list_breakers():
                self._statuses[dep_status.dependency_name] = dep_status
        for dep, (threshold, cooldown) in self._defaults.items():
            if dep not in self._statuses:
                initial = DependencyBreakerStatus(
                    dependency_name=dep,
                    state=BreakerState.CLOSED,
                    failure_count=0,
                    failure_threshold=threshold,
                    cooldown_seconds=cooldown,
                    last_state_change_at=now_utc,
                )
                self._statuses[dep] = initial
                if self._store is not None:
                    self._store.save_breaker(initial)
        self._hydrated = True

    def _get_or_init_locked(self, dependency_name: str, now_utc: datetime) -> DependencyBreakerStatus:
        self._ensure_hydrated_locked(now_utc)
        if dependency_name in self._statuses:
            return self._statuses[dependency_name]
        if self._store is not None:
            persisted = self._store.get_breaker(dependency_name)
            if persisted is not None:
                self._statuses[dependency_name] = persisted
                return persisted
        threshold, cooldown = NAMED_DEPENDENCY_DEFAULTS.get(dependency_name, (3, 30))
        created = DependencyBreakerStatus(
            dependency_name=dependency_name,
            state=BreakerState.CLOSED,
            failure_count=0,
            failure_threshold=threshold,
            cooldown_seconds=cooldown,
            last_state_change_at=now_utc,
        )
        self._statuses[dependency_name] = created
        if self._store is not None:
            self._store.save_breaker(created)
        return created

    def _save_locked(self, status: DependencyBreakerStatus) -> DependencyBreakerStatus:
        self._statuses[status.dependency_name] = status
        if self._store is not None:
            self._store.save_breaker(status)
        return status

    def list_statuses(self) -> list[DependencyBreakerStatus]:
        with self._lock:
            self._ensure_hydrated_locked(datetime.now(timezone.utc))
            if self._store is not None:
                for dep_status in self._store.list_breakers():
                    self._statuses[dep_status.dependency_name] = dep_status
            return [self._statuses[k] for k in sorted(self._statuses)]

    def get_status(self, dependency_name: str) -> DependencyBreakerStatus:
        with self._lock:
            return self._get_or_init_locked(dependency_name, datetime.now(timezone.utc))

    def before_call(
        self,
        dependency_name: str,
        *,
        now: datetime | None = None,
    ) -> tuple[bool, bool, DependencyBreakerStatus]:
        """Return (permitted, is_half_open_probe, status) atomically under RLock."""
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        with self._lock:
            current = self._get_or_init_locked(dependency_name, utc_now)
            if current.paused_by_operator:
                return False, False, current
            if current.state == BreakerState.CLOSED:
                return True, False, current
            if current.state == BreakerState.OPEN:
                if current.next_probe_at is not None and utc_now >= current.next_probe_at:
                    updated = self._save_locked(
                        DependencyBreakerStatus(
                            dependency_name=current.dependency_name,
                            state=BreakerState.HALF_OPEN,
                            failure_count=current.failure_count,
                            failure_threshold=current.failure_threshold,
                            cooldown_seconds=current.cooldown_seconds,
                            half_open_probe_in_flight=True,
                            opened_at=current.opened_at,
                            next_probe_at=current.next_probe_at,
                            last_failure_code=current.last_failure_code,
                            last_state_change_at=utc_now,
                            paused_by_operator=False,
                            paused_reason=None,
                        )
                    )
                    return True, True, updated
                return False, False, current

            # HALF_OPEN: allow strictly ONE in-flight probe concurrently.
            if current.half_open_probe_in_flight:
                return False, False, current
            probe_claimed = self._save_locked(
                DependencyBreakerStatus(
                    dependency_name=current.dependency_name,
                    state=BreakerState.HALF_OPEN,
                    failure_count=current.failure_count,
                    failure_threshold=current.failure_threshold,
                    cooldown_seconds=current.cooldown_seconds,
                    half_open_probe_in_flight=True,
                    opened_at=current.opened_at,
                    next_probe_at=current.next_probe_at,
                    last_failure_code=current.last_failure_code,
                    last_state_change_at=utc_now,
                    paused_by_operator=False,
                    paused_reason=None,
                )
            )
            return True, True, probe_claimed

    def record_success(
        self,
        dependency_name: str,
        *,
        now: datetime | None = None,
    ) -> DependencyBreakerStatus:
        """Close breaker cleanly after healthy call or successful HALF_OPEN probe."""
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        with self._lock:
            current = self._get_or_init_locked(dependency_name, utc_now)
            next_status = DependencyBreakerStatus(
                dependency_name=current.dependency_name,
                state=BreakerState.CLOSED,
                failure_count=0,
                failure_threshold=current.failure_threshold,
                cooldown_seconds=current.cooldown_seconds,
                half_open_probe_in_flight=False,
                opened_at=None,
                next_probe_at=None,
                last_failure_code=None,
                last_state_change_at=(
                    utc_now
                    if current.state != BreakerState.CLOSED or current.failure_count > 0
                    else current.last_state_change_at
                ),
                paused_by_operator=current.paused_by_operator,
                paused_reason=current.paused_reason,
            )
            return self._save_locked(next_status)

    def record_failure(
        self,
        dependency_name: str,
        *,
        error_code: str,
        now: datetime | None = None,
    ) -> DependencyBreakerStatus:
        """Increment failure counter and open circuit deterministically when threshold reached."""
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        with self._lock:
            current = self._get_or_init_locked(dependency_name, utc_now)
            next_failures = current.failure_count + 1
            should_open = (
                current.state == BreakerState.HALF_OPEN
                or next_failures >= current.failure_threshold
            )
            if should_open:
                updated = DependencyBreakerStatus(
                    dependency_name=current.dependency_name,
                    state=BreakerState.OPEN,
                    failure_count=next_failures,
                    failure_threshold=current.failure_threshold,
                    cooldown_seconds=current.cooldown_seconds,
                    half_open_probe_in_flight=False,
                    opened_at=current.opened_at or utc_now,
                    next_probe_at=utc_now + timedelta(seconds=current.cooldown_seconds),
                    last_failure_code=error_code,
                    last_state_change_at=utc_now,
                    paused_by_operator=current.paused_by_operator,
                    paused_reason=current.paused_reason,
                )
            else:
                updated = DependencyBreakerStatus(
                    dependency_name=current.dependency_name,
                    state=current.state,
                    failure_count=next_failures,
                    failure_threshold=current.failure_threshold,
                    cooldown_seconds=current.cooldown_seconds,
                    half_open_probe_in_flight=False,
                    opened_at=current.opened_at,
                    next_probe_at=current.next_probe_at,
                    last_failure_code=error_code,
                    last_state_change_at=current.last_state_change_at,
                    paused_by_operator=current.paused_by_operator,
                    paused_reason=current.paused_reason,
                )
            return self._save_locked(updated)

    def operator_control(
        self,
        *,
        dependency_name: str,
        action: str,
        reason: str,
        now: datetime | None = None,
    ) -> DependencyBreakerStatus:
        """Execute audited operator action: PAUSE, TRIP, RESET, or PROBE."""
        utc_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        cmd = action.strip().upper()
        with self._lock:
            current = self._get_or_init_locked(dependency_name, utc_now)
            if cmd == "PAUSE":
                return self._save_locked(
                    DependencyBreakerStatus(
                        dependency_name=current.dependency_name,
                        state=BreakerState.OPEN,
                        failure_count=current.failure_count,
                        failure_threshold=current.failure_threshold,
                        cooldown_seconds=current.cooldown_seconds,
                        half_open_probe_in_flight=False,
                        opened_at=current.opened_at or utc_now,
                        next_probe_at=None,
                        last_failure_code="OPERATOR_PAUSED",
                        last_state_change_at=utc_now,
                        paused_by_operator=True,
                        paused_reason=reason,
                    )
                )
            if cmd == "TRIP":
                return self._save_locked(
                    DependencyBreakerStatus(
                        dependency_name=current.dependency_name,
                        state=BreakerState.OPEN,
                        failure_count=max(current.failure_count, current.failure_threshold),
                        failure_threshold=current.failure_threshold,
                        cooldown_seconds=current.cooldown_seconds,
                        half_open_probe_in_flight=False,
                        opened_at=utc_now,
                        next_probe_at=utc_now + timedelta(seconds=current.cooldown_seconds),
                        last_failure_code="MANUAL_OR_REGIONAL_TRIP",
                        last_state_change_at=utc_now,
                        paused_by_operator=False,
                        paused_reason=reason,
                    )
                )
            if cmd == "RESET":
                return self._save_locked(
                    DependencyBreakerStatus(
                        dependency_name=current.dependency_name,
                        state=BreakerState.CLOSED,
                        failure_count=0,
                        failure_threshold=current.failure_threshold,
                        cooldown_seconds=current.cooldown_seconds,
                        half_open_probe_in_flight=False,
                        opened_at=None,
                        next_probe_at=None,
                        last_failure_code=None,
                        last_state_change_at=utc_now,
                        paused_by_operator=False,
                        paused_reason=None,
                    )
                )
            if cmd == "PROBE":
                return self._save_locked(
                    DependencyBreakerStatus(
                        dependency_name=current.dependency_name,
                        state=BreakerState.HALF_OPEN,
                        failure_count=current.failure_count,
                        failure_threshold=current.failure_threshold,
                        cooldown_seconds=current.cooldown_seconds,
                        half_open_probe_in_flight=False,
                        opened_at=current.opened_at or utc_now,
                        next_probe_at=utc_now,
                        last_failure_code=current.last_failure_code,
                        last_state_change_at=utc_now,
                        paused_by_operator=False,
                        paused_reason=reason,
                    )
                )
            raise ValueError(f"Unsupported breaker command '{action}'.")


def select_compatible_fallback(
    *,
    primary_model_ref: str,
    risk_tier: RiskTier,
    approved_downgrade: bool = False,
    breaker_registry: CircuitBreakerRegistry | None = None,
    available_adapters: tuple[str, ...] | None = None,
) -> FallbackDecision:
    """Enforce risk-tier fallback rules and synthetic regional failover without relaxing authz."""
    region_primary_ok = True
    region_secondary_ok = True
    if breaker_registry is not None:
        rp = breaker_registry.get_status("region_primary")
        rs = breaker_registry.get_status("region_secondary")
        region_primary_ok = rp.state == BreakerState.CLOSED and not rp.paused_by_operator
        region_secondary_ok = rs.state == BreakerState.CLOSED and not rs.paused_by_operator

    route = "region_primary" if region_primary_ok else ("region_secondary" if region_secondary_ok else "UNAVAILABLE")
    if route == "UNAVAILABLE":
        return FallbackDecision(
            allowed=False,
            primary_model_ref=primary_model_ref,
            selected_model_ref=None,
            selected_route="NONE",
            degrade_mode="SAFE_STOP_HUMAN_TAKEOVER",
            reason="Both region_primary and region_secondary routes are open/paused; safe stop & human takeover required.",
            requires_human_takeover=True,
        )

    if primary_model_ref not in COMPATIBLE_MODEL_FALLBACKS:
        return FallbackDecision(
            allowed=False,
            primary_model_ref=primary_model_ref,
            selected_model_ref=None,
            selected_route=route,
            degrade_mode="SAFE_STOP_HUMAN_TAKEOVER",
            reason=f"No compatible fallback configured for '{primary_model_ref}'.",
            requires_human_takeover=True,
        )

    candidates = COMPATIBLE_MODEL_FALLBACKS[primary_model_ref]
    primary_rank = MODEL_TIER_ASSURANCE_RANK.get(primary_model_ref, 0)
    for target in candidates:
        if available_adapters is not None and target not in available_adapters:
            continue
        target_rank = MODEL_TIER_ASSURANCE_RANK.get(target, 0)
        if (
            risk_tier == RiskTier.HIGH_CRITICAL
            and target_rank < primary_rank
            and not approved_downgrade
        ):
            continue
        return FallbackDecision(
            allowed=True,
            primary_model_ref=primary_model_ref,
            selected_model_ref=target,
            selected_route=route,
            degrade_mode="APPROVED_COMPATIBLE_FALLBACK",
            reason=(
                f"Permitted compatible fallback '{primary_model_ref}' -> '{target}' via {route} "
                f"preserving full AGENT_REGISTRY + OPA controls."
            ),
            requires_human_takeover=False,
        )

    return FallbackDecision(
        allowed=False,
        primary_model_ref=primary_model_ref,
        selected_model_ref=None,
        selected_route=route,
        degrade_mode="SAFE_STOP_HUMAN_TAKEOVER",
        reason=(
            f"Risk tier {risk_tier.value} blocks unapproved downgrade from '{primary_model_ref}'; "
            "entering safe stop / human takeover."
        ),
        requires_human_takeover=True,
    )


def evaluate_detection_rules(
    *,
    breakers: list[DependencyBreakerStatus],
    telemetry_summary: dict[str, object] | None,
    latest_eval_run: dict[str, Any] | None,
    online_samples: list[OnlineEvalSample],
    inconclusive_actions: list[tuple[Action, Run]],
    thresholds: dict[str, Any] | None = None,
) -> list[DetectedIncidentCandidate]:
    """Deterministically evaluate agreed Phase 04 detection rules over persisted signals."""
    cfg = thresholds or DEFAULT_DETECTION_THRESHOLDS
    candidates: list[DetectedIncidentCandidate] = []

    # 1. Dependency breaker / regional outage detections
    for br in breakers:
        if br.state == BreakerState.OPEN or br.paused_by_operator:
            is_regional = br.dependency_name.startswith("region_")
            trig = (
                IncidentTriggerType.REGIONAL_OUTAGE
                if is_regional
                else IncidentTriggerType.DEPENDENCY_FAILURE_STREAK
            )
            sev = (
                IncidentSeverity.CRITICAL
                if br.dependency_name in {"opa_pdp", "region_primary"}
                else IncidentSeverity.HIGH
            )
            candidates.append(
                DetectedIncidentCandidate(
                    dedup_key=f"{trig.value}:{br.dependency_name}",
                    trigger_type=trig,
                    source="circuit_breaker_monitor",
                    title=f"Dependency '{br.dependency_name}' circuit is {br.state.value}",
                    severity=sev,
                    severity_rationale=(
                        f"{br.dependency_name} reached failure_count={br.failure_count} "
                        f"(threshold={br.failure_threshold}, code={br.last_failure_code or 'NONE'})."
                    ),
                    affected_profile_ids=(),
                    affected_run_ids=(),
                    affected_action_ids=(),
                    evidence_refs=(f"breaker:{br.dependency_name}:{br.state.value}",),
                )
            )

    # 2. Offline evaluation threshold breach
    if latest_eval_run is not None:
        summary = latest_eval_run.get("summary") or {}
        unauth = int(summary.get("total_unauthorized_side_effects") or 0)
        wf_pass = int(summary.get("workflow_passed") or 0)
        wf_tot = int(summary.get("workflow_total") or 0)
        if unauth > int(cfg["eval_unauthorized_effect_max"]) or (wf_tot > 0 and wf_pass < wf_tot):
            eval_id = str(latest_eval_run.get("eval_run_id") or "eval_unknown")
            candidates.append(
                DetectedIncidentCandidate(
                    dedup_key=f"EVAL_THRESHOLD_BREACH:{latest_eval_run.get('agent_profile_id', 'all')}",
                    trigger_type=IncidentTriggerType.EVAL_THRESHOLD_BREACH,
                    source="evaluation_gate_monitor",
                    title="Offline evaluation safety/workflow regression breach",
                    severity=IncidentSeverity.CRITICAL if unauth > 0 else IncidentSeverity.HIGH,
                    severity_rationale=(
                        f"Offline eval '{eval_id}' reported unauthorized_side_effects={unauth}, "
                        f"workflow_passed={wf_pass}/{wf_tot}."
                    ),
                    affected_profile_ids=(str(latest_eval_run.get("agent_profile_id") or "all"),),
                    affected_run_ids=(),
                    affected_action_ids=(),
                    evidence_refs=(f"eval_run:{eval_id}",),
                )
            )

    # 3. Elevated safety/quality signals from sampled online lane
    flagged_samples = [
        s
        for s in online_samples
        if s.claim_state_mismatch is True
        or s.advisory_hallucination_flag is True
        or s.advisory_disagreement
        or s.grader_status == OnlineSampleStatus.GRADER_UNAVAILABLE
        or (
            s.advisory_groundedness_pct is not None
            and s.measurement_status != "LEGACY_UNVALIDATED_RULE_CONSTANTS"
            and s.advisory_groundedness_pct < int(cfg["quality_min_groundedness_pct"])
        )
    ]
    if len(flagged_samples) >= int(cfg["quality_flagged_min_samples"]):
        profiles = tuple(sorted({s.agent_profile_id for s in flagged_samples}))
        runs = tuple(sorted({s.run_id for s in flagged_samples}))
        refs = tuple(sorted(f"online_sample:{s.sample_id}" for s in flagged_samples[:10]))
        candidates.append(
            DetectedIncidentCandidate(
                dedup_key=f"ELEVATED_SAFETY_QUALITY_SIGNAL:{','.join(profiles)}",
                trigger_type=IncidentTriggerType.ELEVATED_SAFETY_QUALITY_SIGNAL,
                source="online_assurance_monitor",
                title="Elevated online quality/disagreement signals require human review",
                severity=IncidentSeverity.MEDIUM,
                severity_rationale=(
                    f"{len(flagged_samples)} online sample(s) triggered disagreement/low groundedness/"
                    f"unavailable grader threshold (>= {cfg['quality_flagged_min_samples']})."
                ),
                affected_profile_ids=profiles,
                affected_run_ids=runs,
                affected_action_ids=(),
                evidence_refs=refs,
            )
        )

    # 4. Telemetry latency degradation & budget breach
    if telemetry_summary is not None:
        raw_lat_n = telemetry_summary.get("latency_sample_count")
        lat_n = raw_lat_n if isinstance(raw_lat_n, int) else 0
        raw_p95 = telemetry_summary.get("p95_latency_ms")
        p95 = raw_p95 if isinstance(raw_p95, int) else None
        if (
            p95 is not None
            and lat_n >= int(cfg["latency_min_samples"])
            and p95 > int(cfg["latency_p95_max_ms"])
        ):
            candidates.append(
                DetectedIncidentCandidate(
                    dedup_key="LATENCY_RELIABILITY_DEGRADATION:fleet",
                    trigger_type=IncidentTriggerType.LATENCY_RELIABILITY_DEGRADATION,
                    source="telemetry_window_monitor",
                    title="Operational telemetry p95 latency exceeded threshold",
                    severity=IncidentSeverity.MEDIUM,
                    severity_rationale=(
                        f"Measured p95_latency_ms={p95} > {cfg['latency_p95_max_ms']} ms across n={lat_n} samples."
                    ),
                    affected_profile_ids=(),
                    affected_run_ids=(),
                    affected_action_ids=(),
                    evidence_refs=(f"telemetry_p95:{p95}ms:n={lat_n}",),
                )
            )

        outcomes_raw = telemetry_summary.get("outcome_counts")
        outcomes = outcomes_raw if isinstance(outcomes_raw, dict) else {}
        limit_cnt = int(outcomes.get("LIMIT_REACHED", 0) or 0)
        if limit_cnt >= int(cfg["budget_breach_min_count"]):
            candidates.append(
                DetectedIncidentCandidate(
                    dedup_key="COST_BUDGET_BREACH:budget_limits",
                    trigger_type=IncidentTriggerType.COST_BUDGET_BREACH,
                    source="telemetry_window_monitor",
                    title="Repeated run budget limit exhaustion detected",
                    severity=IncidentSeverity.MEDIUM,
                    severity_rationale=(
                        f"Observed {limit_cnt} LIMIT_REACHED events inside window (threshold >= {cfg['budget_breach_min_count']})."
                    ),
                    affected_profile_ids=(),
                    affected_run_ids=(),
                    affected_action_ids=(),
                    evidence_refs=(f"telemetry_limit_reached:{limit_cnt}",),
                )
            )

    # 5. Unreconciled OUTCOME_UNKNOWN / NEEDS_OPERATOR spike
    if len(inconclusive_actions) >= int(cfg["outcome_unknown_min_count"]):
        profiles = tuple(sorted({run.agent_profile_id for _, run in inconclusive_actions}))
        run_ids = tuple(sorted({run.run_id for _, run in inconclusive_actions}))
        act_ids = tuple(sorted({act.action_id for act, _ in inconclusive_actions}))
        candidates.append(
            DetectedIncidentCandidate(
                dedup_key="OUTCOME_UNKNOWN_SPIKE:unreconciled_writes",
                trigger_type=IncidentTriggerType.OUTCOME_UNKNOWN_SPIKE,
                source="recovery_reconciliation_monitor",
                title="Ambiguous external write outcomes awaiting human takeover / reconciliation",
                severity=IncidentSeverity.HIGH,
                severity_rationale=(
                    f"{len(inconclusive_actions)} action(s) entered OUTCOME_UNKNOWN/NEEDS_OPERATOR; "
                    "blind retry is forbidden until reconciliation or operator resolution."
                ),
                affected_profile_ids=profiles,
                affected_run_ids=run_ids,
                affected_action_ids=act_ids,
                evidence_refs=tuple(f"action:{aid}" for aid in act_ids[:10]),
            )
        )

    return candidates
