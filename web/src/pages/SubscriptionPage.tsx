import { useEffect, useState } from "react";
import { Check, CreditCard, ShieldCheck, Sparkles } from "lucide-react";
import { Button } from "@nous-research/ui/ui/components/button";
import { Spinner } from "@nous-research/ui/ui/components/spinner";
import { api, type SubscriptionPlan, type SubscriptionStateResponse } from "@/lib/api";

function formatLimit(value: number | undefined): string {
  return value === undefined ? "—" : value.toLocaleString();
}

export default function SubscriptionPage() {
  const [plans, setPlans] = useState<SubscriptionPlan[]>([]);
  const [state, setState] = useState<SubscriptionStateResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.getSubscriptionPlans(), api.getSubscriptionState()])
      .then(([planResponse, stateResponse]) => {
        setPlans(planResponse.plans);
        setState(stateResponse);
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)));
  }, []);

  const changePlan = async (plan: "free" | "pro") => {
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

  if (!state || plans.length === 0) {
    return <div className="flex min-h-[24rem] items-center justify-center"><Spinner /></div>;
  }

  return (
    <main className="mx-auto flex w-full max-w-5xl flex-col gap-6 px-6 py-8">
      <header>
        <div className="mb-2 flex items-center gap-2 text-sm text-muted-foreground">
          <CreditCard className="h-4 w-4" /> Subscription
        </div>
        <h1 className="text-3xl font-semibold tracking-tight">Choose your Ethos plan</h1>
        <p className="mt-2 max-w-2xl text-sm text-muted-foreground">
          Manage the capabilities and usage limits for this Ethos workspace.
        </p>
      </header>

      <section className="grid gap-4 md:grid-cols-2">
        {plans.map((plan) => {
          const selected = state.plan === plan.id;
          return (
            <article key={plan.id} className={`rounded-2xl border p-6 ${selected ? "border-primary bg-primary/5" : "border-border"}`}>
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h2 className="text-xl font-semibold">{plan.name}</h2>
                  <p className="mt-1 text-sm text-muted-foreground">{plan.description}</p>
                </div>
                {plan.id === "pro" ? <Sparkles className="h-5 w-5 text-primary" /> : <ShieldCheck className="h-5 w-5 text-muted-foreground" />}
              </div>
              <ul className="mt-5 space-y-2 text-sm">
                {plan.features.map((feature) => <li key={feature} className="flex items-center gap-2"><Check className="h-4 w-4 text-primary" />{feature.replaceAll("_", " ")}</li>)}
              </ul>
              <div className="mt-5 space-y-1 border-t border-border pt-4 text-xs text-muted-foreground">
                <div className="flex justify-between"><span>Agent requests / month</span><strong>{formatLimit(plan.limits.agent_requests_month)}</strong></div>
                <div className="flex justify-between"><span>Scheduled jobs</span><strong>{formatLimit(plan.limits.scheduled_jobs)}</strong></div>
                {selected && <div className="flex justify-between font-medium text-foreground"><span>Available requests</span><strong>{formatLimit(Math.max(0, (state.limits.agent_requests_month ?? plan.limits.agent_requests_month ?? 0) - (state.usage.agent_requests_month ?? 0)))}</strong></div>}
              </div>
              <Button className="mt-6 w-full !font-sans !tracking-normal" disabled={busy || selected} onClick={() => void changePlan(plan.id)}>
                {selected ? "Current plan" : plan.id === "pro" ? "Enable Pro (test grant)" : "Use Free"}
              </Button>
            </article>
          );
        })}
      </section>

      <section className="rounded-xl border border-amber-300/50 bg-amber-50/60 p-4 text-sm text-amber-950 dark:bg-amber-950/20 dark:text-amber-100">
        <strong>Payment status:</strong> No payment provider is connected yet. Pro activation in this build is an administrative/test grant, not a purchase and not a payment confirmation.
        <div className="mt-2 text-xs opacity-80">Current source: {state.source} · Status: {state.status}</div>
      </section>
      {error && <p className="text-sm text-destructive" role="alert">{error}</p>}
    </main>
  );
}
