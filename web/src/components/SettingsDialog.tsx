import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  Check,
  ChevronDown,
  Menu,
  Monitor,
  Moon,
  Search,
  Sun,
  X,
} from "lucide-react";
import { LOCALE_META, useI18n } from "@/i18n";
import type { Locale } from "@/i18n/types";
import { useTheme } from "@/themes";
import type { AppearanceMode } from "@/themes";

const SETTINGS_SECTIONS = [
  { id: "account", label: "Account" },
  { id: "usage", label: "Usage & Billing" },
  { id: "general", label: "General" },
  { id: "shortcuts", label: "Shortcuts" },
  { id: "personalization", label: "Personalization" },
  { id: "connectors", label: "Connectors" },
  { id: "skills", label: "Skills" },
  { id: "mail-manus", label: "Mail Manus" },
  { id: "computers", label: "Computers" },
  { id: "email", label: "Email" },
  { id: "phone", label: "Phone" },
  { id: "wallet", label: "Wallet" },
  { id: "data-controls", label: "Data controls" },
  { id: "integrations", label: "Integrations" },
  { id: "developers", label: "Developers" },
  { id: "help", label: "Get help" },
] as const;

type SettingsSectionId = (typeof SETTINGS_SECTIONS)[number]["id"];

interface SettingsDialogProps {
  onClose: () => void;
  displayName: string;
  avatarSrc: string;
  email?: string;
  provider?: string;
}

export function SettingsDialog({
  onClose,
  displayName,
  avatarSrc,
  email = "",
  provider = "",
}: SettingsDialogProps) {
  const [activeSection, setActiveSection] = useState<SettingsSectionId>("general");
  const [search, setSearch] = useState("");
  const [moreOpen, setMoreOpen] = useState(false);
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
  const filteredSections = useMemo(() => {
    if (!normalizedSearch) return SETTINGS_SECTIONS;
    const generalTerms = [
      "appearance",
      "language",
      "theme",
      "chat preferences",
      "default action",
      "communication preferences",
      "browser notifications",
      "sound alert",
      "product updates",
      "ads about manus",
    ];
    return SETTINGS_SECTIONS.filter((section) =>
      section.label.toLocaleLowerCase().includes(normalizedSearch) ||
      (section.id === "general" &&
        generalTerms.some((term) => term.includes(normalizedSearch) || normalizedSearch.includes(term))),
    );
  }, [normalizedSearch]);

  const selectSection = (id: SettingsSectionId) => {
    setActiveSection(id);
    setMoreOpen(false);
  };

  const handleSearch = (value: string) => {
    setSearch(value);
    const query = value.trim().toLocaleLowerCase();
    if (!query) return;
    const generalTerms = ["appearance", "language", "theme", "chat preferences", "default action", "communication preferences", "browser notifications", "sound alert", "product updates", "ads about manus"];
    const next = SETTINGS_SECTIONS.find((section) =>
      section.label.toLocaleLowerCase().includes(query) ||
      (section.id === "general" && generalTerms.some((term) => term.includes(query) || query.includes(term))),
    );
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
            <small>Personal</small>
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
                onClick={() => selectSection(section.id)}
                data-testid={`settings-tab-${section.id}`}
              >
                {section.label}
              </button>
            ))}
          </nav>
          <button
            type="button"
            className="hermes-settings-more"
            aria-label="More settings sections"
            aria-expanded={moreOpen}
            onClick={() => setMoreOpen((open) => !open)}
            data-testid="settings-more"
          >
            <Menu aria-hidden="true" />
          </button>
          {moreOpen && (
            <div className="hermes-settings-more-menu" role="menu" aria-label="All settings sections">
              {filteredSections.map((section) => (
                <button
                  key={section.id}
                  type="button"
                  role="menuitem"
                  onClick={() => selectSection(section.id)}
                  aria-current={activeSection === section.id ? "page" : undefined}
                >
                  {section.label}
                </button>
              ))}
            </div>
          )}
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
            <AccountSettings displayName={displayName} email={email} provider={provider} />
          ) : (
            <UnavailableSettings sectionName={selectedSection.label} />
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
          description="When enabled, Manus may share information with marketing vendors to show ads on other apps, websites and platforms. This Manus-hosted feature is not available in Hermes."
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

function AccountSettings({ displayName, email, provider }: { displayName: string; email: string; provider: string }) {
  return (
    <section className="hermes-settings-account" aria-labelledby="settings-account-title">
      <h2 id="settings-account-title">Account</h2>
      <dl>
        <div><dt>Name</dt><dd>{displayName}</dd></div>
        {email.trim() && <div><dt>Email</dt><dd>{email}</dd></div>}
        {provider.trim() && <div><dt>Sign-in provider</dt><dd>{provider}</dd></div>}
      </dl>
    </section>
  );
}

function UnavailableSettings({ sectionName }: { sectionName: string }) {
  return (
    <section className="hermes-settings-unavailable" aria-labelledby="settings-unavailable-title">
      <h2 id="settings-unavailable-title">{sectionName}</h2>
      <p>This section is not connected in this Hermes dashboard yet. Existing agent and account behavior is unchanged.</p>
    </section>
  );
}
