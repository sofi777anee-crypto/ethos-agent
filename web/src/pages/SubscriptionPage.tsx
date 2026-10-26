import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
import {
  CalendarDays,
  FlaskConical,
  Globe,
  Info,
  ListChecks,
  Radar,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  X,
  type LucideIcon,
} from "lucide-react";
import { useNavigate } from "react-router";
import { Button } from "@nous-research/ui/ui/components/button";
import { Spinner } from "@nous-research/ui/ui/components/spinner";
import { api, type SubscriptionAdminAccountResponse, type SubscriptionPlanId, type SubscriptionStateResponse } from "@/lib/api";

type BillingCycle = "monthly" | "annual";
type PricingFeature = { label: string; icon: LucideIcon; hint?: string };
type PricingTier = {
  id: string;
  name: string;
  description: string;
  monthlyPrice: number;
  firstMonthPrice?: number;
  creditsPerMonth: number;
  dailyCredits: number;
  features: PricingFeature[];
};

const pricingTiers: PricingTier[] = [
  {
    id: "standard",
    name: "Standard",
    description: "Balanced daily and monthly usage for regular work.",
    monthlyPrice: 20,
    firstMonthPrice: 10,
    creditsPerMonth: 4_000,
    dailyCredits: 300,
    features: [
      { label: "Up to 300 credits per day", icon: RefreshCw, hint: "Daily cap; actual usage is measured per model call." },
      { label: "4,000 credits per 30-day cycle", icon: Sparkles, hint: "Credits represent measured or estimated model-provider cost." },
      { label: "Deep Research access", icon: Search },
      { label: "Website project creation", icon: Globe },
      { label: "Wide Research multi-task delegation", icon: Radar },
      { label: "Flex Beta BYOK access", icon: FlaskConical },
      { label: "Up to 20 concurrent agent turns", icon: ListChecks },
      { label: "Up to 20 active scheduled tasks", icon: CalendarDays },
    ],
  },
  {
    id: "custom",
    name: "Custom",
    description: "A higher monthly credit allowance for frequent work.",
    monthlyPrice: 40,
    creditsPerMonth: 8_000,
    dailyCredits: 300,
    features: [
      { label: "Up to 300 credits per day", icon: RefreshCw, hint: "Daily cap; actual usage is measured per model call." },
      { label: "8,000 credits per 30-day cycle", icon: Sparkles, hint: "Credits represent measured or estimated model-provider cost." },
      { label: "Deep Research access", icon: Search },
      { label: "Website project creation", icon: Globe },
      { label: "Wide Research multi-task delegation", icon: Radar },
      { label: "Flex Beta BYOK access", icon: FlaskConical },
      { label: "Up to 20 concurrent agent turns", icon: ListChecks },
      { label: "Up to 20 active scheduled tasks", icon: CalendarDays },
    ],
  },
  {
    id: "extended",
    name: "Extended",
    description: "The largest monthly allowance, with a higher daily cap.",
    monthlyPrice: 200,
    creditsPerMonth: 40_000,
    dailyCredits: 1_500,
    features: [
      { label: "Up to 1,500 credits per day", icon: RefreshCw, hint: "Daily cap; actual usage is measured per model call." },
      { label: "40,000 credits per 30-day cycle", icon: Sparkles, hint: "Credits represent measured or estimated model-provider cost." },
      { label: "Deep Research access", icon: Search },
      { label: "Website project creation", icon: Globe },
      { label: "Wide Research multi-task delegation", icon: Radar },
      { label: "Flex Beta BYOK access", icon: FlaskConical },
      { label: "Up to 20 concurrent agent turns", icon: ListChecks },
      { label: "Up to 20 active scheduled tasks", icon: CalendarDays },
    ],
  },
];

function formatUsd(value: number): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: value % 1 === 0 ? 0 : 2,
    maximumFractionDigits: 2,
  }).format(value);
}

function formatLimit(value: number | null | undefined): string {
  return value === undefined || value === null ? "—" : value.toLocaleString();
}

function formatCredits(value: number | null | undefined): string {
  return value === undefined || value === null
    ? "—"
    : value.toLocaleString("en-US", { maximumFractionDigits: 3 });
}

function renderInDocument(content: ReactNode) {
  return createPortal(content, document.body);
}

export default function SubscriptionPage() {
  const navigate = useNavigate();
  const [cycle, setCycle] = useState<BillingCycle>("monthly");
  const [state, setState] = useState<SubscriptionStateResponse | null>(null);
  const [lastUpdatedAt, setLastUpdatedAt] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [adminIdentifier, setAdminIdentifier] = useState("");
  const [adminPlan, setAdminPlan] = useState<Exclude<SubscriptionPlanId, "free">>("standard");
  const [adminDurationDays, setAdminDurationDays] = useState("30");
  const [adminTarget, setAdminTarget] = useState<SubscriptionAdminAccountResponse | null>(null);
  const [adminBusy, setAdminBusy] = useState(false);
  const [adminError, setAdminError] = useState<string | null>(null);
  const [adminNotice, setAdminNotice] = useState<string | null>(null);
  const refreshInFlight = useRef(false);

  useEffect(() => {
    let mounted = true;
    const refresh = async (initial = false) => {
      if (refreshInFlight.current || document.visibilityState === "hidden") return;
      refreshInFlight.current = true;
      try {
        const next = await api.getSubscriptionState();
        if (!mounted) return;
        setState(next);
        setError(null);
        setLastUpdatedAt(Date.now());
      } catch (err) {
        if (mounted && initial) setError(err instanceof Error ? err.message : String(err));
      } finally {
        refreshInFlight.current = false;
        if (mounted) setLoading(false);
      }
    };
    void refresh(true);
    const timer = window.setInterval(() => void refresh(), 5_000);
    const refreshWhenVisible = () => {
      if (document.visibilityState !== "hidden") void refresh();
    };
    document.addEventListener("visibilitychange", refreshWhenVisible);
    window.addEventListener("focus", refreshWhenVisible);
    return () => {
      mounted = false;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refreshWhenVisible);
      window.removeEventListener("focus", refreshWhenVisible);
    };
  }, []);

  useEffect(() => {
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") navigate("/chat-bubbles");
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [navigate]);

  const changePlan = async (plan: SubscriptionPlanId) => {
    setBusy(true);
    setError(null);
    try {
      setState(await api.activateSubscription(plan));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const findSubscriptionAccount = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const identifier = adminIdentifier.trim();
    if (!identifier) {
      setAdminError("Enter a username or email address.");
      return;
    }
    setAdminBusy(true);
    setAdminError(null);
    setAdminNotice(null);
    setAdminTarget(null);
    try {
      setAdminTarget(await api.lookupSubscriptionAccount(identifier));
    } catch (err) {
      setAdminError(err instanceof Error ? err.message : String(err));
    } finally {
      setAdminBusy(false);
    }
  };

  const grantPlanToAccount = async () => {
    if (!adminTarget) return;
    const durationDays = Number(adminDurationDays);
    if (!Number.isInteger(durationDays) || durationDays < 1 || durationDays > 3650) {
      setAdminError("Grant duration must be between 1 and 3,650 days.");
      return;
    }
    const planName = adminPlan.charAt(0).toUpperCase() + adminPlan.slice(1);
    const confirmed = window.confirm(
      `Grant ${planName} to @${adminTarget.username} for ${durationDays} days? This changes that account's entitlements; no payment is processed.`,
    );
    if (!confirmed) return;

    setAdminBusy(true);
    setAdminError(null);
    setAdminNotice(null);
    try {
      const updated = await api.grantSubscription(adminTarget.username, adminPlan, durationDays);
      setAdminTarget(updated);
      const end = updated.subscription.current_period_end;
      const formattedEnd = end ? new Date(end * 1000).toLocaleDateString() : "no expiry";
      setAdminNotice(`${planName} access granted to @${updated.username}. Access ends ${formattedEnd}. No payment was processed.`);
    } catch (err) {
      setAdminError(err instanceof Error ? err.message : String(err));
    } finally {
      setAdminBusy(false);
    }
  };

  if (loading) {
    return renderInDocument(
      <div className="fixed inset-0 z-[250] flex items-center justify-center bg-slate-950/35 p-4 backdrop-blur-sm" role="presentation">
        <div className="flex h-48 w-full max-w-4xl items-center justify-center rounded-2xl bg-white shadow-2xl"><Spinner /></div>
      </div>
    );
  }

  if (!state) {
    return renderInDocument(
      <div className="fixed inset-0 z-[250] flex items-center justify-center bg-slate-950/35 p-4 backdrop-blur-sm" role="presentation">
        <section className="w-full max-w-lg rounded-2xl bg-white p-6 text-slate-900 shadow-2xl" role="dialog" aria-modal="true" aria-labelledby="subscription-load-error">
          <h1 id="subscription-load-error" className="text-lg font-semibold">Subscription unavailable</h1>
          <p className="mt-2 text-sm text-slate-600">{error || "Could not load the current workspace status."}</p>
          <Button className="mt-5" onClick={() => navigate("/chat-bubbles")}>Return to Ethos</Button>
        </section>
      </div>
    );
  }

  return renderInDocument(
    <div className="fixed inset-0 z-[250] flex items-center justify-center bg-slate-950/35 p-3 backdrop-blur-sm sm:p-6" role="presentation">
      <section
        className="relative flex max-h-[calc(100vh-1.5rem)] w-full max-w-[1100px] flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white text-slate-900 shadow-2xl sm:max-h-[calc(100vh-3rem)]"
        role="dialog"
        aria-modal="true"
        aria-labelledby="subscription-title"
      >
        <header className="relative shrink-0 border-b border-slate-100 px-4 pb-4 pt-4 sm:px-6">
          <div className="mb-3 flex justify-center">
            <h1 id="subscription-title" className="text-center font-serif text-2xl font-semibold italic tracking-tight text-black sm:text-3xl">
              Your plan and options
            </h1>
          </div>
          <div className="flex justify-center">
            <div className="inline-flex rounded-md border border-slate-200 bg-slate-100 p-0.5" role="group" aria-label="Billing frequency">
              <button
                type="button"
                aria-pressed={cycle === "monthly"}
                onClick={() => setCycle("monthly")}
                className={`rounded px-4 py-1.5 text-sm transition ${cycle === "monthly" ? "bg-white font-medium text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800"}`}
              >
                Monthly
              </button>
              <button
                type="button"
                aria-pressed={cycle === "annual"}
                onClick={() => setCycle("annual")}
                className={`rounded px-4 py-1.5 text-sm transition ${cycle === "annual" ? "bg-white font-medium text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800"}`}
              >
                Annually <span className="ml-1 text-xs">· Save 17%</span>
              </button>
            </div>
          </div>
          <button
            type="button"
            onClick={() => navigate("/chat-bubbles")}
            className="absolute right-3 top-3 inline-flex h-9 w-9 items-center justify-center rounded-lg text-slate-500 transition hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-500 sm:right-4 sm:top-4"
            aria-label="Close subscription plans"
          >
            <X className="h-5 w-5" />
          </button>
        </header>

        <div className="overflow-y-auto px-4 pb-5 pt-4 sm:px-6 sm:pb-6">
          <div className="mb-4 grid gap-3 sm:grid-cols-2">
            <section className="rounded-xl border border-slate-200 bg-slate-50 p-4" aria-label="Your current plan">
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex rounded-full bg-black px-3 py-1 text-xs font-semibold uppercase tracking-wide text-white">Current plan</span>
                <strong className="text-sm font-semibold text-black">{state.plan.charAt(0).toUpperCase() + state.plan.slice(1)}</strong>
                <span className="text-xs text-slate-500">· {state.status}</span>
              </div>
              <p className="mt-2 text-xs leading-5 text-slate-600">
                {state.credit_usage.daily.limit_credits !== null || state.credit_usage.monthly.limit_credits !== null ? (
                  <>
                    {state.credit_usage.daily.limit_credits !== null && (
                      <>
                        Daily: {formatCredits(state.credit_usage.daily.used_credits)} used + {formatCredits(state.credit_usage.daily.reserved_credits)} reserved / {formatCredits(state.credit_usage.daily.limit_credits)} credits
                        ({formatCredits(state.credit_usage.daily.remaining_credits)} remaining)
                      </>
                    )}
                    {state.credit_usage.monthly.limit_credits !== null ? (
                      <>
                        <span className="mx-1.5">·</span>
                        30-day cycle: {formatCredits(state.credit_usage.monthly.used_credits)} used + {formatCredits(state.credit_usage.monthly.reserved_credits)} reserved / {formatCredits(state.credit_usage.monthly.limit_credits)} credits
                        ({formatCredits(state.credit_usage.monthly.remaining_credits)} remaining)
                      </>
                    ) : (
                      <>
                        <span className="mx-1.5">·</span>
                        No separate monthly credit cap or monthly request-count cap
                      </>
                    )}
                    <span className="mx-1.5">·</span>
                    {state.credit_usage.estimated_events_monthly.toLocaleString()} estimated cost entries
                  </>
                ) : (
                  <>{formatLimit(state.usage.agent_requests_month)} of {formatLimit(state.limits.agent_requests_month)} agent requests used in this 30-day window</>
                )}
                <span className="mx-1.5">·</span>{formatLimit(state.usage.scheduled_jobs)} / {formatLimit(state.limits.scheduled_jobs)} active scheduled tasks
                <span className="mx-1.5">·</span>{formatLimit(state.usage.concurrent_tasks)} / {formatLimit(state.limits.concurrent_tasks)} active agent turns
                {state.plan !== "free" && state.current_period_end && (
                  <span className="block">Access ends {new Date(state.current_period_end * 1000).toLocaleDateString()}.</span>
                )}
                {lastUpdatedAt !== null && (
                  <span className="block">Usage refreshes automatically every 5 seconds · Updated {new Date(lastUpdatedAt).toLocaleTimeString()}.</span>
                )}
              </p>
            </section>
            <section className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
              <div className="flex items-start gap-2.5">
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" />
                <div>
                  <p className="font-semibold">Plan access is active — checkout stays disabled</p>
                  <p className="mt-1 text-xs leading-5 text-amber-900">
                    An administrator can grant Standard, Custom, or Extended. No payment is processed. Credit caps, concurrent turns, scheduled-job quotas, Deep Research, website project creation, Wide Research, and Flex Beta are enforced. BYOK model costs are excluded from Ethos credit metering. Slide generation is not available in Ethos yet and is not included in these plan entitlements.
                  </p>
                </div>
              </div>
            </section>
          </div>

          <div className="mb-3 flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Available plans</h2>
            <p className="text-xs text-slate-500">Prices are informational only; checkout and payment remain unavailable.</p>
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            {pricingTiers.map((tier) => {
              const annualMonthly = Math.round(tier.monthlyPrice * 0.83 * 100) / 100;
              const displayedPrice = cycle === "annual" ? annualMonthly : tier.firstMonthPrice ?? tier.monthlyPrice;
              const hasIntroOffer = cycle === "monthly" && tier.firstMonthPrice !== undefined;
              const annualTotal = annualMonthly * 12;
              return (
                <article
                  key={tier.id}
                  aria-labelledby={`subscription-tier-${tier.id}`}
                  className="relative flex min-w-0 flex-col rounded-2xl border border-slate-200 p-4 sm:p-5"
                >
                  {hasIntroOffer && <span className="absolute right-3 top-3 rounded bg-sky-50 px-2 py-1 text-xs font-medium text-sky-700">50% OFF</span>}
                  <h3 id={`subscription-tier-${tier.id}`} className="mb-2 text-sm font-semibold text-slate-900">{tier.name}</h3>

                  <div className="flex min-h-12 items-baseline gap-2 pr-16 sm:pr-20">
                    {hasIntroOffer && <span className="text-xl text-slate-400 line-through">{formatUsd(tier.monthlyPrice)}</span>}
                    <span className="text-3xl font-semibold tracking-tight sm:text-[2rem]">{formatUsd(displayedPrice)}</span>
                    {!hasIntroOffer && <span className="text-sm text-slate-500">/ month</span>}
                  </div>
                  <p className="mt-1 min-h-5 text-xs text-slate-500">
                    {hasIntroOffer
                      ? `first month, then ${formatUsd(tier.monthlyPrice)}/month`
                      : cycle === "annual"
                        ? `Billed ${formatUsd(annualTotal)} annually`
                        : " "}
                  </p>
                  <p className="mt-4 min-h-10 text-sm text-slate-700">{tier.description}</p>

                  <button
                    type="button"
                    disabled
                    aria-disabled="true"
                    title="Checkout is disabled; this button does not charge or change your plan"
                    className="mt-3 inline-flex h-10 w-full items-center justify-center rounded-full bg-black px-4 text-sm font-semibold text-white shadow-md disabled:cursor-not-allowed disabled:opacity-100"
                  >
                    Checkout disabled — no charge
                  </button>

                  <div className="mt-3 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-700">
                    <strong className="font-medium">{tier.creditsPerMonth.toLocaleString()}</strong> credits / 30-day cycle · {tier.dailyCredits.toLocaleString()} daily cap
                  </div>

                  <ul className="mt-5 space-y-3 text-[13px] leading-5 sm:text-sm">
                    {tier.features.map((feature) => {
                      const FeatureIcon = feature.icon;
                      return (
                        <li key={feature.label} className="flex items-start gap-2.5 text-slate-700">
                          <FeatureIcon className="mt-0.5 h-4 w-4 shrink-0 text-slate-800" aria-hidden="true" />
                          <span className="min-w-0 flex-1">{feature.label}</span>
                          {feature.hint && <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" aria-label={feature.hint} />}
                        </li>
                      );
                    })}
                  </ul>
                </article>
              );
            })}
          </div>

          {state.can_manage_subscriptions && (
            <section className="mt-4 rounded-xl border border-slate-200 bg-white p-4 sm:p-5" aria-labelledby="subscription-admin-title">
              <div className="flex items-start gap-2.5">
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-slate-800" aria-hidden="true" />
                <div>
                  <h2 id="subscription-admin-title" className="text-sm font-semibold text-slate-900">Developer subscription access</h2>
                  <p className="mt-1 text-xs leading-5 text-slate-600">
                    Find an existing Basic Auth account by exact username or stored email, then grant a plan without processing payment. Email ownership is not verified by this login provider.
                  </p>
                </div>
              </div>

              <form className="mt-4 flex flex-col gap-2 sm:flex-row" onSubmit={(event) => void findSubscriptionAccount(event)}>
                <label className="min-w-0 flex-1">
                  <span className="sr-only">Username or email</span>
                  <input
                    value={adminIdentifier}
                    onChange={(event) => {
                      setAdminIdentifier(event.target.value);
                      setAdminTarget(null);
                      setAdminNotice(null);
                      setAdminError(null);
                    }}
                    autoComplete="off"
                    maxLength={254}
                    placeholder="Username or email"
                    className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-sky-500 focus:ring-2 focus:ring-sky-500/20"
                  />
                </label>
                <Button className="!font-sans !tracking-normal" type="submit" disabled={adminBusy || !adminIdentifier.trim()}>
                  {adminBusy ? "Working…" : "Find account"}
                </Button>
              </form>

              {adminTarget && (
                <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50 p-3">
                  <p className="text-sm font-medium text-slate-900">@{adminTarget.username}</p>
                  <p className="mt-0.5 text-xs text-slate-600">{adminTarget.email || "No email on file"}</p>
                  <p className="mt-2 text-xs text-slate-600">
                    Current access: <span className="font-medium">{adminTarget.subscription.plan.toUpperCase()}</span> · {adminTarget.subscription.status}
                    {adminTarget.subscription.current_period_end && (
                      <> · ends {new Date(adminTarget.subscription.current_period_end * 1000).toLocaleDateString()}</>
                    )}
                  </p>
                  <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-end">
                    <label className="w-full sm:max-w-48">
                      <span className="mb-1 block text-xs font-medium text-slate-700">Plan</span>
                      <select
                        value={adminPlan}
                        onChange={(event) => setAdminPlan(event.target.value as Exclude<SubscriptionPlanId, "free">)}
                        className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 outline-none focus:border-sky-500 focus:ring-2 focus:ring-sky-500/20"
                      >
                        <option value="pro">Pro (legacy)</option>
                        <option value="standard">Standard</option>
                        <option value="custom">Custom</option>
                        <option value="extended">Extended</option>
                      </select>
                    </label>
                    <label className="w-full sm:max-w-48">
                      <span className="mb-1 block text-xs font-medium text-slate-700">Grant duration (days)</span>
                      <input
                        type="number"
                        min={1}
                        max={3650}
                        value={adminDurationDays}
                        onChange={(event) => setAdminDurationDays(event.target.value)}
                        className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 outline-none focus:border-sky-500 focus:ring-2 focus:ring-sky-500/20"
                      />
                    </label>
                    <Button className="!font-sans !tracking-normal" disabled={adminBusy} onClick={() => void grantPlanToAccount()}>
                      Grant {adminPlan.charAt(0).toUpperCase() + adminPlan.slice(1)}
                    </Button>
                  </div>
                </div>
              )}

              {adminError && <p className="mt-3 text-sm text-red-700" role="alert">{adminError}</p>}
              {adminNotice && <p className="mt-3 text-sm text-emerald-700" role="status">{adminNotice}</p>}
            </section>
          )}

          {state.subject_type === "install" && (
            <details className="mt-4 rounded-xl border border-slate-200 px-4 py-3 text-sm text-slate-700">
              <summary className="cursor-pointer font-medium">Local development controls (not a purchase)</summary>
              <p className="mt-2 text-xs text-slate-500">These controls test local entitlements only; they do not process payments.</p>
              <div className="mt-3 flex flex-wrap gap-2">
                <Button className="!font-sans !tracking-normal" disabled={busy || state.plan === "free"} onClick={() => void changePlan("free")}>Use Free</Button>
                {(["standard", "custom", "extended"] as const).map((plan) => (
                  <Button key={plan} className="!font-sans !tracking-normal" disabled={busy || state.plan === plan} onClick={() => void changePlan(plan)}>
                    Enable {plan.charAt(0).toUpperCase() + plan.slice(1)} test grant
                  </Button>
                ))}
              </div>
            </details>
          )}

          {error && <p className="mt-4 text-sm text-red-700" role="alert">{error}</p>}
        </div>
      </section>
    </div>
  );
}
