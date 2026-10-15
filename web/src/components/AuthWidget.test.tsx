// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { HERMES_DOCS_URL, HERMES_HOMEPAGE_URL } from "@/lib/links";

const apiMocks = vi.hoisted(() => ({
  getAuthMe: vi.fn(),
  logout: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  api: {
    getAuthMe: apiMocks.getAuthMe,
    logout: apiMocks.logout,
  },
}));

import { AuthWidget } from "./AuthWidget";

let container: HTMLDivElement;
let root: Root;

async function renderWidget() {
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
  await act(async () => {
    root.render(<AuthWidget />);
    await Promise.resolve();
    await Promise.resolve();
  });
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  apiMocks.getAuthMe.mockResolvedValue({
    user_id: "opaque-user-identifier",
    email: "",
    display_name: "ai agent",
    org_id: "",
    provider: "basic",
    expires_at: 0,
  });
  Object.defineProperty(window, "__HERMES_AUTH_REQUIRED__", {
    configurable: true,
    value: true,
  });
});

afterEach(async () => {
  await act(async () => root?.unmount());
  container?.remove();
  Reflect.deleteProperty(window, "__HERMES_AUTH_REQUIRED__");
  vi.unstubAllGlobals();
});

describe("AuthWidget account menu", () => {
  it("opens from the name/avatar and activates only verified menu destinations", async () => {
    await renderWidget();

    const trigger = container.querySelector(
      '[data-testid="account-trigger"]',
    ) as HTMLButtonElement;
    expect(trigger.textContent).toContain("ai agent");
    expect(trigger.getAttribute("aria-expanded")).toBe("false");

    const triggerAvatar = trigger.querySelector("img");
    const avatarPath = triggerAvatar?.getAttribute("src") ?? "";
    expect(avatarPath).toMatch(/^\/avatars\/profile-0[1-4]\.svg$/);
    expect(triggerAvatar?.getAttribute("alt")).toBe("");

    await act(async () => trigger.click());
    const menu = document.body.querySelector(
      '[data-testid="account-menu"]',
    ) as HTMLElement;
    expect(menu).not.toBeNull();
    expect(menu.textContent).toContain("ai agent");
    expect(menu.querySelector("img")?.getAttribute("src")).toBe(avatarPath);
    expect(menu.textContent).toContain("Account");
    expect(menu.textContent).toContain("Settings");
    expect(menu.textContent).toContain("Homepage");
    expect(menu.textContent).toContain("Get help");
    expect(menu.textContent).toContain("Docs");
    expect(menu.textContent).toContain("Sign out");
    expect(menu.querySelectorAll("button")).toHaveLength(3);
    expect(menu.querySelectorAll("a")).toHaveLength(2);
    expect(menu.querySelector('[data-testid="account-action"]')?.textContent).toContain("Account");
    const homepageLink = Array.from(menu.querySelectorAll("a")).find((link) =>
      link.textContent?.includes("Homepage"),
    );
    const docsLink = Array.from(menu.querySelectorAll("a")).find((link) =>
      link.textContent?.includes("Docs"),
    );
    expect(homepageLink?.href).toBe(HERMES_HOMEPAGE_URL);
    expect(docsLink?.href).toBe(HERMES_DOCS_URL);
    expect(homepageLink?.target).toBe("_blank");
    expect(docsLink?.rel).toContain("noopener");

    const settingsRow = Array.from(menu.querySelectorAll("li")).find((row) =>
      row.textContent?.includes("Settings"),
    );
    const helpRow = Array.from(menu.querySelectorAll("li")).find((row) =>
      row.textContent?.includes("Get help"),
    );
    expect(settingsRow?.querySelector("button")).not.toBeNull();
    expect(helpRow?.querySelector("a, button")).toBeNull();
    await act(async () => {
      (menu.querySelector('[data-testid="settings-action"]') as HTMLButtonElement).click();
    });
    const settingsDialog = document.body.querySelector(
      '[data-testid="settings-dialog"]',
    ) as HTMLElement;
    expect(settingsDialog).not.toBeNull();
    expect(settingsDialog.textContent).toContain("General");
    expect(document.body.querySelector('[data-testid="account-menu"]')).toBeNull();
    await act(async () => {
      document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    });
    expect(document.body.querySelector('[data-testid="settings-dialog"]')).toBeNull();

    await act(async () => trigger.click());
    const reopenedMenu = document.body.querySelector(
      '[data-testid="account-menu"]',
    ) as HTMLElement;

    const signOutAction = reopenedMenu.querySelector(
      '[data-testid="sign-out-action"]',
    ) as HTMLButtonElement;
    await act(async () => {
      signOutAction.click();
      await Promise.resolve();
    });
    expect(apiMocks.logout).toHaveBeenCalledTimes(1);
    expect(document.body.querySelector('[data-testid="account-menu"]')).toBe(reopenedMenu);

    await act(async () => {
      document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    });
    expect(document.body.querySelector('[data-testid="account-menu"]')).toBeNull();
  });

  it("shows only the available email and sign-in provider in Account details", async () => {
    apiMocks.getAuthMe.mockResolvedValueOnce({
      user_id: "private-user-id",
      email: "person@example.test",
      display_name: "ai agent",
      org_id: "private-org-id",
      provider: "Example SSO",
      expires_at: 999999999,
    });
    await renderWidget();

    const trigger = container.querySelector(
      '[data-testid="account-trigger"]',
    ) as HTMLButtonElement;
    await act(async () => trigger.click());
    const menu = document.body.querySelector(
      '[data-testid="account-menu"]',
    ) as HTMLElement;
    const accountAction = menu.querySelector(
      '[data-testid="account-action"]',
    ) as HTMLButtonElement;
    await act(async () => accountAction.click());

    expect(menu.getAttribute("aria-label")).toContain("Account details");
    expect(menu.textContent).toContain("ai agent");
    expect(menu.textContent).toContain("person@example.test");
    expect(menu.textContent).toContain("Example SSO");
    expect(menu.textContent).not.toContain("private-user-id");
    expect(menu.textContent).not.toContain("private-org-id");
    expect(menu.textContent).not.toContain("999999999");
    expect(
      Array.from(menu.querySelectorAll("dt")).map((field) => field.textContent),
    ).toEqual(["Email", "Sign-in provider"]);

    const back = menu.querySelector(
      '[data-testid="account-back"]',
    ) as HTMLButtonElement;
    await act(async () => back.click());
    expect(menu.getAttribute("aria-label")).toContain("Account menu");
    expect(menu.querySelector('[data-testid="account-action"]')).not.toBeNull();
  });
});
