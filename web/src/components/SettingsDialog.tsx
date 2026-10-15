import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  Check,
  ChevronDown,
  Copy,
  KeyRound,
  LockKeyhole,
  Monitor,
  Moon,
  Search,
  ShieldCheck,
  Sun,
  X,
} from "lucide-react";
import { LOCALE_META, useI18n } from "@/i18n";
import type { Locale } from "@/i18n/types";
import { copyTextToClipboard } from "@/lib/clipboard";
import { useTheme } from "@/themes";
import type { AppearanceMode } from "@/themes";

const SETTINGS_SECTIONS = [
  { id: "general", label: "General" },
  { id: "account", label: "Account" },
  { id: "developers", label: "Developers" },
] as const;

type SettingsSectionId = (typeof SETTINGS_SECTIONS)[number]["id"];

const SECTION_SEARCH_TERMS: Record<SettingsSectionId, readonly string[]> = {
  general: [
    "appearance", "language", "theme", "chat preferences", "default action",
    "communication preferences", "browser notifications", "sound alert",
    "product updates", "ads about manus",
  ],
  account: ["profile", "email", "sign in", "provider", "account id", "session"],
  developers: ["api", "api key", "key", "developer", "credentials", "security"],
};

function matchesSection(section: (typeof SETTINGS_SECTIONS)[number], query: string) {
  const label = section.label.toLocaleLowerCase();
  return label.includes(query) ||
    SECTION_SEARCH_TERMS[section.id].some((term) => term.includes(query));
}

interface SettingsDialogProps {
  onClose: () => void;
  displayName: string;
  avatarSrc: string;
  email?: string;
  provider?: string;
  userId?: string;
}

export function SettingsDialog({
  onClose,
  displayName,
  avatarSrc,
  email = "",
  provider = "",
  userId = "",
}: SettingsDialogProps) {
  const [activeSection, setActiveSection] = useState<SettingsSectionId>("general");
  const [search, setSearch] = useState("");
  const closeButtonRef = useRef<HTMLButtonElement>(null);
  const { locale, setLocale } = useI18n();
  const { appearanceMode, setAppearanceMode } = useTheme();

  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeButtonRef.current?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [onClose]);

  const normalizedSearch = search.trim().toLocaleLowerCase();
  const filteredSections = useMemo(
    () => normalizedSearch
      ? SETTINGS_SECTIONS.filter((section) => matchesSection(section, normalizedSearch))
      : SETTINGS_SECTIONS,
    [normalizedSearch],
  );

  const handleSearch = (value: string) => {
    setSearch(value);
    const query = value.trim().toLocaleLowerCase();
    if (!query) return;
    const next = SETTINGS_SECTIONS.find((section) => matchesSection(section, query));
    if (next) setActiveSection(next.id);
  };

  const selectedSection = SETTINGS_SECTIONS.find((section) => section.id === activeSection)!;
  const sectionIsVisible = filteredSections.some((section) => section.id === activeSection);

  return createPortal(
    <div
      className="hermes-settings-backdrop"
      data-testid="settings-backdrop"
      onPointerDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <section
        className="hermes-settings-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="hermes-settings-title"
        data-testid="settings-dialog"
      >
        <header className="hermes-settings-header">
          <h1 id="hermes-settings-title">Settings</h1>
          <button
            ref={closeButtonRef}
            type="button"
            className="hermes-settings-close"
            onClick={onClose}
            aria-label="Close settings"
            title="Close settings"
            data-testid="settings-close"
          >
            <X aria-hidden="true" />
          </button>
        </header>

        <div className="hermes-settings-profile">
          <img src={avatarSrc} alt="" aria-hidden="true" />
          <div className="hermes-settings-profile-copy">
            <span>{displayName}</span>
            <small>Signed in</small>
          </div>
          <ChevronDown className="hermes-settings-profile-chevron" aria-hidden="true" />
        </div>

        <label className="hermes-settings-search">
          <Search aria-hidden="true" />
          <input
            type="search"
            value={search}
            onChange={(event) => handleSearch(event.target.value)}
            placeholder="Search"
            aria-label="Search settings"
            data-testid="settings-search"
          />
        </label>

        <div className="hermes-settings-nav-wrap">
          <nav className="hermes-settings-nav" role="tablist" aria-label="Settings sections">
            {filteredSections.map((section) => (
              <button
                key={section.id}
                type="button"
                role="tab"
                aria-selected={activeSection === section.id}
                aria-controls="hermes-settings-panel"
                className={activeSection === section.id ? "is-active" : ""}
                onClick={() => setActiveSection(section.id)}
                data-testid={`settings-tab-${section.id}`}
              >
                {section.label}
              </button>
            ))}
          </nav>
        </div>

        <div
          id="hermes-settings-panel"
          className="hermes-settings-content"
          role="tabpanel"
          aria-label={selectedSection.label}
          data-testid="settings-panel"
        >
          {!sectionIsVisible ? (
            <div className="hermes-settings-empty">No settings found.</div>
          ) : activeSection === "general" ? (
            <GeneralSettings
              locale={locale}
              setLocale={setLocale}
              appearanceMode={appearanceMode}
              setAppearanceMode={setAppearanceMode}
            />
          ) : activeSection === "account" ? (
            <AccountSettings
              displayName={displayName}
              avatarSrc={avatarSrc}
              email={email}
              provider={provider}
              userId={userId}
            />
          ) : (
            <DevelopersSettings />
          )}
        </div>
      </section>
    </div>,
    document.body,
  );
}

function GeneralSettings({
  locale,
  setLocale,
  appearanceMode,
  setAppearanceMode,
}: {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  appearanceMode: AppearanceMode;
  setAppearanceMode: (mode: "light" | "dark" | "auto") => void;
}) {
  return (
    <div className="hermes-settings-general">
      <section className="hermes-settings-group" aria-labelledby="settings-appearance-title">
        <h2 id="settings-appearance-title">Appearance</h2>
        <div className="hermes-settings-field">
          <label htmlFor="settings-language">Language</label>
          <select
            id="settings-language"
            value={locale}
            onChange={(event) => setLocale(event.target.value as Locale)}
            data-testid="settings-language"
          >
            {Object.entries(LOCALE_META).map(([code, meta]) => (
              <option key={code} value={code}>{meta.name}</option>
            ))}
          </select>
        </div>
        <div className="hermes-settings-field hermes-settings-theme-field">
          <span className="hermes-settings-field-label">Theme</span>
          <div className="hermes-settings-theme-options" role="group" aria-label="Theme">
            <ThemeOption mode="light" label="Light" selected={appearanceMode === "light"} onSelect={setAppearanceMode} />
            <ThemeOption mode="dark" label="Dark" selected={appearanceMode === "dark"} onSelect={setAppearanceMode} />
            <ThemeOption mode="auto" label="Auto" selected={appearanceMode === "auto"} onSelect={setAppearanceMode} />
          </div>
        </div>
      </section>

      <section className="hermes-settings-group" aria-labelledby="settings-chat-preferences-title">
        <h2 id="settings-chat-preferences-title">Chat preferences</h2>
        <div className="hermes-settings-preference">
          <div>
            <h3>Default action while a task is running</h3>
            <p>Choose whether new messages are sent without interrupting, queued, or sent immediately by interrupting the task.</p>
          </div>
          <select aria-label="Default action while a task is running" disabled>
            <option>Not connected yet</option>
            <option>Send without interrupting</option>
            <option>Queue</option>
            <option>Interrupt and send immediately</option>
          </select>
        </div>
        <p className="hermes-settings-notice">This preference is not connected yet; current task behavior is unchanged.</p>
      </section>

      <section className="hermes-settings-group" aria-labelledby="settings-communication-title">
        <h2 id="settings-communication-title">Communication preferences</h2>
        <DisabledPreference
          title="Browser notifications"
          description="Get notified in your browser when there's new progress or a task is completed."
        />
        <DisabledPreference
          title="Sound alert"
          description="Play a sound once when a task is completed while you are away."
        />
        <DisabledPreference
          title="Receive product updates"
          description="Receive early access to feature releases and success stories to optimize your workflow."
        />
        <DisabledPreference
          title="Ads about Manus"
          description="When enabled, we may share your personal information with marketing vendors to show you ads about Manus on other apps, websites and platforms."
        />
      </section>
    </div>
  );
}

function ThemeOption({
  mode,
  label,
  selected,
  onSelect,
}: {
  mode: "light" | "dark" | "auto";
  label: string;
  selected: boolean;
  onSelect: (mode: "light" | "dark" | "auto") => void;
}) {
  const Icon = mode === "light" ? Sun : mode === "dark" ? Moon : Monitor;
  return (
    <button
      type="button"
      className={`hermes-settings-theme-option${selected ? " is-selected" : ""}`}
      onClick={() => onSelect(mode)}
      aria-pressed={selected}
      data-testid={`settings-theme-${mode}`}
    >
      <Icon aria-hidden="true" />
      <span>{label}</span>
      {selected && <Check className="hermes-settings-theme-check" aria-hidden="true" />}
    </button>
  );
}

function DisabledPreference({ title, description }: { title: string; description: string }) {
  return (
    <div className="hermes-settings-preference is-unavailable">
      <div>
        <h3>{title}</h3>
        <p>{description}</p>
      </div>
      <input type="checkbox" disabled aria-label={`${title} (not connected yet)`} />
    </div>
  );
}

function AccountSettings({
  displayName,
  avatarSrc,
  email,
  provider,
  userId,
}: {
  displayName: string;
  avatarSrc: string;
  email: string;
  provider: string;
  userId: string;
}) {
  const [copyState, setCopyState] = useState<"idle" | "copied" | "failed">("idle");
  const providerLabel = provider.trim()
    ? provider.charAt(0).toUpperCase() + provider.slice(1)
    : "Ethos";

  const copyAccountId = async () => {
    if (!userId) {
      setCopyState("failed");
      return;
    }
    try {
      const copied = await copyTextToClipboard(userId);
      setCopyState(copied ? "copied" : "failed");
    } catch {
      setCopyState("failed");
    }
  };

  return (
    <div className="hermes-settings-account" data-testid="settings-account-content">
      <div className="hermes-account-hero">
        <img src={avatarSrc} alt="" aria-hidden="true" />
        <div className="hermes-account-hero-copy">
          <h2>{displayName}</h2>
          {email.trim() && <p>{email}</p>}
        </div>
        <span className="hermes-account-status"><i aria-hidden="true" />Active</span>
      </div>

      <section className="hermes-account-card" aria-labelledby="settings-account-details-title">
        <div className="hermes-account-card-heading">
          <div>
            <h3 id="settings-account-details-title">Account details</h3>
            <p>Your identity and sign-in information.</p>
          </div>
          <ShieldCheck aria-hidden="true" />
        </div>
        <dl className="hermes-account-detail-list">
          <div>
            <dt>Display name</dt>
            <dd>{displayName}</dd>
          </div>
          {email.trim() && (
            <div>
              <dt>Email address</dt>
              <dd>{email}</dd>
            </div>
          )}
          <div>
            <dt>Sign-in method</dt>
            <dd>{providerLabel}</dd>
          </div>
          <div className="hermes-account-id-row">
            <div>
              <dt>Account ID</dt>
              <dd><code>{userId || "Unavailable"}</code></dd>
            </div>
            <button
              type="button"
              className="hermes-account-copy"
              onClick={() => void copyAccountId()}
              disabled={!userId}
              aria-label={copyState === "copied" ? "Account ID copied" : "Copy account ID"}
              data-testid="settings-copy-account-id"
            >
              {copyState === "copied" ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}
              <span>{copyState === "copied" ? "Copied" : "Copy ID"}</span>
            </button>
          </div>
        </dl>
        <p className="hermes-account-copy-status" role="status" aria-live="polite">
          {copyState === "failed" ? "Could not copy the account ID. Select and copy it manually." : ""}
        </p>
      </section>

      <section className="hermes-account-access-card" aria-label="Account access status">
        <LockKeyhole aria-hidden="true" />
        <div>
          <h3>Secure access</h3>
          <p>Your dashboard session is active. Sign-in is managed by your account provider.</p>
        </div>
        <span>Protected</span>
      </section>
    </div>
  );
}

function DevelopersSettings() {
  return (
    <div className="hermes-settings-developers" data-testid="settings-developers-content">
      <header className="hermes-developers-heading">
        <div>
          <p className="hermes-developers-eyebrow">ETHOS PLATFORM</p>
          <h2>Developers</h2>
          <p>Manage credentials for applications and services that connect to Ethos.</p>
        </div>
        <CodeMark />
      </header>

      <section className="hermes-developer-keys-card" aria-labelledby="ethos-api-keys-title">
        <div className="hermes-developer-keys-heading">
          <div className="hermes-developer-key-icon"><KeyRound aria-hidden="true" /></div>
          <div>
            <h3 id="ethos-api-keys-title">API keys</h3>
            <p>Create and manage secret keys for the Ethos API.</p>
          </div>
          <span className="hermes-coming-soon">Coming soon</span>
        </div>

        <div className="hermes-developer-key-toolbar">
          <div>
            <strong>Your keys</strong>
            <p>Use a separate key for each application or environment.</p>
          </div>
          <button
            type="button"
            className="hermes-developer-create-key"
            disabled
            title="API key creation is coming soon"
            data-testid="developers-create-api-key"
          >
            <KeyRound aria-hidden="true" />Create API key
          </button>
        </div>

        <div className="hermes-developer-key-table" aria-label="Ethos API keys">
          <div className="hermes-developer-key-columns" aria-hidden="true">
            <span>Name</span><span>Key</span><span>Created</span><span>Last used</span><span>Status</span>
          </div>
          <div className="hermes-developer-key-empty" role="status">
            <KeyRound aria-hidden="true" />
            <strong>No API keys yet</strong>
            <p>When you create a key, it will appear here with its usage and status.</p>
          </div>
        </div>
      </section>

      <section className="hermes-developer-security-card" aria-labelledby="ethos-key-security-title">
        <div className="hermes-developer-security-icon"><ShieldCheck aria-hidden="true" /></div>
        <div>
          <h3 id="ethos-key-security-title">Keep your keys secure</h3>
          <ul>
            <li>Store keys in a server-side secret manager or environment variable.</li>
            <li>Never include a secret key in browser code or a public repository.</li>
            <li>Use a different key for each application and rotate exposed keys.</li>
          </ul>
        </div>
      </section>
    </div>
  );
}

function CodeMark() {
  return <span className="hermes-developers-mark" aria-hidden="true">&lt;/&gt;</span>;
}
