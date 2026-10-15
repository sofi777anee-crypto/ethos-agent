// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const themeApiMocks = vi.hoisted(() => ({
  getThemes: vi.fn(),
  setTheme: vi.fn(),
  getFontPref: vi.fn(),
  setFontPref: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  api: {
    getThemes: themeApiMocks.getThemes,
    setTheme: themeApiMocks.setTheme,
    getFontPref: themeApiMocks.getFontPref,
    setFontPref: themeApiMocks.setFontPref,
  },
}));

import { ThemeProvider, useTheme } from "./context";

let container: HTMLDivElement;
let root: Root;
let mediaQuery: MediaQueryList;
let mediaListener: (() => void) | null;

function ThemeProbe() {
  const { themeName, appearanceMode, setAppearanceMode, setTheme } = useTheme();
  return (
    <div>
      <output data-testid="theme-state">{`${themeName}|${appearanceMode}`}</output>
      <button type="button" onClick={() => setAppearanceMode("auto")}>Auto</button>
      <button type="button" onClick={() => setTheme("default")}>Dark manually</button>
    </div>
  );
}

async function renderTheme() {
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
  await act(async () => {
    root.render(<ThemeProvider><ThemeProbe /></ThemeProvider>);
    await Promise.resolve();
    await Promise.resolve();
  });
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  window.localStorage.clear();
  mediaListener = null;
  mediaQuery = {
    matches: true,
    media: "(prefers-color-scheme: dark)",
    onchange: null,
    addEventListener: (_type: string, listener: EventListenerOrEventListenerObject) => {
      mediaListener = typeof listener === "function" ? () => listener(new Event("change")) : () => listener.handleEvent(new Event("change"));
    },
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
    dispatchEvent: vi.fn(() => true),
  } as unknown as MediaQueryList;
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    value: vi.fn(() => mediaQuery),
  });
  themeApiMocks.getThemes.mockResolvedValue({ themes: [], active: "default" });
  themeApiMocks.getFontPref.mockResolvedValue({ font: null });
  themeApiMocks.setTheme.mockResolvedValue({ ok: true, theme: "default" });
  themeApiMocks.setFontPref.mockResolvedValue({ ok: true, font: null });
});

afterEach(async () => {
  await act(async () => root?.unmount());
  container?.remove();
  window.localStorage.clear();
  document.documentElement.classList.remove("dark");
  document.documentElement.style.removeProperty("color-scheme");
  Reflect.deleteProperty(window, "matchMedia");
  vi.unstubAllGlobals();
});

describe("ThemeProvider appearance mode", () => {
  it("follows the operating-system theme in Auto mode and returns to manual mode when selected", async () => {
    await renderTheme();
    const state = () => document.body.querySelector('[data-testid="theme-state"]')?.textContent;
    expect(state()).toBe("nous-blue|light");
    expect(document.documentElement.classList.contains("dark")).toBe(false);
    expect(document.documentElement.style.colorScheme).toBe("light");

    await act(async () => {
      (container.querySelector("button") as HTMLButtonElement).click();
    });
    expect(state()).toBe("default|auto");
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    expect(document.documentElement.style.colorScheme).toBe("dark");
    expect(window.localStorage.getItem("hermes-dashboard-theme-mode")).toBe("auto");

    await act(async () => {
      Object.defineProperty(mediaQuery, "matches", { configurable: true, value: false });
      mediaListener?.();
    });
    expect(state()).toBe("nous-blue|auto");
    expect(document.documentElement.classList.contains("dark")).toBe(false);
    expect(document.documentElement.style.colorScheme).toBe("light");

    await act(async () => {
      (container.querySelectorAll("button")[1] as HTMLButtonElement).click();
    });
    expect(state()).toBe("default|dark");
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    expect(window.localStorage.getItem("hermes-dashboard-theme-mode")).toBe("manual");
  });
});
