import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  ArrowLeft,
  ArrowUpRight,
  BookOpen,
  CircleHelp,
  House,
  LogOut,
  SlidersHorizontal,
  UserRound,
  type LucideIcon,
} from "lucide-react";
import { api, type AuthMeResponse } from "@/lib/api";
import { HERMES_DOCS_URL, HERMES_HOMEPAGE_URL } from "@/lib/links";
import { cn } from "@/lib/utils";
import { SettingsDialog } from "./SettingsDialog";

interface AuthWidgetProps {
  className?: string;
}

const AVATAR_IMAGES = [
  "/avatars/profile-01.svg",
  "/avatars/profile-02.svg",
  "/avatars/profile-03.svg",
  "/avatars/profile-04.svg",
] as const;

interface AccountMenuItem {
  label: string;
  icon: LucideIcon;
  external?: boolean;
  destructive?: boolean;
  href?: string;
  action?: "account" | "settings" | "signout";
}

// Rows without a verified route or destination remain presentational.
const ACCOUNT_MENU_GROUPS: AccountMenuItem[][] = [
  [
    { label: "Account", icon: UserRound, action: "account" },
    { label: "Settings", icon: SlidersHorizontal, action: "settings" },
  ],
  [
    { label: "Homepage", icon: House, external: true, href: HERMES_HOMEPAGE_URL },
    { label: "Get help", icon: CircleHelp, external: true },
    { label: "Docs", icon: BookOpen, external: true, href: HERMES_DOCS_URL },
  ],
  [{ label: "Sign out", icon: LogOut, destructive: true, action: "signout" }],
] as const;

/** Truncate the opaque user id when the auth provider supplies no display name. */
function truncateUserId(id: string): string {
  if (id.length <= 14) return id;
  return `${id.slice(0, 14)}…`;
}

export function AuthWidget({ className }: AuthWidgetProps) {
  const [me, setMe] = useState<AuthMeResponse | null>(null);
  const [hidden, setHidden] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [accountViewOpen, setAccountViewOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [signOutError, setSignOutError] = useState<string | null>(null);
  const [avatarSrc] = useState(
    () => AVATAR_IMAGES[Math.floor(Math.random() * AVATAR_IMAGES.length)],
  );
  const triggerRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLElement>(null);
  const closeSettings = useCallback(() => setSettingsOpen(false), []);

  const gated =
    typeof window !== "undefined" && !!window.__HERMES_AUTH_REQUIRED__;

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
        const message = err instanceof Error ? err.message : String(err);
        if (message.startsWith("401:") || message.startsWith("403:")) {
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
    if (!menuOpen) return;
    const onPointerDown = (event: PointerEvent) => {
      const target = event.target;
      if (!(target instanceof Node)) return;
      if (triggerRef.current?.contains(target) || menuRef.current?.contains(target)) {
        return;
      }
      setAccountViewOpen(false);
      setMenuOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setAccountViewOpen(false);
        setMenuOpen(false);
      }
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [menuOpen]);

  if (!gated || hidden) return null;

  if (error) {
    return (
      <div className={cn("manus-account-feedback", className)} aria-live="polite">
        {error}
      </div>
    );
  }

  if (!me) {
    return (
      <div
        className={cn("manus-account-loading", className)}
        aria-busy="true"
      >
        …
      </div>
    );
  }

  const label = me.display_name || me.email || truncateUserId(me.user_id);
  const handleSignOut = async () => {
    if (signingOut) return;
    setSigningOut(true);
    setSignOutError(null);
    try {
      await api.logout();
    } catch {
      setSigningOut(false);
      setSignOutError("Could not sign out. Please try again.");
    }
  };

  return (
    <>
      <div className={cn("manus-account-widget", className)}>
        <button
          ref={triggerRef}
          type="button"
          className="manus-account-trigger"
          onClick={() => {
            const nextOpen = !menuOpen;
            setMenuOpen(nextOpen);
            if (!nextOpen) setAccountViewOpen(false);
            if (nextOpen) setSignOutError(null);
          }}
          aria-label={`Open account menu for ${label}`}
          aria-haspopup="dialog"
          aria-expanded={menuOpen}
          aria-controls="manus-account-menu"
          title={label}
          data-testid="account-trigger"
        >
          <img
            src={avatarSrc}
            alt=""
            aria-hidden="true"
            className="manus-account-avatar"
          />
          <span className="manus-account-trigger-name">{label}</span>
        </button>
      </div>

      {menuOpen &&
        createPortal(
          <section
            ref={menuRef}
            id="manus-account-menu"
            className="manus-account-menu"
            role="dialog"
            aria-label={
              accountViewOpen
                ? `Account details for ${label}`
                : `Account menu for ${label}`
            }
            data-testid="account-menu"
          >
            {accountViewOpen ? (
              <div className="manus-account-details-view">
                <div className="manus-account-details-heading">
                  <button
                    type="button"
                    onClick={() => setAccountViewOpen(false)}
                    aria-label="Back to account menu"
                    title="Back"
                    data-testid="account-back"
                  >
                    <ArrowLeft className="h-4 w-4" aria-hidden="true" />
                  </button>
                  <h2>Account</h2>
                </div>
                <div className="manus-account-menu-profile">
                  <img
                    src={avatarSrc}
                    alt=""
                    aria-hidden="true"
                    className="manus-account-avatar manus-account-avatar-large"
                  />
                  <span className="manus-account-menu-name">{label}</span>
                </div>
                {(me.email.trim() || me.provider.trim()) && (
                  <dl className="manus-account-details-list">
                    {me.email.trim() && (
                      <div className="manus-account-details-row">
                        <dt>Email</dt>
                        <dd>{me.email}</dd>
                      </div>
                    )}
                    {me.provider.trim() && (
                      <div className="manus-account-details-row">
                        <dt>Sign-in provider</dt>
                        <dd>{me.provider}</dd>
                      </div>
                    )}
                  </dl>
                )}
              </div>
            ) : (
              <>
                <div className="manus-account-menu-profile">
                  <img
                    src={avatarSrc}
                    alt=""
                    aria-hidden="true"
                    className="manus-account-avatar manus-account-avatar-large"
                  />
                  <span className="manus-account-menu-name">{label}</span>
                </div>
                <nav aria-label="Account options">
                  {ACCOUNT_MENU_GROUPS.map((group, groupIndex) => (
                    <ul className="manus-account-menu-group" key={groupIndex}>
                      {group.map((item) => {
                        const Icon = item.icon;
                        const rowContents = (
                          <>
                            <Icon
                              className="h-[1.1rem] w-[1.1rem]"
                              aria-hidden="true"
                            />
                            <span>
                              {item.action === "signout" && signingOut
                                ? "Signing out…"
                                : item.label}
                            </span>
                            {item.external && (
                              <ArrowUpRight
                                className="manus-account-menu-external h-4 w-4"
                                aria-hidden="true"
                              />
                            )}
                          </>
                        );
                        return (
                          <li key={item.label}>
                            {item.action === "account" ? (
                              <button
                                type="button"
                                className="manus-account-menu-item manus-account-menu-item-action"
                                onClick={() => setAccountViewOpen(true)}
                                aria-label="View account details"
                                data-testid="account-action"
                              >
                                {rowContents}
                              </button>
                            ) : item.action === "settings" ? (
                              <button
                                type="button"
                                className="manus-account-menu-item manus-account-menu-item-action"
                                onClick={() => {
                                  setAccountViewOpen(false);
                                  setMenuOpen(false);
                                  setSettingsOpen(true);
                                }}
                                aria-label="Open settings"
                                data-testid="settings-action"
                              >
                                {rowContents}
                              </button>
                            ) : item.action === "signout" ? (
                              <button
                                type="button"
                                className={cn(
                                  "manus-account-menu-item",
                                  "manus-account-menu-item-action",
                                  item.destructive && "is-destructive",
                                )}
                                onClick={() => void handleSignOut()}
                                disabled={signingOut}
                                aria-busy={signingOut}
                                aria-label="Sign out of account"
                                data-testid="sign-out-action"
                              >
                                {rowContents}
                              </button>
                            ) : item.href ? (
                              <a
                                className="manus-account-menu-item manus-account-menu-item-link"
                                href={item.href}
                                target="_blank"
                                rel="noopener noreferrer"
                                onClick={() => {
                                  setAccountViewOpen(false);
                                  setMenuOpen(false);
                                }}
                              >
                                {rowContents}
                              </a>
                            ) : (
                              <div
                                className={cn(
                                  "manus-account-menu-item",
                                  item.destructive && "is-destructive",
                                )}
                              >
                                {rowContents}
                              </div>
                            )}
                          </li>
                        );
                      })}
                    </ul>
                  ))}
                </nav>
                {signOutError && (
                  <p className="manus-account-menu-error" role="alert">
                    {signOutError}
                  </p>
                )}
              </>
            )}
          </section>,
          document.body,
        )}
      {settingsOpen && (
        <SettingsDialog
          onClose={closeSettings}
          displayName={label}
          avatarSrc={avatarSrc}
          email={me.email}
          provider={me.provider}
          userId={me.user_id}
        />
      )}
    </>
  );
}
