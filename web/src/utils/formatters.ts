import type { ApiErrorDetail } from "../api/types";
import type { UiResourceState } from "../components";

export function formatNullableNumber(
  value: number | null | undefined,
  unit = "",
): string {
  if (value === null || value === undefined) {
    return "null (unmeasured)";
  }
  return unit ? `${value} ${unit}` : String(value);
}

export function formatNullableUsd(value: number | null | undefined): string {
  if (value === null || value === undefined) {
    return "null (unpriced / unknown)";
  }
  return `$${value.toFixed(6)} USD`;
}

export function formatApiErrorMessage(err: ApiErrorDetail): string {
  return err.correlation_id
    ? `[${err.code}] ${err.message} (corr: ${err.correlation_id})`
    : `[${err.code}] ${err.message}`;
}

export function riskTierTone(tier: string | null | undefined): UiResourceState {
  switch (tier) {
    case "LOW":
      return "ready";
    case "MEDIUM":
      return "stale";
    case "HIGH_CRITICAL":
      return "error";
    default:
      return "degraded";
  }
}

export function incidentStateTone(state: string): UiResourceState {
  switch (state) {
    case "RESOLVED":
      return "ready";
    case "CONTAINED":
      return "stale";
    case "TRIAGED":
      return "degraded";
    default:
      return "error";
  }
}

export function breakerStateTone(state: string): UiResourceState {
  switch (state) {
    case "CLOSED":
      return "ready";
    case "HALF_OPEN":
      return "stale";
    default:
      return "error";
  }
}

const KNOWN_CODE_LABELS: Record<string, string> = {
  HIGH_CRITICAL: "High / Critical",
  MEDIUM: "Medium",
  LOW: "Low",
  OBSERVED_ONLY: "Observed only",
  ONBOARDED_RUNTIME: "Onboarded runtime",
  NEEDS_REVIEW: "Needs review",
  ASSESSED: "Assessed",
  ACTIVE: "Active",
  RETIRED: "Retired",
  WAITING_FOR_APPROVAL: "Waiting for approval",
  NEEDS_RECONCILIATION: "Needs reconciliation",
  NEEDS_OPERATOR: "Needs operator",
  SUCCEEDED: "Succeeded",
  DENIED: "Denied",
  FAILED: "Failed",
  CANCELLED: "Cancelled",
  LIMIT_REACHED: "Limit reached",
  OUTCOME_UNKNOWN: "Outcome unknown",
  MISSING_TOKEN_USAGE: "Missing token usage",
  SYNTHETIC_FLEET_CAT: "Synthetic fleet catalog",
  CLOSED: "Closed",
  OPEN: "Open",
  HALF_OPEN: "Half-open",
};

export function humanizeCodeLabel(code: string | null | undefined): string {
  if (!code) return "Unknown";
  const mapped = KNOWN_CODE_LABELS[code];
  if (mapped) return mapped;
  return code
    .replace(/_/g, " ")
    .toLowerCase()
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export function formatProfileLabel(
  profileId: string,
  version?: number | null,
): string {
  const pretty = profileId
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
  return version !== null && version !== undefined
    ? `${pretty} (v${version})`
    : pretty;
}
