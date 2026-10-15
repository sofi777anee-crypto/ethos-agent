import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  ArrowUpRight,
  Check,
  ChevronDown,
  ExternalLink,
  Keyboard,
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
import { HERMES_DOCS_URL } from "@/lib/links";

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
type InfoSectionId = Exclude<SettingsSectionId, "general" | "account">;

interface SettingsLinkInfo {
  href: string;
  label: string;
  description: string;
  external?: boolean;
}

interface ShortcutInfo {
  keys: string;
  label: string;
  description: string;
}

interface InfoSectionContent {
  description: string;
  note?: { title: string; body: string };
  details?: string[];
  links?: SettingsLinkInfo[];
  shortcuts?: ShortcutInfo[];
}

const INFO_SECTIONS: Record<InfoSectionId, InfoSectionContent> = {
  usage: {
    description:
      "Hermes does not connect this dashboard to a Manus subscription, wallet, or billing account. Provider charges are managed with the model provider you configured.",
    note: {
      title: "No billing data is connected",
      body: "This dashboard does not show a balance, invoice, subscription, or authoritative provider bill. Local usage estimates, when available elsewhere, may not match provider charges.",
    },
    details: [
      "Do not use local token estimates as an invoice or payment balance.",
      "Review actual charges and limits in your model provider's own billing console.",
    ],
  },
  shortcuts: {
    description:
      "These built-in shortcuts apply only while the terminal pane is active. They are informational and cannot currently be reassigned in Settings.",
    shortcuts: [
      {
        keys: "Ctrl+C / ⌘C",
        label: "Copy selected terminal text",
        description: "Copies only when text is selected in the terminal; otherwise the key is passed through.",
      },
      {
        keys: "Ctrl+Backspace",
        label: "Delete the previous word",
        description: "Sends the word-delete sequence to the active terminal session.",
      },
      {
        keys: "Ctrl+Delete",
        label: "Delete the next word",
        description: "Sends the word-delete sequence to the active terminal session.",
      },
    ],
    note: {
      title: "Terminal only",
      body: "The delete shortcuts send input to the active PTY. They are not global browser shortcuts and do not change Hermes settings.",
    },
  },
  personalization: {
    description:
      "Hermes personalizes agent behavior through Profiles and their instructions. Language and appearance preferences are available in General.",
    details: [
      "Profile instructions apply to the selected Hermes profile; they are separate from persistent memory files.",
      "This dashboard does not expose Manus account-level personalization or memory-file editing in this section.",
    ],
    links: [
      {
        href: "/profiles",
        label: "Manage Profiles",
        description: "Create and manage Hermes profiles and their agent instructions.",
      },
    ],
  },
  connectors: {
    description:
      "Hermes extensions and local provider choices are managed from Plugins, not through a Manus account connector in this panel.",
    note: {
      title: "Review changes before applying",
      body: "Installing, enabling, updating, or removing a plugin can change the tools and behavior available to the agent. Review its source and permissions first.",
    },
    links: [
      {
        href: "/plugins",
        label: "Open Plugins",
        description: "Browse installed extensions and the plugin catalog.",
      },
    ],
  },
  skills: {
    description:
      "Skills are instruction files that add reusable capabilities to Hermes. The Skills page shows local skills and the available catalog.",
    note: {
      title: "Skills can affect agent behavior",
      body: "Review a skill and its security scan before installation. Enabling, editing, or removing a skill changes what the agent can use.",
    },
    links: [
      {
        href: "/skills",
        label: "Open Skills",
        description: "Manage local skills or browse and inspect the Skills Hub.",
      },
    ],
  },
  "mail-manus": {
    description:
      "Mail Manus is not connected to this Hermes dashboard. This section cannot read a Manus inbox, send mail, or sync messages.",
    note: {
      title: "No Manus mail service is connected",
      body: "Hermes Email is a separate messaging channel configured from Channels; it is not a Manus mailbox or account integration.",
    },
    links: [
      {
        href: "/channels",
        label: "View messaging channels",
        description: "Open Hermes channel configuration. This does not connect a Manus mailbox.",
      },
    ],
  },
  computers: {
    description:
      "This dashboard does not provide a list of Manus-connected or remote computers. Hermes computer use depends on the local installation and its platform permissions.",
    note: {
      title: "Local Computer Use only",
      body: "No remote machine inventory, assignment, or live computer-control session is managed from this Settings section.",
    },
    links: [
      {
        href: HERMES_DOCS_URL,
        label: "Read Hermes documentation",
        description: "Review setup guidance for the Hermes installation you are using.",
        external: true,
      },
    ],
  },
  email: {
    description:
      "Email is a Hermes messaging channel, not an inbox or mail client. Its connection settings live with the other messaging channels.",
    details: [
      "The channel uses an email address and IMAP/SMTP host settings; credentials are managed in Channels.",
      "A saved configuration does not by itself confirm that the mailbox is reachable or that messages are being delivered.",
    ],
    links: [
      {
        href: "/channels",
        label: "Configure Email in Channels",
        description: "Open the channel settings. Secret values are not displayed here.",
      },
    ],
  },
  phone: {
    description:
      "Phone settings are not connected in this Hermes dashboard. No phone number, SMS inbox, call history, or calling service is available here.",
    note: {
      title: "No phone integration is configured here",
      body: "This section does not connect a device or send calls or messages. Other Hermes messaging channels are managed separately in Channels.",
    },
  },
  wallet: {
    description:
      "Hermes does not manage a wallet, stored balance, payments, or transaction history in this dashboard.",
    note: {
      title: "No payment actions are available",
      body: "Any model-provider charges are handled by that provider. This section does not connect to Manus billing or payment services.",
    },
  },
  "data-controls": {
    description:
      "Conversation-session records can be reviewed and managed from Sessions. These controls apply to Hermes session data, not to an account or a third-party provider.",
    note: {
      title: "Review the scope before changing data",
      body: "Session exports may contain conversation text and metadata. Deleting or pruning sessions removes records; the Sessions page shows the relevant actions and confirmations.",
    },
    links: [
      {
        href: "/sessions",
        label: "Manage Sessions",
        description: "Review, export, import, or manage Hermes conversation sessions.",
      },
    ],
  },
  integrations: {
    description:
      "Hermes integrations are exposed through its available plugins and messaging channels. This section does not connect a Manus account or synchronize external billing data.",
    details: [
      "Plugin and provider configuration is handled in Plugins.",
      "Messaging integrations are configured in Channels.",
      "This dashboard does not expose the separate MCP administration surface here.",
    ],
    links: [
      {
        href: "/plugins",
        label: "Open Plugins",
        description: "Review installed extensions and available plugin options.",
      },
      {
        href: "/channels",
        label: "Open Channels",
        description: "Configure supported messaging channels.",
      },
    ],
  },
  developers: {
    description:
      "There is no developer portal or Manus API-key management in the Hermes dashboard. Use Hermes documentation for project and setup guidance.",
    note: {
      title: "Keep credentials private",
      body: "Provider credentials belong in the appropriate Hermes setup/configuration flow. Do not paste secrets into this panel or into support requests.",
    },
    links: [
      {
        href: HERMES_DOCS_URL,
        label: "Open Hermes documentation",
        description: "Read the official Hermes documentation in a new tab.",
        external: true,
      },
    ],
  },
  help: {
    description:
      "This dashboard does not include an in-product support ticket or log-upload service. The Hermes documentation is the available guided resource here.",
    note: {
      title: "Protect sensitive information",
      body: "Logs and configuration can contain prompts, personal data, local paths, or credentials. Redact sensitive values before sharing diagnostic output.",
    },
    details: [
      "For local troubleshooting, Hermes provides the `hermes logs` command.",
      "This panel does not submit a support request or transmit your logs.",
    ],
    links: [
      {
        href: HERMES_DOCS_URL,
        label: "Visit Hermes documentation",
        description: "Open setup and usage guidance from the Hermes project.",
        external: true,
      },
    ],
  },
};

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
            <SectionSettings sectionId={activeSection} sectionName={selectedSection.label} />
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

function SectionSettings({ sectionId, sectionName }: { sectionId: InfoSectionId; sectionName: string }) {
  const content = INFO_SECTIONS[sectionId];
  return (
    <section className="hermes-settings-section" aria-labelledby="settings-section-title">
      <header>
        <h2 id="settings-section-title">{sectionName}</h2>
        <p>{content.description}</p>
      </header>

      {content.note && (
        <aside className="hermes-settings-note" role="note">
          <strong>{content.note.title}</strong>
          <p>{content.note.body}</p>
        </aside>
      )}

      {content.shortcuts && (
        <div className="hermes-settings-shortcuts" aria-label="Built-in terminal shortcuts">
          {content.shortcuts.map((shortcut) => (
            <div className="hermes-settings-shortcut" key={shortcut.keys}>
              <Keyboard aria-hidden="true" />
              <div>
                <strong>{shortcut.label}</strong>
                <p>{shortcut.description}</p>
              </div>
              <kbd>{shortcut.keys}</kbd>
            </div>
          ))}
        </div>
      )}

      {content.details && (
        <ul className="hermes-settings-details">
          {content.details.map((detail) => <li key={detail}>{detail}</li>)}
        </ul>
      )}

      {content.links && (
        <div className="hermes-settings-links" aria-label={`${sectionName} resources`}>
          {content.links.map((link) => (
            <a
              className="hermes-settings-link"
              key={link.href + link.label}
              href={link.href}
              target={link.external ? "_blank" : undefined}
              rel={link.external ? "noopener noreferrer" : undefined}
            >
              <span>
                <strong>{link.label}</strong>
                <small>{link.description}</small>
              </span>
              {link.external ? <ExternalLink aria-hidden="true" /> : <ArrowUpRight aria-hidden="true" />}
            </a>
          ))}
        </div>
      )}
    </section>
  );
}
