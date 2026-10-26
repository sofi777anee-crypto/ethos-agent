import { describe, expect, it } from "vitest";
import type { SubscriptionStateResponse } from "@/lib/api";
import { getDailyCreditsDisplay, getSubscriptionDisplay } from "@/lib/subscription-display";

const freeState: SubscriptionStateResponse = {
  subject_id: "user:test",
  subject_type: "user",
  plan: "free",
  status: "active",
  source: "default",
  provider: null,
  current_period_start: null,
  current_period_end: null,
  updated_at: 0,
  features: [],
  limits: {},
  usage: {},
  credit_usage: {
    credit_value_usd: 0.001,
    daily: { used_credits: 0, reserved_credits: 0, limit_credits: 300, remaining_credits: 300, used_usd: 0, reserved_usd: 0, limit_usd: 0.3 },
    monthly: { used_credits: 0, reserved_credits: 0, limit_credits: null, remaining_credits: 0, used_usd: 0, reserved_usd: 0, limit_usd: null },
    estimated_events_daily: 0,
    estimated_events_monthly: 0,
    daily_window_start: 0,
    monthly_window_start: 0,
    metering_policy: "",
  },
  payment_configured: false,
  payment_note: "",
};

describe("getSubscriptionDisplay", () => {
  it("shows a checking state while the subscription request is pending", () => {
    expect(getSubscriptionDisplay(null, false)).toMatchObject({
      label: "CHECKING",
      actionLabel: "Plans",
      tone: "unknown",
    });
  });

  it("does not misreport an unavailable response as Free", () => {
    expect(getSubscriptionDisplay(null, true)).toMatchObject({
      label: "UNAVAILABLE",
      accountLabel: "Plan unavailable",
      tone: "unknown",
    });
  });

  it("shows Free with an upgrade action", () => {
    expect(getSubscriptionDisplay(freeState, true)).toMatchObject({
      label: "FREE",
      accountLabel: "Free",
      actionLabel: "Upgrade",
      tone: "free",
    });
  });

  it("shows Pro with a manage action and expiration context", () => {
    const proState = {
      ...freeState,
      plan: "pro",
      current_period_end: 1_800_000_000,
    } satisfies SubscriptionStateResponse;

    expect(getSubscriptionDisplay(proState, true)).toMatchObject({
      label: "PRO",
      accountLabel: "Pro",
      actionLabel: "Manage",
      tone: "pro",
    });
    expect(getSubscriptionDisplay(proState, true).title).toContain("Pro plan active until");
  });

  it.each([
    ["standard", "STANDARD", "Standard"],
    ["custom", "CUSTOM", "Custom"],
    ["extended", "EXTENDED", "Extended"],
  ] as const)("shows the %s plan accurately", (plan, label, accountLabel) => {
    const state = { ...freeState, plan } satisfies SubscriptionStateResponse;
    expect(getSubscriptionDisplay(state, true)).toMatchObject({
      label,
      accountLabel,
      actionLabel: "Manage",
      tone: "pro",
    });
  });

  it("shows the remaining daily credits, not the monthly balance", () => {
    const standardState = {
      ...freeState,
      plan: "standard",
      credit_usage: {
        ...freeState.credit_usage,
        daily: { ...freeState.credit_usage.daily, limit_credits: 300, remaining_credits: 288.914 },
        monthly: { ...freeState.credit_usage.monthly, limit_credits: 4_000, remaining_credits: 3_988.914 },
      },
    } satisfies SubscriptionStateResponse;

    expect(getDailyCreditsDisplay(standardState, true)).toEqual({
      value: "288.914",
      title: "288.914 of 300 daily credits remaining",
    });
  });

  it("does not invent a daily balance when subscription data is unavailable or unmetered", () => {
    expect(getDailyCreditsDisplay(null, false).value).toBe("…");
    expect(getDailyCreditsDisplay(null, true).value).toBe("—");
    const unmeteredState = {
      ...freeState,
      plan: "pro",
      credit_usage: {
        ...freeState.credit_usage,
        daily: { ...freeState.credit_usage.daily, limit_credits: null, remaining_credits: null },
      },
    } satisfies SubscriptionStateResponse;
    expect(getDailyCreditsDisplay(unmeteredState, true).value).toBe("—");
  });
});
