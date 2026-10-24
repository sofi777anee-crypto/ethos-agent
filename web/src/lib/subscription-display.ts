import type { SubscriptionStateResponse } from "@/lib/api";

export type SubscriptionDisplayTone = "free" | "pro" | "unknown";

export interface SubscriptionDisplay {
  tone: SubscriptionDisplayTone;
  label: "FREE" | "PRO" | "CHECKING" | "UNAVAILABLE";
  accountLabel: string;
  actionLabel: "Upgrade" | "Manage" | "Plans";
  title: string;
}

export function getSubscriptionDisplay(
  state: SubscriptionStateResponse | null,
  loaded: boolean,
): SubscriptionDisplay {
  if (!loaded) {
    return {
      tone: "unknown",
      label: "CHECKING",
      accountLabel: "Checking…",
      actionLabel: "Plans",
      title: "Checking subscription status",
    };
  }

  if (!state) {
    return {
      tone: "unknown",
      label: "UNAVAILABLE",
      accountLabel: "Plan unavailable",
      actionLabel: "Plans",
      title: "Subscription status could not be loaded",
    };
  }

  if (state.plan === "pro") {
    const periodEnd = state.current_period_end;
    const expiry = periodEnd && Number.isFinite(periodEnd)
      ? new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(new Date(periodEnd * 1000))
      : null;

    return {
      tone: "pro",
      label: "PRO",
      accountLabel: "Pro",
      actionLabel: "Manage",
      title: expiry ? `Pro plan active until ${expiry}` : "Pro plan active",
    };
  }

  return {
    tone: "free",
    label: "FREE",
    accountLabel: "Free",
    actionLabel: "Upgrade",
    title: "Free plan",
  };
}
