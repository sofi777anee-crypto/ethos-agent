// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const settingsMocks = vi.hoisted(() => ({
  setLocale: vi.fn(),
  setAppearanceMode: vi.fn(),
  onClose: vi.fn(),
  copyTextToClipboard: vi.fn(),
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

vi.mock("@/lib/clipboard", () => ({
  copyTextToClipboard: settingsMocks.copyTextToClipboard,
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
        userId="opaque-user-identifier"
      />,
    );
    await Promise.resolve();
  });
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  settingsMocks.copyTextToClipboard.mockResolvedValue(true);
});

afterEach(async () => {
  await act(async () => root?.unmount());
  container?.remove();
  document.body.style.overflow = "";
  vi.unstubAllGlobals();
});

describe("SettingsDialog", () => {
  it("shows only General, Account, and Developers and connects language and appearance", async () => {
    await renderSettings();

    const dialog = document.body.querySelector(
      '[data-testid="settings-dialog"]',
    ) as HTMLElement;
    expect(dialog).not.toBeNull();
    expect(dialog.getAttribute("aria-modal")).toBe("true");
    expect(dialog.textContent).toContain("ai agent");
    expect(dialog.textContent).toContain("Signed in");
    expect(dialog.querySelector('[data-testid="settings-tab-general"]')?.getAttribute("aria-selected")).toBe("true");
    expect(Array.from(dialog.querySelectorAll('[data-testid^="settings-tab-"]')).map((tab) => tab.getAttribute("data-testid"))).toEqual([
      "settings-tab-general",
      "settings-tab-account",
      "settings-tab-developers",
    ]);
    expect(dialog.querySelector('[data-testid="settings-more"]')).toBeNull();
    expect(dialog.textContent).not.toContain("Usage & Billing");
    expect(dialog.textContent).not.toContain("Mail Manus");
    expect(dialog.textContent).toContain("Communication preferences");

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

  it("shows useful account details and a secure copy action", async () => {
    await renderSettings();
    const dialog = document.body.querySelector(
      '[data-testid="settings-dialog"]',
    ) as HTMLElement;

    await act(async () => {
      (dialog.querySelector('[data-testid="settings-tab-account"]') as HTMLButtonElement).click();
    });
    expect(dialog.textContent).toContain("Account details");
    expect(dialog.textContent).toContain("person@example.test");
    expect(dialog.textContent).toContain("Basic");
    expect(dialog.textContent).toContain("opaque-user-identifier");
    expect(dialog.textContent).toContain("Secure access");
    expect(dialog.querySelector('[data-testid="settings-copy-account-id"]')).not.toBeNull();
    await act(async () => {
      (dialog.querySelector('[data-testid="settings-copy-account-id"]') as HTMLButtonElement).click();
    });
    expect(settingsMocks.copyTextToClipboard).toHaveBeenCalledWith("opaque-user-identifier");
    expect(dialog.textContent).toContain("Copied");

    await act(async () => {
      (dialog.querySelector('[data-testid="settings-tab-developers"]') as HTMLButtonElement).click();
    });
    expect(dialog.textContent).toContain("ETHOS PLATFORM");
    expect(dialog.textContent).toContain("API keys");
    expect(dialog.textContent).toContain("No API keys yet");
    expect(dialog.textContent).toContain("Coming soon");
    expect(dialog.textContent).toContain("Keep your keys secure");
    expect((dialog.querySelector('[data-testid="developers-create-api-key"]') as HTMLButtonElement).disabled).toBe(true);
  });

  it("supports search, section navigation, and keyboard close", async () => {
    await renderSettings();
    const dialog = document.body.querySelector(
      '[data-testid="settings-dialog"]',
    ) as HTMLElement;
    const search = dialog.querySelector('[data-testid="settings-search"]') as HTMLInputElement;
    const setSearchValue = Object.getOwnPropertyDescriptor(
      HTMLInputElement.prototype,
      "value",
    )?.set;
    await act(async () => {
      setSearchValue?.call(search, "API key");
      search.dispatchEvent(new Event("input", { bubbles: true }));
    });
    expect(dialog.querySelector('[data-testid="settings-tab-developers"]')).not.toBeNull();
    expect(dialog.querySelector('[data-testid="settings-tab-general"]')).toBeNull();

    await act(async () => {
      document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    });
    expect(settingsMocks.onClose).toHaveBeenCalledTimes(1);
  });
});
