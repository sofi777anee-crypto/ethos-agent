/** Authenticated user identity and account menu for the sidebar. */

import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { api, type AuthMeResponse, type SubscriptionStateResponse } from "@/lib/api";
import { getDailyCreditsDisplay, getSubscriptionDisplay } from "@/lib/subscription-display";
import { cn } from "@/lib/utils";
import {
  Bell,
  BookOpen,
  ChevronUp,
  CircleHelp,
  ExternalLink,
  Home,
  LogOut,
  MonitorSmartphone,
  Settings,
  Sparkles,
  UserRound,
} from "lucide-react";

interface AuthWidgetProps {
  className?: string;
}

function truncateUserId(id: string): string {
  if (id.length <= 24) return id;
  return `${id.slice(0, 24)}…`;
}

function Avatar({ label, small = false }: { label: string; small?: boolean }) {
  const initial = label.trim().charAt(0).toUpperCase() || "E";
  return (
    <span className={cn("ethos-account-avatar", small && "is-small")} aria-hidden="true">
      {initial}
    </span>
  );
}

export function AuthWidget({ className }: AuthWidgetProps) {
  const [me, setMe] = useState<AuthMeResponse | null>(null);
  const [hidden, setHidden] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [subscriptionState, setSubscriptionState] = useState<SubscriptionStateResponse | null>(null);
  const [subscriptionStatusReady, setSubscriptionStatusReady] = useState(false);
  const [open, setOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement | null>(null);

  const gated =
    typeof window !== "undefined" && !!window.__ETHOS_AUTH_REQUIRED__;

  useEffect(() => {
    if (!gated) return;
    let cancelled = false;
    api
      .getAuthMe()
      .then((data) => {
        if (!cancelled) setMe(data);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        const msg = err instanceof Error ? err.message : String(err);
        if (msg.startsWith("401:") || msg.startsWith("403:")) {
          setHidden(true);
          return;
        }
        setError("auth status unavailable");
      });
    return () => {
      cancelled = true;
    };
  }, [gated]);

  useEffect(() => {
    if (!gated || !me) return;
    let cancelled = false;
    let inFlight = false;
    const refresh = () => {
      if (cancelled || inFlight || document.visibilityState === "hidden") return;
      inFlight = true;
      void api
        .getSubscriptionState()
        .then((state) => {
          if (!cancelled) setSubscriptionState(state);
        })
        .catch(() => {
          // Keep the last successful value if a later refresh is temporarily unavailable.
        })
        .finally(() => {
          inFlight = false;
          if (!cancelled) setSubscriptionStatusReady(true);
        });
    };
    const refreshWhenActive = () => {
      if (document.visibilityState !== "hidden") refresh();
    };

    refresh();
    const timer = window.setInterval(() => {
      if (open) refresh();
    }, 3_000);
    document.addEventListener("visibilitychange", refreshWhenActive);
    window.addEventListener("focus", refreshWhenActive);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refreshWhenActive);
      window.removeEventListener("focus", refreshWhenActive);
    };
  }, [gated, me, open]);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: PointerEvent) => {
      if (!menuRef.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  if (!gated || hidden) return null;

  if (error) {
    return (
      <div className={cn("px-5 py-2 text-[0.65rem] text-muted-foreground/70", className)}>
        {error}
      </div>
    );
  }

  if (!me) {
    return (
      <div className={cn("h-12 px-5 py-3 text-[0.65rem] text-muted-foreground/40", className)} aria-busy="true">
        …
      </div>
    );
  }

  const label = me.display_name || me.email || truncateUserId(me.user_id);
  const providerLabel = me.provider || "Ethos";
  const planDisplay = getSubscriptionDisplay(subscriptionState, subscriptionStatusReady);
  const dailyCreditsDisplay = getDailyCreditsDisplay(subscriptionState, subscriptionStatusReady);

  const handleLogout = () => {
    setOpen(false);
    void api.logout();
  };

  return (
    <div ref={menuRef} className={cn("ethos-account-menu-wrap", className)}>
      {open && (
        <div className="ethos-account-popover" role="menu" aria-label="Account menu">
          <div className="ethos-account-popover-head">
            <div className="ethos-account-popover-identity">
              <Avatar label={label} />
              <div className="min-w-0">
                <strong title={label}>{label}</strong>
                <span>Personal</span>
              </div>
            </div>
            <ChevronUp className="h-5 w-5 text-slate-500" aria-hidden="true" />
          </div>

          <div className="ethos-account-plan">
            <div className="ethos-account-plan-row">
              <strong className={`is-${planDisplay.tone}`} title={planDisplay.title}>
                {planDisplay.accountLabel}
              </strong>
              <a href="/subscription" onClick={() => setOpen(false)} className="ethos-account-upgrade">
                {planDisplay.actionLabel}
              </a>
            </div>
            <Link
              to="/subscription"
              className="ethos-account-credits"
              onClick={() => setOpen(false)}
              title={dailyCreditsDisplay.title}
              aria-label={dailyCreditsDisplay.title}
            >
              <Sparkles className="h-4 w-4" aria-hidden="true" />
              <span>Daily credits</span>
              <span className="ethos-account-credit-count" aria-live="polite">{dailyCreditsDisplay.value}</span>
              <span aria-hidden="true" className="text-lg leading-none">›</span>
            </Link>
          </div>

          <div className="ethos-account-links">
            <a href="/account" role="menuitem" onClick={() => setOpen(false)}>
              <UserRound className="h-[1.15rem] w-[1.15rem]" aria-hidden="true" />
              <span>Account</span>
            </a>
            <a href="/config" role="menuitem" onClick={() => setOpen(false)}>
              <Settings className="h-[1.15rem] w-[1.15rem]" aria-hidden="true" />
              <span>Settings</span>
            </a>
          </div>

          <div className="ethos-account-links ethos-account-links-secondary">
            <a href="/chat-bubbles?new=1" role="menuitem" onClick={() => setOpen(false)}>
              <Home className="h-[1.15rem] w-[1.15rem]" aria-hidden="true" />
              <span>Homepage</span>
              <ExternalLink className="ethos-account-external" aria-hidden="true" />
            </a>
            <a href="/help" role="menuitem" onClick={() => setOpen(false)}>
              <CircleHelp className="h-[1.15rem] w-[1.15rem]" aria-hidden="true" />
              <span>Get help</span>
              <ExternalLink className="ethos-account-external" aria-hidden="true" />
            </a>
            <a href="/docs" role="menuitem" onClick={() => setOpen(false)}>
              <BookOpen className="h-[1.15rem] w-[1.15rem]" aria-hidden="true" />
              <span>Docs</span>
              <ExternalLink className="ethos-account-external" aria-hidden="true" />
            </a>
          </div>

          <button type="button" className="ethos-account-signout" onClick={handleLogout} role="menuitem">
            <LogOut className="h-[1.15rem] w-[1.15rem]" aria-hidden="true" />
            <span>Sign out</span>
          </button>
        </div>
      )}

      <div className="ethos-account-bottom-row">
        <button
          type="button"
          className="ethos-account-trigger"
          aria-expanded={open}
          aria-haspopup="menu"
          aria-label={`Open account menu for ${label}`}
          onClick={() => setOpen((value) => !value)}
        >
          <Avatar label={label} small />
          <span className="ethos-account-trigger-label" title={label}>{label}</span>
          <ChevronUp className={cn("ethos-account-trigger-chevron", open && "is-open")} aria-hidden="true" />
        </button>
        <div className="ethos-account-quick-actions" aria-label="Account notifications and devices">
          <button type="button" aria-label="Devices" title="Devices"><MonitorSmartphone /></button>
          <button type="button" aria-label="Notifications" title="Notifications"><Bell /></button>
        </div>
      </div>
      <span className="sr-only">Signed in with {providerLabel}</span>
    </div>
  );
}
