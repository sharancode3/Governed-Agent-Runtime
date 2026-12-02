"""Recovery scanner, deterministic detection rules, circuit breakers, and fallback routing."""

from __future__ import annotations

from app.recovery.resilience import (
    COMPATIBLE_MODEL_FALLBACKS,
    DEFAULT_DETECTION_THRESHOLDS,
    DETECTION_RULE_VERSION,
    NAMED_DEPENDENCY_DEFAULTS,
    CircuitBreakerRegistry,
    DetectedIncidentCandidate,
    FallbackDecision,
    evaluate_detection_rules,
    select_compatible_fallback,
)
from app.recovery.service import RecoveryReport, RecoveryService

__all__ = [
    "COMPATIBLE_MODEL_FALLBACKS",
    "DEFAULT_DETECTION_THRESHOLDS",
    "DETECTION_RULE_VERSION",
    "NAMED_DEPENDENCY_DEFAULTS",
    "CircuitBreakerRegistry",
    "DetectedIncidentCandidate",
    "FallbackDecision",
    "RecoveryReport",
    "RecoveryService",
    "evaluate_detection_rules",
    "select_compatible_fallback",
]
