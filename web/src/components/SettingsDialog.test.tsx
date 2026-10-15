// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const settingsMocks = vi.hoisted(() => ({
  setLocale: vi.fn(),
  setAppearanceMode: vi.fn(),
  onClose: vi.fn(),
}));

vi.mock("@/i18n", () => ({
  LOCALE_META: {
    en: { name: "English" },
    ar: { name: "العربية" },
    fr: { name: "Français" },
  },
  useI18n: () => ({ locale: "en", setLocale: settingsMocks.setLocale }),
}));

vi.mock("@/themes", () => ({
  useTheme: () => ({
    appearanceMode: "light",
    setAppearanceMode: settingsMocks.setAppearanceMode,
  }),
}));

import { SettingsDialog } from "./SettingsDialog";

let container: HTMLDivElement;
let root: Root;

async function renderSettings() {
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
  await act(async () => {
    root.render(
      <SettingsDialog
        onClose={settingsMocks.onClose}
        displayName="ai agent"
        avatarSrc="/avatars/profile-01.svg"
        email="person@example.test"
        provider="basic"
      />,
    );
    await Promise.resolve();
  });
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
});

afterEach(async () => {
  await act(async () => root?.unmount());
  container?.remove();
  document.body.style.overflow = "";
  vi.unstubAllGlobals();
});

describe("SettingsDialog", () => {
  it("opens on General, connects language and appearance, and labels unsupported preferences", async () => {
    await renderSettings();

    const dialog = document.body.querySelector(
      '[data-testid="settings-dialog"]',
    ) as HTMLElement;
    expect(dialog).not.toBeNull();
    expect(dialog.getAttribute("aria-modal")).toBe("true");
    expect(dialog.textContent).toContain("ai agent");
    expect(dialog.textContent).toContain("Personal");
    expect(dialog.querySelector('[data-testid="settings-tab-general"]')?.getAttribute("aria-selected")).toBe("true");
    expect(dialog.textContent).toContain("Usage & Billing");
    expect(dialog.textContent).toContain("Communication preferences");
    expect(dialog.textContent).toContain("current task behavior is unchanged");

    const language = dialog.querySelector(
      '[data-testid="settings-language"]',
    ) as HTMLSelectElement;
    language.value = "ar";
    await act(async () => {
      language.dispatchEvent(new Event("change", { bubbles: true }));
    });
    expect(settingsMocks.setLocale).toHaveBeenCalledWith("ar");

    await act(async () => {
      (dialog.querySelector('[data-testid="settings-theme-dark"]') as HTMLButtonElement).click();
    });
    expect(settingsMocks.setAppearanceMode).toHaveBeenCalledWith("dark");
    await act(async () => {
      (dialog.querySelector('[data-testid="settings-theme-auto"]') as HTMLButtonElement).click();
    });
    expect(settingsMocks.setAppearanceMode).toHaveBeenCalledWith("auto");

    const taskAction = dialog.querySelector(
      '[aria-label="Default action while a task is running"]',
    ) as HTMLSelectElement;
    expect(taskAction.disabled).toBe(true);
    expect(dialog.querySelectorAll('input[type="checkbox"]:disabled')).toHaveLength(4);
  });

  it("switches sections and closes from the close control or Escape", async () => {
    await renderSettings();
    const dialog = document.body.querySelector(
      '[data-testid="settings-dialog"]',
    ) as HTMLElement;
    const accountTab = dialog.querySelector(
      '[data-testid="settings-tab-account"]',
    ) as HTMLButtonElement;
    await act(async () => accountTab.click());
    expect(dialog.textContent).toContain("person@example.test");
    expect(dialog.textContent).toContain("basic");

    await act(async () => {
      document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    });
    expect(settingsMocks.onClose).toHaveBeenCalledTimes(1);
  });

  it("renders specific content for every settings section", async () => {
    await renderSettings();
    const dialog = document.body.querySelector(
      '[data-testid="settings-dialog"]',
    ) as HTMLElement;
    const sections = [
      ["usage", "No billing data is connected", null],
      ["shortcuts", "Copy selected terminal text", null],
      ["personalization", "Manage Profiles", "/profiles"],
      ["connectors", "Open Plugins", "/plugins"],
      ["skills", "Open Skills", "/skills"],
      ["mail-manus", "No Manus mail service is connected", "/channels"],
      ["computers", "Local Computer Use only", null],
      ["email", "Configure Email in Channels", "/channels"],
      ["phone", "No phone integration is configured here", null],
      ["wallet", "No payment actions are available", null],
      ["data-controls", "Manage Sessions", "/sessions"],
      ["integrations", "Open Channels", "/channels"],
      ["developers", "Keep credentials private", null],
      ["help", "hermes logs", null],
    ] as const;

    for (const [sectionId, expectedContent, expectedHref] of sections) {
      const tab = dialog.querySelector(
        `[data-testid="settings-tab-${sectionId}"]`,
      ) as HTMLButtonElement;
      await act(async () => tab.click());
      expect(dialog.textContent).toContain(expectedContent);
      expect(dialog.textContent).not.toContain(
        "This section is not connected in this Hermes dashboard yet.",
      );
      if (expectedHref) {
        expect(dialog.querySelector(`a[href="${expectedHref}"]`)).not.toBeNull();
      }
    }

    expect(dialog.querySelector('a[href="/analytics"]')).toBeNull();
  });
});
