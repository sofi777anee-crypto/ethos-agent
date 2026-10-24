import { describe, expect, it } from "vitest";
import type { SubscriptionStateResponse } from "@/lib/api";
import { getSubscriptionDisplay } from "@/lib/subscription-display";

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
    daily: { used_credits: 0, reserved_credits: 0, limit_credits: null, remaining_credits: 0, used_usd: 0, reserved_usd: 0, limit_usd: null },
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
});
