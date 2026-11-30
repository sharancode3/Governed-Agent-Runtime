import type { ApprovalState } from "../api/types";

export const ALL_APPROVAL_STATES: readonly ApprovalState[] = [
  "PENDING",
  "APPROVED",
  "REJECTED",
  "EXPIRED",
  "INVALIDATED",
] as const;

export interface ApprovalStateDescription {
  label: string;
  userText: string;
  tone: "ready" | "stale" | "error";
}

export const APPROVAL_STATE_DESCRIPTIONS: Record<
  ApprovalState,
  ApprovalStateDescription
> = {
  PENDING: {
    label: "PENDING",
    userText: "Awaiting one-time human review; action has not executed.",
    tone: "stale",
  },
  APPROVED: {
    label: "APPROVED",
    userText:
      "Approval decision recorded; backend revalidation determines execution.",
    tone: "ready",
  },
  REJECTED: {
    label: "REJECTED",
    userText: "Human reviewer rejected this action; it was not performed.",
    tone: "error",
  },
  EXPIRED: {
    label: "EXPIRED",
    userText: "Approval window expired before decision or dispatch.",
    tone: "error",
  },
  INVALIDATED: {
    label: "INVALIDATED",
    userText:
      "Approval invalidated due to changed target state, cancellation, or profile change.",
    tone: "error",
  },
};

export function getApprovalStateDescription(
  status: string,
): ApprovalStateDescription {
  if (Object.prototype.hasOwnProperty.call(APPROVAL_STATE_DESCRIPTIONS, status)) {
    return APPROVAL_STATE_DESCRIPTIONS[status as ApprovalState];
  }
  return {
    label: status,
    userText: `Backend reported approval state: ${status}`,
    tone: "stale",
  };
}

export function isApprovalPastExpiry(expiresAt: string): boolean {
  const ms = Date.parse(expiresAt);
  if (Number.isNaN(ms)) {
    return false;
  }
  return Date.now() >= ms;
}

export function formatMinorCurrencyHint(
  args: Record<string, unknown>,
): string | null {
  const amount = args.amount_minor;
  const currency = args.currency;
  if (typeof amount === "number" && Number.isInteger(amount) && typeof currency === "string") {
    return `${amount} minor units (${(amount / 100).toFixed(2)} ${currency})`;
  }
  return null;
}
