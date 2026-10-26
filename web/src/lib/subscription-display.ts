import type { SubscriptionPlanId, SubscriptionStateResponse } from "@/lib/api";

export type SubscriptionDisplayTone = "free" | "pro" | "unknown";
export type SubscriptionDisplayLabel =
  | "FREE"
  | "PRO"
  | "STANDARD"
  | "CUSTOM"
  | "EXTENDED"
  | "CHECKING"
  | "UNAVAILABLE";

export interface SubscriptionDisplay {
  tone: SubscriptionDisplayTone;
  label: SubscriptionDisplayLabel;
  accountLabel: string;
  actionLabel: "Upgrade" | "Manage" | "Plans";
  title: string;
}

export interface DailyCreditsDisplay {
  value: string;
  title: string;
}

const PAID_PLAN_NAMES: Record<Exclude<SubscriptionPlanId, "free">, string> = {
  pro: "Pro",
  standard: "Standard",
  custom: "Custom",
  extended: "Extended",
};

function formatCredits(value: number): string {
  return value.toLocaleString("en-US", { maximumFractionDigits: 3 });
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

  if (state.plan === "free") {
    return {
      tone: "free",
      label: "FREE",
      accountLabel: "Free",
      actionLabel: "Upgrade",
      title: "Free plan",
    };
  }

  const planName = PAID_PLAN_NAMES[state.plan];
  const expiry = state.current_period_end && Number.isFinite(state.current_period_end)
    ? new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(new Date(state.current_period_end * 1000))
    : null;

  return {
    tone: "pro",
    label: state.plan.toUpperCase() as Exclude<SubscriptionDisplayLabel, "FREE" | "CHECKING" | "UNAVAILABLE">,
    accountLabel: planName,
    actionLabel: "Manage",
    title: expiry ? `${planName} plan active until ${expiry}` : `${planName} plan active`,
  };
}

export function getDailyCreditsDisplay(
  state: SubscriptionStateResponse | null,
  loaded: boolean,
): DailyCreditsDisplay {
  if (!loaded) {
    return { value: "…", title: "Updating daily credits" };
  }

  if (!state) {
    return { value: "—", title: "Daily credits could not be loaded" };
  }

  const daily = state.credit_usage.daily;
  if (daily.limit_credits === null || daily.remaining_credits === null) {
    return { value: "—", title: "Daily credits are not metered on this plan" };
  }

  const remaining = Math.max(0, daily.remaining_credits);
  const value = formatCredits(remaining);
  return {
    value,
    title: `${value} of ${formatCredits(daily.limit_credits)} daily credits remaining`,
  };
}
