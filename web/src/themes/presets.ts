import type { DashboardTheme, ThemeTypography, ThemeLayout } from "./types";

const SYSTEM_SANS = 'system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif';
const SYSTEM_MONO = 'ui-monospace, "SF Mono", "Cascadia Mono", Menlo, Consolas, monospace';

const DEFAULT_TYPOGRAPHY: ThemeTypography = {
  fontSans: SYSTEM_SANS,
  fontMono: SYSTEM_MONO,
  baseSize: "15px",
  lineHeight: "1.55",
  letterSpacing: "0",
};

const DEFAULT_LAYOUT: ThemeLayout = {
  radius: "0.5rem",
  density: "comfortable",
};

/** Ethos Dark — the single dark workspace theme. */
export const defaultTheme: DashboardTheme = {
  name: "default",
  label: "Ethos Dark",
  description: "Dark mode — calm contrast for long sessions",
  palette: {
    background: { hex: "#0f1117", alpha: 1 },
    midground: { hex: "#f3f4f6", alpha: 1 },
    foreground: { hex: "#ffffff", alpha: 0 },
    warmGlow: "rgba(148, 163, 184, 0.16)",
    noiseOpacity: 0.35,
  },
  typography: DEFAULT_TYPOGRAPHY,
  layout: DEFAULT_LAYOUT,
  terminalBackground: "#0b0d12",
};

/** Ethos Light — the single light workspace theme. */
export const ethosBlueTheme: DashboardTheme = {
  name: "ethos-blue",
  label: "Ethos Light",
  description: "Light mode — soft contrast and clear surfaces",
  palette: {
    background: { hex: "#f7f7f8", alpha: 1 },
    midground: { hex: "#1f2937", alpha: 1 },
    foreground: { hex: "#111827", alpha: 0 },
    warmGlow: "rgba(100, 116, 139, 0.12)",
    noiseOpacity: 0,
  },
  typography: DEFAULT_TYPOGRAPHY,
  layout: DEFAULT_LAYOUT,
  terminalBackground: "#ffffff",
  terminalForeground: "#111827",
  seriesColors: {
    inputTokenAccent: "#64748b",
    outputTokenAccent: "#334155",
  },
  swatchColors: ["#111827", "#64748b", "#f7f7f8"],
};

export const BUILTIN_THEMES: Record<string, DashboardTheme> = {
  default: defaultTheme,
  "ethos-blue": ethosBlueTheme,
};
